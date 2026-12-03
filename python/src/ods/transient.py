"""Time-domain ODS for transient data (shock): the deflection of every channel at each instant.

The frequency-domain pipeline assumes stationary data. A shock is one event, so instead of
spectra this module filters and integrates the time histories and keeps them as time series:

1. crop to a window [t0, t1) that holds the event with quiet time on both sides;
2. subtract each channel's mean over the first ``baseline`` seconds (accelerometer offset,
   which would otherwise integrate into a parabola);
3. taper 2 % per end with a raised cosine and zero-pad to a power of two >= 2N, so the
   circular FFT neither steps at the ends nor wraps the response onto itself;
4. apply a zero-phase filter H(f) (a real gain: no time shift, the same for every channel)
   and, for displacement, divide by -omega^2.

Every step is linear and identical for every channel, so it commutes with the relative and
elastic views: those are computed sample by sample exactly as in the frequency domain.
The filter is defined directly on the FFT grid (no IIR design), so MATLAB/Octave reproduce
it with fft/ifft alone.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import G0
from .io import MAX_TIME_DATA_BYTES, TestData
from .pipeline import check_reference_signals, control_gains, csv_cell
from .shapes import rigid_body_projector

FILTER_ORDER = 4  # Butterworth-magnitude order of each filter edge (24 dB/octave)
TAPER_FRACTION = 0.02  # raised-cosine taper length at each end, as a fraction of the window
MIN_WINDOW_SAMPLES = 64
_CHUNK = 16  # channels per FFT batch: bounds the padded complex work arrays


@dataclass
class Event:
    index: int  # sample index within the window
    t: float  # s, on the record's time axis
    norm_mm: float  # channel norm of the event-view displacement over the response channels, mm
    channel: int  # column with the largest |displacement| at this instant


@dataclass
class TransientResults:
    test: TestData
    t: np.ndarray  # (N,) s, on the record's time axis
    window: tuple[float, float]  # (t0, t1) s, as cropped
    hp: float  # high-pass corner, Hz
    lp: float | None  # low-pass corner, Hz (None: none)
    baseline: float  # s used for offset removal (0: none)
    # Filtered acceleration (test units) and displacement (mm), (N, nch). Absolute view.
    acc: np.ndarray
    disp: np.ndarray
    # Relative to the table and elastic (rigid-body removed); None without a control (field data).
    acc_rel: np.ndarray | None
    disp_rel: np.ndarray | None
    acc_el: np.ndarray | None
    disp_el: np.ndarray | None
    table_acc: np.ndarray | None  # (N,) gain-corrected table acceleration along e (test units)
    table_disp: np.ndarray | None  # (N,) its displacement, mm
    rigid_R: np.ndarray | None  # (nresp, nresp) rigid-body removal projector
    events: list[Event]
    min_spacing: float  # s

    @property
    def event_view(self) -> str:
        """The view the events are picked from: elastic with a control, else absolute."""
        return "elastic" if self.test.has_control else "absolute"


def freq_filter(nfft: int, fs: float, hp: float, lp: float | None = None, order: int = FILTER_ORDER) -> np.ndarray:
    """Zero-phase gain H(f) on the rfft grid of ``nfft`` points.

    H = 1/sqrt(1 + (hp/f)^(2n)) * 1/sqrt(1 + (f/lp)^(2n)): the magnitude of an n-th order
    Butterworth high-pass (and low-pass), applied as a real gain so no channel is delayed.
    H(0) = 0, so the mean is removed and the 1/omega^2 integration never divides by zero.
    """
    f = np.fft.rfftfreq(nfft, 1.0 / fs)
    H = np.zeros_like(f)
    pos = f > 0
    H[pos] = 1.0 / np.sqrt(1.0 + (hp / f[pos]) ** (2 * order))
    if lp is not None:
        H = H / np.sqrt(1.0 + (f / lp) ** (2 * order))
    return H


def taper(n: int, fraction: float = TAPER_FRACTION) -> np.ndarray:
    """Raised-cosine (Tukey) taper: ``m = round(fraction * n)`` samples rise 0 -> 1 at each end."""
    w = np.ones(n)
    m = int(np.floor(fraction * n + 0.5))  # round half up, as MATLAB round() for positive values
    if m > 0:
        ramp = 0.5 * (1.0 - np.cos(np.pi * (np.arange(m) + 0.5) / m))
        w[:m] = ramp
        w[n - m :] = ramp[::-1]
    return w


def integrate_and_filter(
    x: np.ndarray, fs: float, hp: float, lp: float | None = None, units: str = "g", n_baseline: int = 0
) -> tuple[np.ndarray, np.ndarray]:
    """Filtered acceleration (input units) and displacement (mm) of (N, k) acceleration ``x``.

    ``n_baseline`` > 0 subtracts each column's mean over its first ``n_baseline`` samples.
    Channels are processed in batches to bound the padded work arrays.
    """
    x = np.asarray(x, dtype=float)
    n = x.shape[0]
    nfft = int(2 ** np.ceil(np.log2(2 * n)))
    H = freq_filter(nfft, fs, hp, lp)
    w = 2 * np.pi * np.fft.rfftfreq(nfft, 1.0 / fs)
    to_si = G0 if units.lower() == "g" else 1.0
    with np.errstate(divide="ignore"):
        integ = np.where(w > 0, -to_si * 1e3 / w**2, 0.0)  # a -> x in mm, as shapes.accel_to_displacement
    win = taper(n)[:, None]
    acc = np.empty_like(x)
    disp = np.empty_like(x)
    for j in range(0, x.shape[1], _CHUNK):
        blk = x[:, j : j + _CHUNK]
        if n_baseline > 0:
            blk = blk - blk[:n_baseline].mean(axis=0)
        X = np.fft.rfft(blk * win, n=nfft, axis=0) * H[:, None]
        acc[:, j : j + _CHUNK] = np.fft.irfft(X, n=nfft, axis=0)[:n]
        disp[:, j : j + _CHUNK] = np.fft.irfft(X * integ[:, None], n=nfft, axis=0)[:n]
    return acc, disp


def find_events(norm: np.ndarray, n_events: int, min_sep: int) -> list[int]:
    """Indices of the ``n_events`` largest local maxima of ``norm``, at least ``min_sep`` apart.

    A local maximum is > its left neighbour and >= its right one (a plateau counts once, at its
    start). Candidates are taken largest first (ties: earlier first) and a candidate closer than
    ``min_sep`` samples to one already kept is skipped. Written out rather than using
    scipy.signal.find_peaks so the MATLAB port (no Signal Toolbox) gives the same answer.
    """
    v = np.asarray(norm, dtype=float)
    if v.size < 3 or n_events < 1:
        return []
    k = np.arange(1, v.size - 1)
    cand = k[(v[k] > v[k - 1]) & (v[k] >= v[k + 1]) & (v[k] > 0)]
    order = cand[np.argsort(-v[cand], kind="stable")]
    kept: list[int] = []
    for i in order:
        if all(abs(int(i) - j) >= min_sep for j in kept):
            kept.append(int(i))
            if len(kept) == n_events:
                break
    return kept


def _window_indices(n_rec: int, fs: float, t0: float | None, t1: float | None) -> tuple[int, int]:
    dur = n_rec / fs
    t0 = 0.0 if t0 is None else float(t0)
    t1 = dur if t1 is None else float(t1)
    if not (np.isfinite(t0) and np.isfinite(t1) and 0.0 <= t0 < t1 <= dur + 0.5 / fs):
        raise ValueError(f"Window must satisfy 0 <= t0 < t1 <= {dur:g} s (record length), got t0={t0!r}, t1={t1!r}")
    i0 = int(np.floor(t0 * fs + 0.5))
    i1 = min(n_rec, int(np.floor(t1 * fs + 0.5)))
    if i1 - i0 < MIN_WINDOW_SAMPLES:
        raise ValueError(f"Window holds {i1 - i0} samples; at least {MIN_WINDOW_SAMPLES} are needed")
    return i0, i1


def run_transient(
    test: TestData,
    t0: float | None = None,
    t1: float | None = None,
    hp: float = 5.0,
    lp: float | None = None,
    baseline: float | None = None,
    n_events: int = 5,
    min_spacing: float = 0.01,
) -> TransientResults:
    """Time-domain ODS of ``test`` over [t0, t1) s. See the module docstring for the method.

    ``baseline`` (s) defaults to 5 % of the window; 0 skips offset removal. Events are picked
    from the elastic displacement with a control, else from the absolute displacement.
    """
    fs = test.fs
    if not (np.isfinite(hp) and 0 < hp < fs / 2):
        raise ValueError(f"hp must be a high-pass corner between 0 and fs/2 = {fs / 2:g} Hz, got {hp!r}")
    if lp is not None and not (np.isfinite(lp) and hp < lp < fs / 2):
        raise ValueError(f"lp must lie between hp = {hp:g} Hz and fs/2 = {fs / 2:g} Hz, got {lp!r}")
    if not (isinstance(n_events, (int, np.integer)) and n_events >= 0):
        raise ValueError(f"n_events must be a non-negative integer, got {n_events!r}")
    if not (np.isfinite(min_spacing) and min_spacing >= 0):
        raise ValueError(f"min_spacing must be >= 0 s, got {min_spacing!r}")
    i0, i1 = _window_indices(test.data.shape[0], fs, t0, t1)
    n, nch = i1 - i0, test.data.shape[1]
    # Peak use is about ten (N, nch) float64 arrays: the six results, the float64 copy of the
    # window, and the copies made for the elastic product. Refuse before allocating any of them.
    need = 10 * n * nch * 8
    if need > MAX_TIME_DATA_BYTES:
        raise ValueError(
            f"Window would need {need / 2**30:.3g} GiB of memory, above the {MAX_TIME_DATA_BYTES / 2**30:.3g} GiB "
            "limit (ods.io.MAX_TIME_DATA_BYTES); choose a shorter window with --t0/--t1"
        )
    if hp * n / fs < 2:
        # H is sampled every fs/nfft <= 1/(2T) Hz: with fewer than two high-pass periods in the
        # window the corner falls at or below the first bins, so the "high-pass" mostly removes
        # the mean and the displacement depends on the window length (measured: up to 3x off).
        warnings.warn(
            f"The window ({n / fs:g} s) is shorter than 2/hp = {2 / hp:g} s, so the {hp:g} Hz high-pass cannot act "
            "as designed and the displacement depends on the window length; use a longer window or a higher hp",
            stacklevel=2,
        )
    if baseline is None:
        baseline = 0.05 * n / fs
    if not (np.isfinite(baseline) and 0 <= baseline <= n / fs):
        raise ValueError(f"baseline must be between 0 and the window length {n / fs:g} s, got {baseline!r}")
    n_base = int(np.floor(baseline * fs + 0.5))
    if baseline > 0:
        n_base = max(1, n_base)

    check_reference_signals(test)
    gains = control_gains(test) if test.has_control else None

    acc, disp = integrate_and_filter(test.data[i0:i1], fs, hp, lp, test.units, n_base)
    t = (i0 + np.arange(n)) / fs
    resp = test.responses
    min_sep = int(np.floor(min_spacing * fs + 0.5))

    if not test.has_control:
        events = _events(disp, resp, t, n_events, min_sep)
        return TransientResults(test, t, (i0 / fs, i1 / fs), hp, lp, n_base / fs, acc, disp,
                                None, None, None, None, None, None, None, events, min_spacing)

    # Table acceleration along e: each control reads g_c = d_c . e of it, so divide by g_c and
    # average. (The controller's "max" scheme combines spectra; in time an average is the estimate.)
    table_acc = (acc[:, test.controls] / gains[None, :]).mean(axis=1)
    table_disp = (disp[:, test.controls] / gains[None, :]).mean(axis=1)
    rigid = test.channel_dirs @ test.excitation_axis  # (nch,) d . e
    # Column by column, in place: np.outer would allocate two more (N, nch) temporaries.
    acc_rel = acc.copy()
    disp_rel = disp.copy()
    for c in np.flatnonzero(rigid):
        acc_rel[:, c] -= rigid[c] * table_acc
        disp_rel[:, c] -= rigid[c] * table_disp

    node_pos = dict(zip(test.node_ids.tolist(), test.node_xyz))
    positions = np.array([node_pos[int(c)] for c in test.channel_nodes[resp]])
    R = rigid_body_projector(positions, test.channel_dirs[resp])
    acc_el = np.zeros_like(acc_rel)
    disp_el = np.zeros_like(disp_rel)
    acc_el[:, resp] = acc_rel[:, resp] @ R.T
    disp_el[:, resp] = disp_rel[:, resp] @ R.T

    events = _events(disp_el, resp, t, n_events, min_sep)
    return TransientResults(test, t, (i0 / fs, i1 / fs), hp, lp, n_base / fs, acc, disp, acc_rel, disp_rel,
                            acc_el, disp_el, table_acc, table_disp, R, events, min_spacing)


def _events(u: np.ndarray, resp: np.ndarray, t: np.ndarray, n_events: int, min_sep: int) -> list[Event]:
    ur = u[:, resp]
    norm = np.sqrt((ur**2).sum(axis=1))
    out = []
    for i in find_events(norm, n_events, min_sep):
        out.append(Event(i, float(t[i]), float(norm[i]), int(resp[int(np.argmax(np.abs(ur[i])))])))
    return out


def display_indices(n: int, events: list[Event], max_points: int) -> np.ndarray:
    """Every k-th sample (k = ceil(n / max_points)) plus the event samples, sorted.

    For display and the CSV only: no anti-alias filter, so it shows the samples, not a resampling.
    """
    if max_points < 2:
        raise ValueError(f"max_points must be >= 2, got {max_points!r}")
    step = max(1, int(np.ceil(n / max_points)))
    idx = np.arange(0, n, step)
    return np.unique(np.concatenate([idx, np.array([e.index for e in events], dtype=int)]))


def export_transient(res: TransientResults, out_dir: Path, max_points: int = 4000) -> list[Path]:
    """Write ``transient_results.npz`` (everything), ``transient_events.csv`` and
    ``transient_time_histories.csv`` (event-view displacement, decimated as the viewer)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    t = res.test
    names = t.channel_names
    written: list[Path] = []
    views = (
        dict(acc_rel=res.acc_rel, disp_rel_mm=res.disp_rel, acc_elastic=res.acc_el, disp_elastic_mm=res.disp_el,
             table_acc=res.table_acc, table_disp_mm=res.table_disp, rigid_R=res.rigid_R, control_channels=t.controls)
        if t.has_control
        else {}
    )
    p = out_dir / "transient_results.npz"
    np.savez_compressed(
        p,
        t=res.t,
        acc=res.acc,
        disp_mm=res.disp,
        **views,
        reference_role="control" if t.has_control else "reference",
        event_view=res.event_view,
        event_index=np.array([e.index for e in res.events], dtype=int),
        event_t=np.array([e.t for e in res.events]),
        event_norm_mm=np.array([e.norm_mm for e in res.events]),
        event_channel=np.array([e.channel for e in res.events], dtype=int),
        hp=res.hp,
        lp=np.nan if res.lp is None else res.lp,
        baseline=res.baseline,
        t0=res.window[0],
        t1=res.window[1],
        min_spacing=res.min_spacing,
        fs=t.fs,
        units=t.units,
        channels=np.array(names),
        channel_nodes=t.channel_nodes,
        channel_dirs=t.channel_dirs,
    )
    written.append(p)

    u = t.units
    p = out_dir / "transient_events.csv"
    with open(p, "w", encoding="utf-8") as fh:
        header = ["event", "t_s", "norm_mm", "channel", "node", "dx", "dy", "dz", f"acc_{u}", "disp_mm"]
        if t.has_control:
            header += [f"acc_rel_{u}", "disp_rel_mm", f"acc_elastic_{u}", "disp_elastic_mm"]
        fh.write(",".join(map(csv_cell, header)) + "\n")
        for k, e in enumerate(res.events, start=1):
            i = e.index
            for c in t.responses:
                dx, dy, dz = t.channel_dirs[c]
                vals = [res.acc[i, c], res.disp[i, c]]
                if t.has_control:
                    vals += [res.acc_rel[i, c], res.disp_rel[i, c], res.acc_el[i, c], res.disp_el[i, c]]
                fh.write(f"{k},{e.t:.6f},{e.norm_mm:.6g},{csv_cell(names[c])},{t.channel_nodes[c]},{dx:g},{dy:g},{dz:g},"
                         + ",".join(f"{v:.6g}" for v in vals) + "\n")
    written.append(p)

    idx = display_indices(res.t.size, res.events, max_points)
    u_ev = res.disp_el if t.has_control else res.disp
    p = out_dir / "transient_time_histories.csv"
    resp = t.responses
    np.savetxt(p, np.column_stack([res.t[idx], u_ev[np.ix_(idx, resp)]]), delimiter=",",
               header=",".join(map(csv_cell, ["t_s"] + [f"{names[c]}_{res.event_view}_disp_mm" for c in resp])),
               comments="", fmt=["%.9f"] + ["%.7g"] * resp.size, encoding="utf-8")
    written.append(p)
    return written
