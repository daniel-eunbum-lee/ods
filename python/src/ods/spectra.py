"""Welch spectra, H1 transmissibility and coherence against the control accelerometer."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import scipy.signal


@dataclass
class Spectra:
    f: np.ndarray  # (nf,) Hz
    T: np.ndarray  # (nf, nch) complex H1 transmissibility, response / control
    coh: np.ndarray  # (nf, nch) ordinary coherence with the control channel
    Gbb: np.ndarray  # (nf,) control ASD, units^2/Hz
    Gxx: np.ndarray  # (nf, nch) response ASDs, units^2/Hz
    nfft: int
    n_avg: int


def nfft_for_resolution(fs: float, df: float) -> int:
    """Smallest power of two giving a bin spacing <= df."""
    return int(2 ** np.ceil(np.log2(fs / df)))


def compute_spectra(data: np.ndarray, reference: int, fs: float, nfft: int, overlap: float = 0.5) -> Spectra:
    """H1 = G_bx / G_bb with a Hann window.

    H1 is unbiased by noise on the response channels (it averages out of G_bx) but
    biased low by noise on the control channel; with a clean control accel that bias
    is negligible. Coherence flags bins where either noise or nonlinearity matters.
    ``reference`` is the 0-based column of the input channel b: the phase-reference control
    for a shaker test, the reference sensor for field data.
    """
    if not 0 <= overlap < 1:
        raise ValueError("overlap must be in [0, 1)")
    n_samples = data.shape[0]
    if n_samples < nfft:
        raise ValueError(f"Record ({n_samples} samples) shorter than nfft ({nfft}); lower the resolution")
    x = np.asarray(data, dtype=float).T  # (nch, N)
    b = x[reference][None, :]
    welch_kwargs = dict(fs=fs, window="hann", nperseg=nfft, noverlap=int(nfft * overlap), detrend="constant", axis=-1)

    # scipy's csd(x, y) = E[conj(X) Y], so csd(b, x) is G_bx as needed for H1.
    f, Gbx = scipy.signal.csd(b, x, **welch_kwargs)  # broadcasts b against every channel
    _, Gxx = scipy.signal.welch(x, **welch_kwargs)
    Gbb = Gxx[reference]

    with np.errstate(divide="ignore", invalid="ignore"):
        T = Gbx / Gbb
        coh = np.abs(Gbx) ** 2 / (Gbb * Gxx)
    T = np.nan_to_num(T)
    coh = np.clip(np.nan_to_num(coh), 0.0, 1.0)

    hop_samples = nfft - int(nfft * overlap)
    n_avg = 1 + (n_samples - nfft) // hop_samples
    return Spectra(f=f, T=T.T, coh=coh.T, Gbb=Gbb, Gxx=Gxx.T, nfft=nfft, n_avg=n_avg)


def combine_controls(Gxx: np.ndarray, controls: np.ndarray, gains: np.ndarray, scheme: str | None) -> np.ndarray:
    """The control ASD a vibration controller holds to the profile, in table units (units^2/Hz).

    Each control's ASD is divided by its gain^2 (g = d.e: a sensor at an angle to the
    excitation axis reads g x the table motion) and the results are averaged or maxed line by
    line, as controllers do with several control channels. One control: its ASD / g^2.
    ``Gxx`` is (nf, nch).
    """
    G_table = Gxx[:, controls] / np.asarray(gains, dtype=float)[None, :] ** 2
    if G_table.shape[1] == 1:
        return G_table[:, 0]
    if scheme == "average":
        return G_table.mean(axis=1)
    if scheme == "max":
        return G_table.max(axis=1)
    raise ValueError(f"Unknown control_scheme {scheme!r}")
