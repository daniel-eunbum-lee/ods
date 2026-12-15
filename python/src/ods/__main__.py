"""Command line: ``ods synth`` makes a synthetic test, ``ods run <test_dir>`` computes ODS,
``ods transient <test_dir>`` computes the time-domain ODS of a shock or other transient."""

from __future__ import annotations

import argparse
import sys
import time
import warnings
from pathlib import Path

import numpy as np

from .io import _check_size, _in_folder, load_test, npz_bytes
from .pipeline import export, run
from .shapes import mac
from .viewer import build_viewer


def _cmd_synth(a: argparse.Namespace) -> None:
    from .synth import build_box_model, simulate, simulate_shock, write_test

    t0 = time.perf_counter()
    model = build_box_model()
    if a.shock:
        duration = 1.0 if a.duration is None else a.duration
        sim = simulate_shock(model, a.axis, a.fs, duration, pulse_ms=a.pulse_ms, peak=a.peak, seed=a.seed)
    else:
        sim = simulate(model, a.axis, a.fs, 60.0 if a.duration is None else a.duration, seed=a.seed)
    write_test(Path(a.out), model, sim, fmt=a.format)
    m = sim["modes"]
    level = f"{a.pulse_ms:g} ms {a.peak:g} g half-sine" if a.shock else f"input {sim['grms_input']:.2f} grms"
    print(f"Wrote synthetic test to {a.out} ({sim['data'].shape[0]} samples x {sim['data'].shape[1]} ch, "
          f"{level}, {time.perf_counter() - t0:.1f} s)")
    print("True modes (Hz, zeta, participation along excitation):")
    for f, z, g in zip(m.fn, m.zeta, m.participation):
        print(f"  {f:8.1f}  {z:.2f}  {g:+.3f}")


def _compare_truth(res, truth_path: Path) -> None:
    """Match each ODS peak to the nearest true mode and report MAC on measured DOFs."""
    # truth.npz is picked up from the test folder automatically: same size guard as the time file.
    _check_size(npz_bytes(truth_path, ("node_ids", "fn", "phi"), numeric="phi"), truth_path)
    tr = np.load(truth_path)
    t = res.test
    node_index = {int(n): i for i, n in enumerate(tr["node_ids"])}
    resp = t.responses
    if not t.has_control:  # field data: skip channels on nodes the model does not have (e.g. a fixture)
        resp = np.array([c for c in resp if int(t.channel_nodes[c]) in node_index], dtype=int)
    rows, signs = _truth_rows(t, node_index, resp)
    if not t.has_control:
        print("\nPeak vs. nearest true mode, MAC of the absolute ODS on measured DOFs (no control: absolute view only):")
        print(f"  {'ODS f':>8}  {'true fn':>8}  {'Δf':>6}  {'MAC abs':>7}  {'MPC abs':>7}  {'γ² wtd':>6}")
        for p in res.peaks:
            j = int(np.argmin(np.abs(tr["fn"] - p.f)))
            m_abs = mac(res.spectra.T[p.index, resp], tr["phi"][rows, j] * signs)
            print(f"  {p.f:8.2f}  {tr['fn'][j]:8.2f}  {p.f - tr['fn'][j]:+6.2f}  {m_abs:7.3f}  {p.mpc:7.3f}  {p.coh:6.3f}")
        return
    print("\nPeak vs. nearest true mode, MAC on measured DOFs for each view of the ODS:")
    print("  (abs = absolute T, rel = relative to table, el = rigid-body removed from ODS and mode)")
    print(f"  {'ODS f':>8}  {'true fn':>8}  {'Δf':>6}  {'MAC abs':>7}  {'MAC rel':>7}  {'MAC el':>6}  {'MPC abs':>7}  {'γ² wtd':>6}")
    for p in res.peaks:
        j = int(np.argmin(np.abs(tr["fn"] - p.f)))
        phi = tr["phi"][rows, j] * signs
        k = p.index
        m_abs = mac(res.spectra.T[k, resp], phi)
        m_rel = mac(res.disp[k, resp], phi)
        m_el = mac(res.disp_el[k, resp], res.rigid_R @ phi)
        print(f"  {p.f:8.2f}  {tr['fn'][j]:8.2f}  {p.f - tr['fn'][j]:+6.2f}  {m_abs:7.3f}  {m_rel:7.3f}  {m_el:6.3f}  {p.mpc:7.3f}  {p.coh:6.3f}")


def _cmd_run(a: argparse.Namespace) -> None:
    t0 = time.perf_counter()
    test = load_test(a.test_dir)
    res = run(test, df=a.df, band=(a.fmin, a.fmax), prominence_db=a.prominence, min_coh=a.min_coh)
    out = Path(a.out)
    files = export(res, out)
    viewer = build_viewer(res, out / "ods_viewer.html", title=a.title or Path(a.test_dir).name)
    sp = res.spectra
    print(f"{len(test.channel_names)} channels, fs {test.fs:g} Hz, nfft {sp.nfft} (Δf {sp.f[1]:.3f} Hz), "
          f"{sp.n_avg} averages, {time.perf_counter() - t0:.1f} s")
    if test.has_control and test.controls.size > 1:
        print(f"{test.controls.size} controls ({test.control_scheme}), phase reference {test.channel_names[test.control]}")
    print(f"{len(res.peaks)} peaks: " + ", ".join(f"{p.f:.1f}" for p in res.peaks) + " Hz")
    for f in files + [viewer]:
        print(f"  wrote {f}")
    truth = _in_folder(Path(a.test_dir), "truth.npz")
    if truth.exists():
        _compare_truth(res, truth)


def _truth_rows(t, node_index: dict[int, int], resp: np.ndarray) -> tuple[list[int], np.ndarray]:
    """Truth DOF row and sign per response channel (the synthetic sensors are axis-aligned)."""
    rows = [3 * node_index[t.channel_nodes[c]] + int(np.argmax(np.abs(t.channel_dirs[c]))) for c in resp]
    signs = np.array([np.sign(t.channel_dirs[c][np.argmax(np.abs(t.channel_dirs[c]))]) for c in resp])
    return rows, signs


def _compare_shock_truth(res, truth_path: Path) -> None:
    """At each event, compare the relative and elastic displacement with the synthetic truth."""
    _check_size(npz_bytes(truth_path, ("node_ids", "t", "u_rel"), numeric="u_rel"), truth_path)
    tr = np.load(truth_path)
    if "u_rel" not in tr.files or not res.test.has_control:
        return  # a random-vibration truth file (nothing to compare in time), or field data
    t = res.test
    node_index = {int(n): i for i, n in enumerate(tr["node_ids"])}
    resp = np.array([c for c in t.responses if int(t.channel_nodes[c]) in node_index], dtype=int)
    if resp.size == 0:
        return
    rows, signs = _truth_rows(t, node_index, resp)
    u_true = tr["u_rel"]  # load once: each NpzFile access decompresses the member again
    i0 = int(round(res.t[0] * t.fs))
    # The elastic truth needs every response channel (R is built over all of them): with some
    # channels missing from the truth, compare the relative view only.
    full = resp.size == t.responses.size
    print("\nEvent vs. synthetic truth (unfiltered), on measured DOFs:")
    print(f"  {'t (s)':>8}  {'MAC rel':>7}  {'MAC el':>6}  {'|u_rel| / truth':>15}")
    for e in res.events:
        u = u_true[i0 + e.index, rows] * signs
        m_rel = mac(res.disp_rel[e.index, resp], u)
        m_el = mac(res.disp_el[e.index, resp], res.rigid_R @ u) if full else float("nan")
        ratio = np.linalg.norm(res.disp_rel[e.index, resp]) / max(np.linalg.norm(u), 1e-30)
        print(f"  {e.t:8.4f}  {m_rel:7.4f}  {m_el:6.4f}  {ratio:15.3f}")


def _cmd_transient(a: argparse.Namespace) -> None:
    from .transient import export_transient, run_transient
    from .viewer import VIEWER_WARN_BYTES, build_transient_viewer

    if a.max_points < 2:
        raise ValueError(f"--max-points must be >= 2, got {a.max_points}")
    t0 = time.perf_counter()
    test = load_test(a.test_dir)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        res = run_transient(test, t0=a.t0, t1=a.t1, hp=a.hp, lp=a.lp, baseline=a.baseline, n_events=a.n_events, min_spacing=a.min_spacing,
                            svd=not a.no_svd, svd_rank=a.svd_rank)
    for w in caught:
        print(f"ods: warning: {w.message}", file=sys.stderr)
    out = Path(a.out)
    files = export_transient(res, out, max_points=a.max_points)
    viewer = build_transient_viewer(res, out / "ods_transient_viewer.html", title=a.title or Path(a.test_dir).name, max_points=a.max_points)
    if viewer.stat().st_size > VIEWER_WARN_BYTES:
        print(f"note: {viewer.name} is {viewer.stat().st_size / 2**20:.0f} MB; lower --max-points or the window if it opens slowly", file=sys.stderr)
    lp = "none" if res.lp is None else f"{res.lp:g} Hz"
    print(f"{len(test.channel_names)} channels, fs {test.fs:g} Hz, window {res.window[0]:g}-{res.window[1]:g} s "
          f"({res.t.size} samples), high-pass {res.hp:g} Hz, low-pass {lp}, baseline {res.baseline:g} s, {time.perf_counter() - t0:.1f} s")
    if res.svd_rank_auto == 0 and res.svd_dirs > 0 and a.svd_rank is None:
        state = "none" if res.svd else "off"
        print(f"SVD noise removal: {state} (no direction stands above the noise; the data are unchanged either way)")
    elif res.svd:
        how = "auto" if a.svd_rank is None else f"set by --svd-rank; auto {res.svd_rank_auto}"
        print(f"SVD noise removal: rank {res.svd_rank} of {res.svd_dirs} ({how})")
    else:
        print(f"SVD noise removal: off (rank {res.svd_rank} of {res.svd_dirs} in the viewer's switch)")
    print(f"{len(res.events)} events ({res.event_view} displacement): "
          + ", ".join(f"{e.t:.4f} s ({e.norm_mm:.3g} mm)" for e in res.events))
    for f in files + [viewer]:
        print(f"  wrote {f}")
    truth = _in_folder(Path(a.test_dir), "truth.npz")
    if truth.exists():
        _compare_shock_truth(res, truth)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="ods", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("synth", help="generate a synthetic shaker test")
    s.add_argument("--out", default="data/synthetic", help="test folder to write (default: data/synthetic)")
    s.add_argument("--axis", default="Z", choices=["X", "Y", "Z"], help="shaker excitation axis (default: Z)")
    s.add_argument("--fs", type=float, default=5120.0, help="sample rate, Hz (default: 5120)")
    s.add_argument("--duration", type=float, default=None, help="seconds (default 60; 1 with --shock)")
    s.add_argument("--seed", type=int, default=1, help="random seed; the same seed gives the same data (default: 1)")
    s.add_argument("--format", default="npz", choices=["npz", "mat", "csv"], help="time-history file format (default: npz)")
    s.add_argument("--shock", action="store_true", help="a half-sine shock instead of random vibration")
    s.add_argument("--pulse-ms", type=float, default=11.0, help="shock pulse duration, ms (default: 11)")
    s.add_argument("--peak", type=float, default=20.0, help="shock peak acceleration, g (default: 20)")
    s.set_defaults(func=_cmd_synth)

    r = sub.add_parser("run", help="compute ODS for a test directory")
    r.add_argument("test_dir", help="test folder to read (see docs/data-format.md)")
    r.add_argument("--out", default="outputs", help="folder for the viewer, tables and results (default: outputs)")
    r.add_argument("--df", type=float, default=0.625, help="target frequency resolution, Hz (default: 0.625)")
    r.add_argument("--fmin", type=float, default=20.0, help="lower edge of the analysis band, Hz (default: 20)")
    r.add_argument("--fmax", type=float, default=2000.0, help="upper edge of the analysis band, Hz (default: 2000)")
    r.add_argument("--prominence", type=float, default=3.0, help="peak prominence, dB (default: 3)")
    r.add_argument("--min-coh", type=float, default=0.5, help="lowest power-weighted coherence, 0 to 1, for a peak to be kept (default: 0.5)")
    r.add_argument("--title", default=None, help="heading shown in the viewer (default: the test folder name)")
    r.set_defaults(func=_cmd_run)

    tr = sub.add_parser("transient", help="time-domain ODS of a shock or other transient")
    tr.add_argument("test_dir", help="test folder to read (see docs/data-format.md)")
    tr.add_argument("--out", default="outputs", help="folder for the viewer, tables and results (default: outputs)")
    tr.add_argument("--t0", type=float, default=None, help="window start, s (default: record start)")
    tr.add_argument("--t1", type=float, default=None, help="window end, s (default: record end)")
    tr.add_argument("--hp", type=float, default=5.0,
                    help="high-pass corner, Hz: about 1/4 of the lowest mode of interest; lower lets integrated noise and drift in (default: 5)")
    tr.add_argument("--lp", type=float, default=None, help="low-pass corner, Hz (default: none)")
    tr.add_argument("--baseline", type=float, default=None, help="offset-removal span at the window start, s (default 5%% of the window; 0: none)")
    tr.add_argument("--n-events", type=int, default=5, help="instants of largest deflection to report (default: 5)")
    tr.add_argument("--min-spacing", type=float, default=0.01, help="minimum time between events, s (default: 0.01)")
    tr.add_argument("--no-svd", action="store_true",
                    help="keep the spatially incoherent noise (default: remove it with a truncated SVD; the viewer can switch either way)")
    tr.add_argument("--svd-rank", type=int, default=None,
                    help="directions the SVD keeps (default: automatic, Gavish-Donoho threshold)")
    tr.add_argument("--max-points", type=int, default=4000, help="time samples kept in the viewer and time-history CSV (default: 4000)")
    tr.add_argument("--title", default=None, help="heading shown in the viewer (default: the test folder name)")
    tr.set_defaults(func=_cmd_transient)

    a = ap.parse_args(argv)
    try:
        a.func(a)
    except (OSError, ValueError) as e:  # bad or missing input: a message, not a traceback
        raise SystemExit(f"ods: error: {e}") from None


if __name__ == "__main__":
    main()
