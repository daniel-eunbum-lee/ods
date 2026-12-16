"""Time-domain ODS for transient data (shock): the deflection of every channel at each instant.

The frequency-domain pipeline assumes stationary data. A shock is one event, so instead of
spectra this module filters and integrates the time histories and keeps them as time series:

1. crop to a window [start_s, end_s) that holds the event with quiet time on both sides;
2. subtract each channel's mean over the first ``baseline_s`` seconds (accelerometer offset,
   which would otherwise integrate into a parabola);
3. taper 2 % per end with a raised cosine and zero-pad to a power of two >= 2N, so the
   circular FFT neither steps at the ends nor wraps the response onto itself;
4. apply a zero-phase filter H(f) (a real gain: no time shift, the same for every channel)
   and, for displacement, divide by -omega^2;
5. (``svd=True``, the default) remove spatially incoherent noise: a truncated SVD of the
   event-view acceleration over the response channels gives the spatial subspace P that
   holds the structure's motion; the elastic part outside it is subtracted from every view
   (see ``svd_projector``).

Steps 1-4 are linear and identical for every channel, so it commutes with the relative and
elastic views: those are computed sample by sample exactly as in the frequency domain. Step 5
is a fixed spatial matrix once P is chosen, so it too is applied identically at every sample.
The filter is defined directly on the FFT grid (no IIR design), so MATLAB/Octave reproduce
it with fft/ifft alone.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import G0
from ._compat import renamed_fields, renamed_kwargs
from .io import MAX_TIME_DATA_BYTES, TestData
from .pipeline import check_reference_signals, control_gains, csv_cell
from .shapes import rigid_body_projector

FILTER_ORDER = 4  # Butterworth-magnitude order of each filter edge (24 dB/octave)
TAPER_FRACTION = 0.02  # raised-cosine taper length at each end, as a fraction of the window
MIN_WINDOW_SAMPLES = 64
_CHANNEL_CHUNK = 16  # channels per FFT batch: bounds the padded complex work arrays
_ROW_CHUNK = 4096  # samples per block when applying the SVD noise matrix: bounds the temporaries
# Singular values below this x the largest are null directions (e.g. rigid body removed). The values
# come from the Gram matrix, which resolves them only down to about sqrt(eps) = 1.5e-8 x the largest.
SVD_NULL_RTOL = 1e-6
SVD_MIN_DIRECTIONS = 10  # with fewer non-null directions the median-based automatic rank is unreliable


@renamed_fields(index="sample_index")  # old name, through 0.7.x (issue #35)
@dataclass
class Event:
    """One picked event: an instant of largest event-view displacement."""

    sample_index: int  # sample index within the window
    t: float  # s, on the record's time axis
    norm_mm: float  # channel norm of the event-view displacement over the response channels, mm
    channel: int  # column with the largest |displacement| at this instant



@renamed_fields(  # old names, through 0.7.x (issue #35)
    window="window_s",
    hp="highpass_hz",
    lp="lowpass_hz",
    baseline="baseline_s",
    disp="disp_mm",
    disp_rel="disp_rel_mm",
    acc_el="acc_elastic",
    disp_el="disp_elastic_mm",
    table_disp="table_disp_mm",
    rigid_R="rigid_projector",
    min_spacing="min_spacing_s",
    svd="svd_applied",
    svd_dirs="svd_n_directions",
    svd_s="svd_singular_values",
    disp_raw="disp_raw_mm",
)
@dataclass
class TransientResults:
    """What ``run_transient`` returns: filtered acceleration (test units) and displacement (mm) in
    each view, the events, the settings used and the SVD noise removal. Old field names work
    through 0.7.x with a DeprecationWarning."""

    test: TestData
    t: np.ndarray  # (N,) s, on the record's time axis
    window_s: tuple[float, float]  # (start, end) s, as cropped
    highpass_hz: float  # high-pass corner, Hz
    lowpass_hz: float | None  # low-pass corner, Hz (None: none)
    baseline_s: float  # s used for offset removal (0: none)
    # Filtered acceleration (test units) and displacement (mm), (N, nch). Absolute view.
    acc: np.ndarray
    disp_mm: np.ndarray
    # Relative to the table and elastic (rigid-body removed); None without a control (field data).
    acc_rel: np.ndarray | None
    disp_rel_mm: np.ndarray | None
    acc_elastic: np.ndarray | None
    disp_elastic_mm: np.ndarray | None
    table_acc: np.ndarray | None  # (N,) gain-corrected table acceleration along e (test units)
    table_disp_mm: np.ndarray | None  # (N,) its displacement, mm
    rigid_projector: np.ndarray | None  # (nresp, nresp) R: rigid-body removal projector over the response channels
    events: list[Event]
    min_spacing_s: float  # s
    # SVD noise removal (step 5). The noise matrix is computed even with svd_applied=False, so the
    # viewer can switch the cleaning on; the arrays above hold whichever state ``svd_applied`` names.
    svd_applied: bool = False
    svd_rank: int = 0  # directions kept (the automatic rank unless overridden)
    svd_rank_auto: int = 0  # the Gavish-Donoho rank
    svd_n_directions: int = 0  # non-null directions k the rank was chosen from
    svd_singular_values: np.ndarray | None = None  # singular values of the event-view acceleration (test units)
    svd_noise: np.ndarray | None = None  # (nresp, nresp) N: view_clean[:, resp] = view[:, resp] - view[:, resp] @ N
    events_raw: list[Event] | None = None  # the events without SVD cleaning, and ...
    events_svd: list[Event] | None = None  # ... with it, whichever ``svd_applied`` says (for the viewer's toggle)
    # Absolute acceleration and displacement before the cleaning (svd_applied only; else acc and
    # disp_mm are raw already). The cleaning is a projection, so they cannot be rebuilt; the viewer embeds these.
    acc_raw: np.ndarray | None = None
    disp_raw_mm: np.ndarray | None = None


    @property
    def event_view(self) -> str:
        """The view the events are picked from: elastic with a control, else absolute."""
        return "elastic" if self.test.has_control else "absolute"


def transient_filter(nfft: int, fs: float, highpass_hz: float, lowpass_hz: float | None = None, order: int = FILTER_ORDER) -> np.ndarray:
    """Zero-phase gain H(f) on the rfft grid of ``nfft`` points.

    H = 1/sqrt(1 + (hp/f)^(2n)) * 1/sqrt(1 + (f/lp)^(2n)), with hp = ``highpass_hz`` and lp = ``lowpass_hz``:
    the magnitude of an n-th order Butterworth high-pass (and low-pass), applied as a real gain so no channel is delayed.
    H(0) = 0, so the mean is removed and the 1/omega^2 integration never divides by zero.
    """
    f = np.fft.rfftfreq(nfft, 1.0 / fs)
    H = np.zeros_like(f)
    positive_bins = f > 0
    H[positive_bins] = 1.0 / np.sqrt(1.0 + (highpass_hz / f[positive_bins]) ** (2 * order))
    if lowpass_hz is not None:
        H = H / np.sqrt(1.0 + (f / lowpass_hz) ** (2 * order))
    return H


def taper(n: int, fraction: float = TAPER_FRACTION) -> np.ndarray:
    """Raised-cosine (Tukey) taper: ``ramp_samples = round(fraction * n)`` samples rise 0 -> 1 at each end."""
    weights = np.ones(n)
    ramp_samples = int(np.floor(fraction * n + 0.5))  # round half up, as MATLAB round() for positive values
    if ramp_samples > 0:
        ramp = 0.5 * (1.0 - np.cos(np.pi * (np.arange(ramp_samples) + 0.5) / ramp_samples))
        weights[:ramp_samples] = ramp
        weights[n - ramp_samples :] = ramp[::-1]
    return weights


def transient_memory_bytes(n_samples: int, n_channels: int) -> int:
    """Estimated peak memory of ``run_transient`` for a window of ``n_samples`` x ``n_channels``, bytes.

    Parameters
    ----------
    n_samples, n_channels : int
        Window size: samples and channels (all of them, controls included), each >= 1.

    Returns
    -------
    int
        Bytes; ``run_transient`` refuses the window when this exceeds ``ods.io.MAX_TIME_DATA_BYTES``.

    Raises
    ------
    ValueError
        If either size is not a positive integer.

    Notes
    -----
    The larger of two stages. After filtering: twelve (N, nch) float64 arrays (the six views, the
    two raw copies kept for the viewer, and the copies and products made on the way). During
    filtering: four of them plus the padded FFT work arrays of one channel batch, taken as 64 bytes
    per padded point for each of up to 8 channels. MATLAB's ``ods.transientMemoryBytes`` is the same
    formula, so both languages accept the same windows (issue #41).

    The coefficients are empirical. They cover, with at least 15 % margin, the peak measured in
    Python (tracemalloc and peak RSS) and in the MATLAB code run on GNU Octave (peak RSS), from 2 to
    109 channels, with the padding at its smallest (nfft = 2N) and largest (nfft ~ 4N). Real MATLAB
    was not measured. No side effects.

    Examples
    --------
    >>> transient_memory_bytes(100000, 64)  # 12 x 100000 x 64 x 8
    614400000
    """
    for name, value in (("n_samples", n_samples), ("n_channels", n_channels)):
        if not (isinstance(value, (int, np.integer)) and not isinstance(value, bool) and value >= 1):
            raise ValueError(f"{name} must be a positive integer, got {value!r}")
    nfft = int(2 ** np.ceil(np.log2(2 * n_samples)))  # as in filter_and_integrate
    window_bytes = int(n_samples) * int(n_channels) * 8
    return max(12 * window_bytes, 4 * window_bytes + 64 * nfft * min(int(n_channels), 8))


def filter_and_integrate(
    accel: np.ndarray, fs: float, highpass_hz: float, lowpass_hz: float | None = None, units: str = "g", n_baseline: int = 0
) -> tuple[np.ndarray, np.ndarray]:
    """Filtered acceleration (input units) and displacement (mm) of (N, k) acceleration ``accel``.

    ``n_baseline`` > 0 subtracts each column's mean over its first ``n_baseline`` samples.
    Channels are processed in batches to bound the padded work arrays.
    """
    accel = np.asarray(accel, dtype=float)
    n_samples = accel.shape[0]
    nfft = int(2 ** np.ceil(np.log2(2 * n_samples)))
    H = transient_filter(nfft, fs, highpass_hz, lowpass_hz)
    omega = 2 * np.pi * np.fft.rfftfreq(nfft, 1.0 / fs)
    to_si = G0 if units.lower() == "g" else 1.0
    with np.errstate(divide="ignore"):
        accel_to_mm = np.where(omega > 0, -to_si * 1e3 / omega**2, 0.0)  # a -> x in mm, as shapes.accel_to_displacement
    taper_weights = taper(n_samples)[:, None]
    acc = np.empty_like(accel)
    disp = np.empty_like(accel)
    for first_column in range(0, accel.shape[1], _CHANNEL_CHUNK):
        block = accel[:, first_column : first_column + _CHANNEL_CHUNK]
        if n_baseline > 0:
            block = block - block[:n_baseline].mean(axis=0)
        X = np.fft.rfft(block * taper_weights, n=nfft, axis=0)
        X *= H[:, None]  # in place, here and below: each product would be another (nfft/2, chunk) complex array
        acc[:, first_column : first_column + _CHANNEL_CHUNK] = np.fft.irfft(X, n=nfft, axis=0)[:n_samples]
        X *= accel_to_mm[:, None]
        disp[:, first_column : first_column + _CHANNEL_CHUNK] = np.fft.irfft(X, n=nfft, axis=0)[:n_samples]
    return acc, disp


def gavish_donoho_omega(beta: float) -> float:
    """omega(beta) of the optimal hard threshold tau = omega * median(s) for an unknown noise level.

    Gavish & Donoho (2014), "The optimal hard threshold for singular values is 4/sqrt(3)",
    IEEE Trans. Inf. Theory 60(8): their cubic approximation of omega(beta), for 0 < beta <= 1
    (beta = aspect ratio of the matrix, the smaller dimension over the larger).
    """
    return 0.56 * beta**3 - 0.95 * beta**2 + 1.82 * beta + 1.43


def svd_projector(
    x: np.ndarray, svd_rank: int | None = None, columns: np.ndarray | None = None
) -> tuple[np.ndarray, np.ndarray, int, int, int]:
    """Spatial projector P (nc x nc) onto the dominant right singular vectors of ``x[:, columns]`` (N, nc).

    Returns (P, singular_values, n_directions, rank_used, rank_auto). ``n_directions`` counts the
    non-null directions (s > 1e-6 s_1, s = ``singular_values``: rigid-body removal leaves nc - 6). The
    automatic rank keeps s_i > omega(beta) median(s_1..s_n) with n = ``n_directions`` and beta = n / N
    (``gavish_donoho_omega``): uncorrelated sensor noise spreads evenly over all directions and forms
    the median, the structure's motion stands above it. ``svd_rank`` overrides it (1 <= svd_rank <= n);
    ``rank_used`` is the rank applied.
    P = V_r V_r^T is symmetric and idempotent; its sign is fixed whatever signs the SVD returns for the
    singular vectors.

    Only V and s are needed, so they come from the eigen-decomposition of the small Gram matrix
    x^T x (V its eigenvectors, s^2 its eigenvalues) rather than a full SVD, which also builds the
    (N, nc) U: about 30x faster for N = 2e5, nc = 100, and no extra (N, nc) array. Squaring limits
    the resolution of s to ~1.5e-8 s_1, hence the 1e-6 null tolerance; directions with motion lie
    far above it. ``columns`` takes the Gram product of the whole array and keeps those rows and
    columns of it, so no (N, nc) copy of the columns is made either.
    """
    x = np.asarray(x, dtype=float)
    if x.ndim != 2 or x.shape[1] == 0 or (columns is not None and len(columns) == 0):
        raise ValueError(f"svd_projector needs an (N, channels) array with at least one channel, got shape {x.shape}")
    gram = x.T @ x
    if columns is not None:
        gram = gram[np.ix_(columns, columns)]
    eigvals, eigvecs = np.linalg.eigh((gram + gram.T) / 2)  # ascending
    singular_values = np.sqrt(np.clip(eigvals[::-1], 0.0, None))
    vt = eigvecs[:, ::-1].T
    n_directions = int(np.sum(singular_values > SVD_NULL_RTOL * singular_values[0])) if singular_values[0] > 0 else 0
    if n_directions == 0:
        rank_auto = 0
    else:
        tau = gavish_donoho_omega(n_directions / max(x.shape[0], n_directions)) * float(np.median(singular_values[:n_directions]))
        rank_auto = int(np.sum(singular_values[:n_directions] > tau))
    if svd_rank is None:
        rank_used = rank_auto
    elif not (isinstance(svd_rank, (int, np.integer)) and not isinstance(svd_rank, bool) and 1 <= svd_rank <= n_directions):
        raise ValueError(f"svd_rank must be an integer from 1 to {n_directions} (the non-null directions of the data), got {svd_rank!r}")
    else:
        rank_used = int(svd_rank)
    kept = vt[:rank_used].T  # the dominant right singular vectors, as columns
    return kept @ kept.T, singular_values, n_directions, rank_used, rank_auto


def _subtract_noise(a: np.ndarray, resp: np.ndarray, noise: np.ndarray) -> None:
    """In place: a[:, resp] -= a[:, resp] @ noise (noise symmetric), in row blocks to bound memory.

    The noise matrix is placed in an (nch, nch) one with zeros elsewhere, so each block is one
    contiguous product: gathering and scattering a[:, resp] by index was 6x slower.
    """
    noise_full = np.zeros((a.shape[1], a.shape[1]))
    noise_full[np.ix_(resp, resp)] = noise
    for first_row in range(0, a.shape[0], _ROW_CHUNK):
        block = a[first_row : first_row + _ROW_CHUNK]
        block -= block @ noise_full


def find_events(norm_mm: np.ndarray, n_events: int, min_spacing_samples: int) -> list[int]:
    """Indices of the ``n_events`` largest local maxima of ``norm_mm``, at least ``min_spacing_samples`` apart.

    A local maximum is > its left neighbour and >= its right one (a plateau counts once, at its
    start). Candidates are taken largest first (ties: earlier first) and a candidate closer than
    ``min_spacing_samples`` samples to one already kept is skipped. Written out rather than using
    scipy.signal.find_peaks so the MATLAB port (no Signal Toolbox) gives the same answer.
    """
    values = np.asarray(norm_mm, dtype=float)
    if values.size < 3 or n_events < 1:
        return []
    interior = np.arange(1, values.size - 1)
    candidates = interior[(values[interior] > values[interior - 1]) & (values[interior] >= values[interior + 1]) & (values[interior] > 0)]
    by_height = candidates[np.argsort(-values[candidates], kind="stable")]
    kept: list[int] = []
    for candidate in by_height:
        if all(abs(int(candidate) - j) >= min_spacing_samples for j in kept):
            kept.append(int(candidate))
            if len(kept) == n_events:
                break
    return kept


def _window_indices(n_record_samples: int, fs: float, start_s: float | None, end_s: float | None) -> tuple[int, int]:
    record_s = n_record_samples / fs
    start_s = 0.0 if start_s is None else float(start_s)
    end_s = record_s if end_s is None else float(end_s)
    if not (np.isfinite(start_s) and np.isfinite(end_s) and 0.0 <= start_s < end_s <= record_s + 0.5 / fs):
        raise ValueError(
            f"Window must satisfy 0 <= start_s < end_s <= {record_s:g} s (record length), got start_s={start_s!r}, end_s={end_s!r}"
        )
    start_sample = int(np.floor(start_s * fs + 0.5))
    end_sample = min(n_record_samples, int(np.floor(end_s * fs + 0.5)))
    if end_sample - start_sample < MIN_WINDOW_SAMPLES:
        raise ValueError(f"Window holds {end_sample - start_sample} samples; at least {MIN_WINDOW_SAMPLES} are needed")
    return start_sample, end_sample


@renamed_kwargs(t0="start_s", t1="end_s", hp="highpass_hz", lp="lowpass_hz", baseline="baseline_s", min_spacing="min_spacing_s")
def run_transient(
    test: TestData,
    start_s: float | None = None,
    end_s: float | None = None,
    highpass_hz: float = 5.0,
    lowpass_hz: float | None = None,
    baseline_s: float | None = None,
    n_events: int = 5,
    min_spacing_s: float = 0.01,
    svd: bool = True,
    svd_rank: int | None = None,
) -> TransientResults:
    """Time-domain ODS of ``test`` over [start_s, end_s) s. See the module docstring for the method.

    ``baseline_s`` (s) defaults to 5 % of the window; 0 skips offset removal. Events are picked
    from the elastic displacement with a control, else from the absolute displacement.
    ``svd`` removes spatially incoherent noise (step 5); ``svd_rank`` overrides its automatic rank.
    Times are in s on the record's time axis and corners in Hz; the result's arrays are (N, nch).

    Raises ``ValueError`` for a corner outside (0, fs/2) or ``lowpass_hz`` not above ``highpass_hz``,
    a window outside the record or under 64 samples, a ``baseline_s`` outside [0, window length], a negative ``min_spacing_s``,
    a bad ``n_events``, ``svd`` or ``svd_rank``, or a window too large for memory. The old keywords
    ``t0``, ``t1``, ``hp``, ``lp``, ``baseline`` and ``min_spacing`` still work through 0.7.x with a
    DeprecationWarning; passing an old and its new keyword together is a ``TypeError``.
    """
    fs = test.fs
    if not (np.isfinite(highpass_hz) and 0 < highpass_hz < fs / 2):
        raise ValueError(f"highpass_hz must be a high-pass corner between 0 and fs/2 = {fs / 2:g} Hz, got {highpass_hz!r}")
    if lowpass_hz is not None and not (np.isfinite(lowpass_hz) and highpass_hz < lowpass_hz < fs / 2):
        raise ValueError(f"lowpass_hz must lie between highpass_hz = {highpass_hz:g} Hz and fs/2 = {fs / 2:g} Hz, got {lowpass_hz!r}")
    if not (isinstance(n_events, (int, np.integer)) and n_events >= 0):
        raise ValueError(f"n_events must be a non-negative integer, got {n_events!r}")
    if not (np.isfinite(min_spacing_s) and min_spacing_s >= 0):
        raise ValueError(f"min_spacing_s must be >= 0 s, got {min_spacing_s!r}")
    if not isinstance(svd, (bool, np.bool_)):
        raise ValueError(f"svd must be True or False, got {svd!r}")
    if svd_rank is not None and not (isinstance(svd_rank, (int, np.integer)) and not isinstance(svd_rank, bool) and svd_rank >= 1):
        raise ValueError(f"svd_rank must be a positive integer or None (automatic), got {svd_rank!r}")
    start_sample, end_sample = _window_indices(test.data.shape[0], fs, start_s, end_s)
    n_samples, nch = end_sample - start_sample, test.data.shape[1]
    need_bytes = transient_memory_bytes(n_samples, nch)  # refuse before allocating anything
    if need_bytes > MAX_TIME_DATA_BYTES:
        raise ValueError(
            f"Window would need {need_bytes / 2**30:.3g} GiB of memory, above the {MAX_TIME_DATA_BYTES / 2**30:.3g} GiB "
            "limit (ods.io.MAX_TIME_DATA_BYTES); choose a shorter window with --start-s/--end-s"
        )
    if highpass_hz * n_samples / fs < 2:
        # H is sampled every fs/nfft <= 1/(2T) Hz: with fewer than two high-pass periods in the
        # window the corner falls at or below the first bins, so the "high-pass" mostly removes
        # the mean and the displacement depends on the window length (measured: up to 3x off).
        warnings.warn(
            f"The window ({n_samples / fs:g} s) is shorter than 2/hp = {2 / highpass_hz:g} s, so the {highpass_hz:g} Hz high-pass cannot act "
            "as designed and the displacement depends on the window length; use a longer window or a higher high-pass corner",
            stacklevel=2,
        )
    if baseline_s is None:
        baseline_s = 0.05 * n_samples / fs
    if not (np.isfinite(baseline_s) and 0 <= baseline_s <= n_samples / fs):
        raise ValueError(f"baseline_s must be between 0 and the window length {n_samples / fs:g} s, got {baseline_s!r}")
    n_baseline_samples = int(np.floor(baseline_s * fs + 0.5))
    if baseline_s > 0:
        n_baseline_samples = max(1, n_baseline_samples)

    check_reference_signals(test)
    gains = control_gains(test) if test.has_control else None

    acc, disp = filter_and_integrate(test.data[start_sample:end_sample], fs, highpass_hz, lowpass_hz, test.units, n_baseline_samples)
    t = (start_sample + np.arange(n_samples)) / fs
    resp = test.responses
    min_spacing_samples = int(np.floor(min_spacing_s * fs + 0.5))

    if not test.has_control:
        noise, svd_summary = _svd_noise_matrix(acc, resp, np.eye(resp.size), svd_rank, svd)
        events_raw, events_svd = _events_raw_and_clean(disp, resp, noise, t, n_events, min_spacing_samples)
        raw_abs = _apply_svd_cleaning(svd, resp, noise, acc, disp)
        return TransientResults(test, t, (start_sample / fs, end_sample / fs), highpass_hz, lowpass_hz, n_baseline_samples / fs, acc, disp,
                                None, None, None, None, None, None, None, events_svd if svd else events_raw,
                                min_spacing_s, svd_applied=bool(svd), svd_noise=noise, events_raw=events_raw,
                                events_svd=events_svd, acc_raw=raw_abs[0], disp_raw_mm=raw_abs[1], **svd_summary)

    # Table acceleration along e: each control reads g_c = d_c . e of it, so divide by g_c and
    # average. (The controller's "max" scheme combines spectra; in time an average is the estimate.)
    table_acc = (acc[:, test.controls] / gains[None, :]).mean(axis=1)
    table_disp = (disp[:, test.controls] / gains[None, :]).mean(axis=1)
    table_projection = test.channel_dirs @ test.excitation_axis  # (nch,) d . e
    # Column by column, in place: np.outer would allocate two more (N, nch) temporaries.
    acc_rel = acc.copy()
    disp_rel = disp.copy()
    for c in np.flatnonzero(table_projection):
        acc_rel[:, c] -= table_projection[c] * table_acc
        disp_rel[:, c] -= table_projection[c] * table_disp

    node_pos = dict(zip(test.node_ids.tolist(), test.node_xyz))
    positions = np.array([node_pos[int(c)] for c in test.channel_nodes[resp]])
    R = rigid_body_projector(positions, test.channel_dirs[resp])
    acc_elastic = np.zeros_like(acc_rel)
    disp_elastic = np.zeros_like(disp_rel)
    acc_elastic[:, resp] = acc_rel[:, resp] @ R.T
    disp_elastic[:, resp] = disp_rel[:, resp] @ R.T

    # The subspace comes from the elastic acceleration: sensor noise is broadband there, so it
    # spreads over every direction. In displacement, the integrated noise piles up at the lowest
    # frequencies, has few temporal degrees of freedom and stands out like structural motion.
    noise, svd_summary = _svd_noise_matrix(acc_elastic, resp, R, svd_rank, svd)
    events_raw, events_svd = _events_raw_and_clean(disp_elastic, resp, noise, t, n_events, min_spacing_samples)
    # R - P removes the same part from the absolute, relative and elastic views: the rigid
    # motion (including the table's d.e translation) is in the null space of both R and P.
    raw_abs = _apply_svd_cleaning(svd, resp, noise, acc, disp, acc_rel, disp_rel, acc_elastic, disp_elastic)
    return TransientResults(test, t, (start_sample / fs, end_sample / fs), highpass_hz, lowpass_hz, n_baseline_samples / fs, acc, disp,
                            acc_rel, disp_rel, acc_elastic, disp_elastic, table_acc, table_disp, R, events_svd if svd else events_raw, min_spacing_s,
                            svd_applied=bool(svd), svd_noise=noise, events_raw=events_raw, events_svd=events_svd,
                            acc_raw=raw_abs[0], disp_raw_mm=raw_abs[1], **svd_summary)


def _apply_svd_cleaning(
    svd: bool, resp: np.ndarray, noise: np.ndarray, acc: np.ndarray, disp: np.ndarray, *others: np.ndarray
) -> tuple[np.ndarray | None, np.ndarray | None]:
    """With ``svd``, subtract the noise from every array in place and return raw copies of the
    absolute ``acc`` and ``disp``; without it, change nothing and return (None, None)."""
    if not svd:
        return None, None
    raw_abs = (acc.copy(), disp.copy())
    for array in (acc, disp, *others):
        _subtract_noise(array, resp, noise)
    return raw_abs


def _events_raw_and_clean(
    disp_event_view: np.ndarray, resp: np.ndarray, noise: np.ndarray, t: np.ndarray, n_events: int, min_spacing_samples: int
) -> tuple[list[Event], list[Event]]:
    """Events of ``disp_event_view`` without and with the SVD cleaning (``disp_event_view`` is not changed)."""
    clean = disp_event_view.copy()
    _subtract_noise(clean, resp, noise)
    raw_events = _pick_events(disp_event_view, resp, t, n_events, min_spacing_samples)
    return raw_events, _pick_events(clean, resp, t, n_events, min_spacing_samples)


def _svd_noise_matrix(
    x: np.ndarray, resp: np.ndarray, view_projector: np.ndarray, svd_rank: int | None, cleaning_applied: bool
) -> tuple[np.ndarray, dict]:
    """Noise matrix view_projector - P over the response channels of ``x`` and the SVD summary
    fields of ``TransientResults``. ``view_projector`` is the projector of the view the events come
    from: R (rigid body removed) with a control, I without. ``cleaning_applied``: the cleaning is
    applied (with svd off the matrix only serves the viewer's switch, so its caveats are not printed)."""
    P, singular_values, n_directions, rank_used, rank_auto = svd_projector(x, svd_rank, columns=resp)
    if svd_rank is None and n_directions > 0 and rank_used == 0:
        # Nothing stands above the noise (or the event is too weak): P = 0 would wipe out all the
        # elastic motion and leave events picked from rounding residue. Keep every direction.
        if cleaning_applied:
            warnings.warn(
                "No channel direction stands above the noise level, so the SVD leaves the data unchanged; "
                "check the window holds the event, or set svd_rank (--svd-rank)",
                stacklevel=3,
            )
        P = view_projector.copy()
        rank_used = n_directions  # reports the data's directions; N = 0 either way
    elif cleaning_applied and svd_rank is None and 0 < n_directions < SVD_MIN_DIRECTIONS:
        warnings.warn(
            f"Only {n_directions} independent channel directions: the automatic SVD rank needs most of them to hold "
            "noise only and may be unreliable; set svd_rank (--svd-rank) or turn the SVD off (--no-svd)",
            stacklevel=3,
        )
    return view_projector - P, dict(svd_rank=rank_used, svd_rank_auto=rank_auto, svd_n_directions=n_directions, svd_singular_values=singular_values)


def _pick_events(disp_event_view: np.ndarray, resp: np.ndarray, t: np.ndarray, n_events: int, min_spacing_samples: int) -> list[Event]:
    disp_responses = disp_event_view[:, resp]
    norm_mm = np.sqrt((disp_responses**2).sum(axis=1))
    events = []
    for sample in find_events(norm_mm, n_events, min_spacing_samples):
        events.append(Event(sample, float(t[sample]), float(norm_mm[sample]), int(resp[int(np.argmax(np.abs(disp_responses[sample])))])))
    return events


def transient_display_indices(n: int, events: list[Event], max_points: int) -> np.ndarray:
    """Every k-th sample (k = ceil(n / max_points)) plus the event samples, sorted.

    For display and the CSV only: no anti-alias filter, so it shows the samples, not a resampling.
    """
    if max_points < 2:
        raise ValueError(f"max_points must be >= 2, got {max_points!r}")
    decimation_step = max(1, int(np.ceil(n / max_points)))
    indices = np.arange(0, n, decimation_step)
    return np.unique(np.concatenate([indices, np.array([event.sample_index for event in events], dtype=int)]))


def all_events(res: TransientResults) -> list[Event]:
    """The events with and without SVD cleaning: the samples the viewer and CSV must keep."""
    return res.events + (res.events_raw or []) + (res.events_svd or [])


def export_transient(res: TransientResults, out_dir: Path, max_points: int = 4000) -> list[Path]:
    """Write ``transient_results.npz`` (everything), ``transient_events.csv`` and
    ``transient_time_histories.csv`` (event-view displacement, decimated as the viewer)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    test = res.test
    names = test.channel_names
    written: list[Path] = []
    control_only_arrays = (
        dict(acc_rel=res.acc_rel, disp_rel_mm=res.disp_rel_mm, acc_elastic=res.acc_elastic, disp_elastic_mm=res.disp_elastic_mm,
             table_acc=res.table_acc, table_disp_mm=res.table_disp_mm, rigid_projector=res.rigid_projector, control_channels=test.controls,
             rigid_R=res.rigid_projector)  # rigid_R: old key name, through 0.7.x (issue #35, D-19)
        if test.has_control
        else {}
    )
    svd_fields = (  # absent only for a hand-built result (None would be saved as a pickled object)
        dict(svd_applied=res.svd_applied, svd_rank=res.svd_rank, svd_rank_auto=res.svd_rank_auto, svd_n_directions=res.svd_n_directions,
             svd_singular_values=res.svd_singular_values, svd_noise=res.svd_noise,
             svd=res.svd_applied, svd_dirs=res.svd_n_directions, svd_s=res.svd_singular_values)  # last three: old key names
        if res.svd_noise is not None
        else {}
    )
    out_path = out_dir / "transient_results.npz"
    np.savez_compressed(
        out_path,
        t=res.t,
        acc=res.acc,
        disp_mm=res.disp_mm,
        **control_only_arrays,
        reference_role="control" if test.has_control else "reference",
        event_view=res.event_view,
        event_index=np.array([event.sample_index for event in res.events], dtype=int),
        event_t=np.array([event.t for event in res.events]),
        event_norm_mm=np.array([event.norm_mm for event in res.events]),
        event_channel=np.array([event.channel for event in res.events], dtype=int),
        highpass_hz=res.highpass_hz,
        lowpass_hz=np.nan if res.lowpass_hz is None else res.lowpass_hz,
        baseline_s=res.baseline_s,
        start_s=res.window_s[0],
        end_s=res.window_s[1],
        min_spacing_s=res.min_spacing_s,
        # Old key names, with the same values, through 0.7.x (issue #35, D-19)
        hp=res.highpass_hz,
        lp=np.nan if res.lowpass_hz is None else res.lowpass_hz,
        baseline=res.baseline_s,
        t0=res.window_s[0],
        t1=res.window_s[1],
        min_spacing=res.min_spacing_s,
        **svd_fields,
        fs=test.fs,
        units=test.units,
        channels=np.array(names),
        channel_nodes=test.channel_nodes,
        channel_dirs=test.channel_dirs,
    )
    written.append(out_path)

    units = test.units
    out_path = out_dir / "transient_events.csv"
    with open(out_path, "w", encoding="utf-8") as fh:
        header = ["event", "t_s", "norm_mm", "channel", "node", "dx", "dy", "dz", f"acc_{units}", "disp_mm"]
        if test.has_control:
            header += [f"acc_rel_{units}", "disp_rel_mm", f"acc_elastic_{units}", "disp_elastic_mm"]
        fh.write(",".join(map(csv_cell, header)) + "\n")
        for event_number, event in enumerate(res.events, start=1):
            sample = event.sample_index
            for c in test.responses:
                dx, dy, dz = test.channel_dirs[c]
                vals = [res.acc[sample, c], res.disp_mm[sample, c]]
                if test.has_control:
                    vals += [res.acc_rel[sample, c], res.disp_rel_mm[sample, c], res.acc_elastic[sample, c], res.disp_elastic_mm[sample, c]]
                fh.write(f"{event_number},{event.t:.6f},{event.norm_mm:.6g},{csv_cell(names[c])},{test.channel_nodes[c]},{dx:g},{dy:g},{dz:g},"
                         + ",".join(f"{value:.6g}" for value in vals) + "\n")
    written.append(out_path)

    display_samples = transient_display_indices(res.t.size, all_events(res), max_points)
    disp_event_view = res.disp_elastic_mm if test.has_control else res.disp_mm
    out_path = out_dir / "transient_time_histories.csv"
    resp = test.responses
    np.savetxt(out_path, np.column_stack([res.t[display_samples], disp_event_view[np.ix_(display_samples, resp)]]), delimiter=",",
               header=",".join(map(csv_cell, ["t_s"] + [f"{names[c]}_{res.event_view}_disp_mm" for c in resp])),
               comments="", fmt=["%.9f"] + ["%.7g"] * resp.size, encoding="utf-8")
    written.append(out_path)
    return written
