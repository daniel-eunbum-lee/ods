"""Command line: ``ods synth`` makes a synthetic test, ``ods run <test_dir>`` computes ODS,
``ods transient <test_dir>`` computes the time-domain ODS of a shock or other transient."""

from __future__ import annotations

import argparse
import sys
import time
import warnings
import zipfile
from pathlib import Path
from typing import Any

import numpy as np

from ._compat import REMOVED_IN
from .io import _check_size, _in_folder, load_test, npz_bytes
from .pipeline import export_results, run
from .shapes import mac
from .viewer import build_viewer


class _StoreOption(argparse.Action):
    """Store an option's value and remember whether its deprecated old spelling gave it.

    argparse would silently keep the last of an option and its old spelling; giving both is an
    error instead, as for the Python keywords (``ods._compat.renamed_kwargs``).
    """

    # Not named `deprecated`: argparse 3.13+ sets an instance attribute of that name on every action.
    is_old_spelling = False

    def __init__(self, option_strings: list[str], dest: str, pair: tuple[str, str], **kwargs: Any) -> None:
        super().__init__(option_strings, dest, **kwargs)
        self.pair = pair  # (new spelling, old spelling)

    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: Any, option_string: str | None = None) -> None:
        given = namespace.__dict__.setdefault("_spelling_given", {})
        if given.get(self.dest, self.is_old_spelling) != self.is_old_spelling:
            new, old = self.pair
            parser.error(f"give {new} or its deprecated old name {old}, not both")
        given[self.dest] = self.is_old_spelling
        setattr(namespace, self.dest, values)


class _DeprecatedOption(_StoreOption):
    """The old spelling of a renamed option (issue #35): hidden from --help, warns on stderr, works through 0.7.x."""

    is_old_spelling = True

    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: Any, option_string: str | None = None) -> None:
        new, old = self.pair
        print(f"ods: warning: {old} is deprecated and will be removed in {REMOVED_IN}; use {new}", file=sys.stderr)
        super().__call__(parser, namespace, values, option_string)


def _add_renamed_option(parser: argparse.ArgumentParser, new: str, old: str, **kwargs: Any) -> None:
    """Add option ``new`` and its deprecated old spelling ``old``, which sets the same value.

    The value is stored under ``new`` without the dashes (``--highpass-hz`` -> ``highpass_hz``).
    Only ``new`` is shown by --help; ``old`` prints a warning naming ``new`` (inventory §1).
    """
    dest = new.lstrip("-").replace("-", "_")
    parser.add_argument(new, dest=dest, action=_StoreOption, pair=(new, old), **kwargs)
    old_kwargs = {key: value for key, value in kwargs.items() if key not in ("default", "help")}  # type, choices, ...
    parser.add_argument(old, dest=dest, action=_DeprecatedOption, pair=(new, old), default=argparse.SUPPRESS, help=argparse.SUPPRESS, **old_kwargs)


def _cmd_synth(args: argparse.Namespace) -> None:
    from .synth import build_box_model, simulate, simulate_shock, write_test

    start_time = time.perf_counter()
    model = build_box_model()
    if args.shock:
        duration_s = 1.0 if args.duration_s is None else args.duration_s
        sim = simulate_shock(model, args.axis, args.fs, duration_s, pulse_ms=args.pulse_ms, peak_g=args.peak_g, seed=args.seed)
    else:
        sim = simulate(model, args.axis, args.fs, 60.0 if args.duration_s is None else args.duration_s, seed=args.seed)
    write_test(Path(args.out), model, sim, fmt=args.format)
    modes = sim["modes"]
    level = f"{args.pulse_ms:g} ms {args.peak_g:g} g half-sine" if args.shock else f"input {sim['grms_input']:.2f} grms"
    print(
        f"Wrote synthetic test to {args.out} ({sim['data'].shape[0]} samples x {sim['data'].shape[1]} ch, "
        f"{level}, {time.perf_counter() - start_time:.1f} s)"
    )
    print("True modes (Hz, zeta, participation along excitation):")
    for fn_hz, zeta, gamma in zip(modes.fn, modes.zeta, modes.participation):
        print(f"  {fn_hz:8.1f}  {zeta:.2f}  {gamma:+.3f}")


def _compare_truth(res, truth_path: Path) -> None:
    """Match each ODS peak to the nearest true mode and report MAC on measured DOFs."""
    # truth.npz is picked up from the test folder automatically: same size guard as the time file.
    _check_size(npz_bytes(truth_path, ("node_ids", "fn", "phi"), numeric="phi"), truth_path)
    truth = np.load(truth_path)
    test = res.test
    node_index = {int(n): i for i, n in enumerate(truth["node_ids"])}
    resp = test.responses
    if not test.has_control:  # field data: skip channels on nodes the model does not have (e.g. a fixture)
        resp = np.array([c for c in resp if int(test.channel_nodes[c]) in node_index], dtype=int)
    rows, signs = _truth_rows(test, node_index, resp)
    if not test.has_control:
        print("\nPeak vs. nearest true mode, MAC of the absolute ODS on measured DOFs (no control: absolute view only):")
        print(f"  {'ODS f':>8}  {'true fn':>8}  {'Δf':>6}  {'MAC abs':>7}  {'MPC abs':>7}  {'γ² wtd':>6}")
        for peak in res.peaks:
            mode_index = int(np.argmin(np.abs(truth["fn"] - peak.f)))
            mac_abs = mac(res.spectra.T[peak.bin_index, resp], truth["phi"][rows, mode_index] * signs)
            fn_true = truth["fn"][mode_index]
            print(f"  {peak.f:8.2f}  {fn_true:8.2f}  {peak.f - fn_true:+6.2f}  {mac_abs:7.3f}  {peak.mpc:7.3f}  {peak.coh_weighted:6.3f}")
        return
    print("\nPeak vs. nearest true mode, MAC on measured DOFs for each view of the ODS:")
    print("  (abs = absolute T, rel = relative to table, el = rigid-body removed from ODS and mode)")
    print(f"  {'ODS f':>8}  {'true fn':>8}  {'Δf':>6}  {'MAC abs':>7}  {'MAC rel':>7}  {'MAC el':>6}  {'MPC abs':>7}  {'γ² wtd':>6}")
    for peak in res.peaks:
        mode_index = int(np.argmin(np.abs(truth["fn"] - peak.f)))
        phi = truth["phi"][rows, mode_index] * signs
        bin_index = peak.bin_index
        mac_abs = mac(res.spectra.T[bin_index, resp], phi)
        mac_rel = mac(res.disp_mm_per_unit[bin_index, resp], phi)
        mac_elastic = mac(res.disp_elastic_mm_per_unit[bin_index, resp], res.rigid_projector @ phi)
        fn_true = truth["fn"][mode_index]
        print(
            f"  {peak.f:8.2f}  {fn_true:8.2f}  {peak.f - fn_true:+6.2f}  {mac_abs:7.3f}  {mac_rel:7.3f}  {mac_elastic:6.3f}  "
            f"{peak.mpc:7.3f}  {peak.coh_weighted:6.3f}"
        )


def _cmd_run(args: argparse.Namespace) -> None:
    start_time = time.perf_counter()
    test = load_test(args.test_dir, allow_outside_links=args.allow_outside_links)
    res = run(test, df=args.df, band_hz=(args.fmin_hz, args.fmax_hz), prominence_db=args.prominence_db, min_coh=args.min_coh)
    out = Path(args.out)
    files = export_results(res, out)
    viewer = build_viewer(res, out / "ods_viewer.html", title=args.title or Path(args.test_dir).name)
    spectra = res.spectra
    print(
        f"{len(test.channel_names)} channels, fs {test.fs:g} Hz, nfft {spectra.nfft} (Δf {spectra.f[1]:.3f} Hz), "
        f"{spectra.n_avg} averages, {time.perf_counter() - start_time:.1f} s"
    )
    if test.has_control and test.controls.size > 1:
        print(f"{test.controls.size} controls ({test.control_scheme}), phase reference {test.channel_names[test.control]}")
    print(f"{len(res.peaks)} peaks: " + ", ".join(f"{p.f:.1f}" for p in res.peaks) + " Hz")
    for written in files + [viewer]:
        print(f"  wrote {written}")
    truth_path = _in_folder(Path(args.test_dir), "truth.npz", args.allow_outside_links)
    if truth_path.exists():
        _compare_truth(res, truth_path)


def _truth_rows(test, node_index: dict[int, int], resp: np.ndarray) -> tuple[list[int], np.ndarray]:
    """Truth DOF row and sign per response channel (the synthetic sensors are axis-aligned)."""
    rows = [3 * node_index[test.channel_nodes[c]] + int(np.argmax(np.abs(test.channel_dirs[c]))) for c in resp]
    signs = np.array([np.sign(test.channel_dirs[c][np.argmax(np.abs(test.channel_dirs[c]))]) for c in resp])
    return rows, signs


def _compare_shock_truth(res, truth_path: Path) -> None:
    """At each event, compare the relative and elastic displacement with the synthetic truth."""
    with zipfile.ZipFile(truth_path) as zip_file:  # the directory only, to pick the key before the size guard
        names = set(zip_file.namelist())
    key = "disp_rel_mm" if {"disp_rel_mm", "disp_rel_mm.npy"} & names else "u_rel"  # u_rel: a truth.npz written before 0.7
    _check_size(npz_bytes(truth_path, ("node_ids", "t", key), numeric=key), truth_path)
    truth = np.load(truth_path)
    if key not in truth.files or not res.test.has_control:
        return  # a random-vibration truth file (nothing to compare in time), or field data
    test = res.test
    node_index = {int(n): i for i, n in enumerate(truth["node_ids"])}
    resp = np.array([c for c in test.responses if int(test.channel_nodes[c]) in node_index], dtype=int)
    if resp.size == 0:
        return
    rows, signs = _truth_rows(test, node_index, resp)
    u_true = truth[key]  # load once: each NpzFile access decompresses the member again
    start_sample = int(round(res.t[0] * test.fs))
    # The elastic truth needs every response channel (R is built over all of them): with some
    # channels missing from the truth, compare the relative view only.
    all_responses_in_truth = resp.size == test.responses.size
    print("\nEvent vs. synthetic truth (unfiltered), on measured DOFs:")
    print(f"  {'t (s)':>8}  {'MAC rel':>7}  {'MAC el':>6}  {'|u_rel| / truth':>15}")
    for event in res.events:
        u_event = u_true[start_sample + event.sample_index, rows] * signs
        mac_rel = mac(res.disp_rel_mm[event.sample_index, resp], u_event)
        mac_elastic = mac(res.disp_elastic_mm[event.sample_index, resp], res.rigid_projector @ u_event) if all_responses_in_truth else float("nan")
        ratio = np.linalg.norm(res.disp_rel_mm[event.sample_index, resp]) / max(np.linalg.norm(u_event), 1e-30)
        print(f"  {event.t:8.4f}  {mac_rel:7.4f}  {mac_elastic:6.4f}  {ratio:15.3f}")


def _cmd_transient(args: argparse.Namespace) -> None:
    from .transient import export_transient, run_transient
    from .viewer import VIEWER_WARN_BYTES, build_transient_viewer

    if args.max_points < 2:
        raise ValueError(f"--max-points must be >= 2, got {args.max_points}")
    start_time = time.perf_counter()
    test = load_test(args.test_dir, allow_outside_links=args.allow_outside_links)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        res = run_transient(
            test,
            start_s=args.start_s,
            end_s=args.end_s,
            highpass_hz=args.highpass_hz,
            lowpass_hz=args.lowpass_hz,
            baseline_s=args.baseline_s,
            n_events=args.n_events,
            min_spacing_s=args.min_spacing_s,
            svd=not args.no_svd,
            svd_rank=args.svd_rank,
        )
    for caught_warning in caught:
        print(f"ods: warning: {caught_warning.message}", file=sys.stderr)
    out = Path(args.out)
    files = export_transient(res, out, max_points=args.max_points)
    viewer = build_transient_viewer(res, out / "ods_transient_viewer.html", title=args.title or Path(args.test_dir).name, max_points=args.max_points)
    if viewer.stat().st_size > VIEWER_WARN_BYTES:
        print(f"note: {viewer.name} is {viewer.stat().st_size / 2**20:.0f} MB; lower --max-points or the window if it opens slowly", file=sys.stderr)
    lowpass_text = "none" if res.lowpass_hz is None else f"{res.lowpass_hz:g} Hz"
    print(
        f"{len(test.channel_names)} channels, fs {test.fs:g} Hz, window {res.window_s[0]:g}-{res.window_s[1]:g} s "
        f"({res.t.size} samples), high-pass {res.highpass_hz:g} Hz, low-pass {lowpass_text}, baseline {res.baseline_s:g} s, "
        f"{time.perf_counter() - start_time:.1f} s"
    )
    if res.svd_rank_auto == 0 and res.svd_n_directions > 0 and args.svd_rank is None:
        state = "none" if res.svd_applied else "off"
        print(f"SVD noise removal: {state} (no direction stands above the noise; the data are unchanged either way)")
    elif res.svd_applied:
        how = "auto" if args.svd_rank is None else f"set by --svd-rank; auto {res.svd_rank_auto}"
        print(f"SVD noise removal: rank {res.svd_rank} of {res.svd_n_directions} ({how})")
    else:
        print(f"SVD noise removal: off (rank {res.svd_rank} of {res.svd_n_directions} in the viewer's switch)")
    print(f"{len(res.events)} events ({res.event_view} displacement): " + ", ".join(f"{e.t:.4f} s ({e.norm_mm:.3g} mm)" for e in res.events))
    for written in files + [viewer]:
        print(f"  wrote {written}")
    truth_path = _in_folder(Path(args.test_dir), "truth.npz", args.allow_outside_links)
    if truth_path.exists():
        _compare_shock_truth(res, truth_path)


def _build_parser() -> argparse.ArgumentParser:
    """The ``ods`` argument parser, with its three commands."""
    parser = argparse.ArgumentParser(prog="ods", description=__doc__)
    subparsers = parser.add_subparsers(dest="cmd", required=True)

    synth_parser = subparsers.add_parser("synth", help="generate a synthetic shaker test")
    synth_parser.add_argument("--out", default="data/synthetic", help="test folder to write (default: data/synthetic)")
    synth_parser.add_argument("--axis", default="Z", choices=["X", "Y", "Z"], help="shaker excitation axis (default: Z)")
    synth_parser.add_argument("--fs", type=float, default=5120.0, help="sample rate, Hz (default: 5120)")
    _add_renamed_option(synth_parser, "--duration-s", "--duration", type=float, default=None, help="record length, s (default 60; 1 with --shock)")
    synth_parser.add_argument("--seed", type=int, default=1, help="random seed; the same seed gives the same data (default: 1)")
    synth_parser.add_argument("--format", default="npz", choices=["npz", "mat", "csv"], help="time-history file format (default: npz)")
    synth_parser.add_argument("--shock", action="store_true", help="a half-sine shock instead of random vibration")
    synth_parser.add_argument("--pulse-ms", type=float, default=11.0, help="shock pulse duration, ms (default: 11)")
    _add_renamed_option(synth_parser, "--peak-g", "--peak", type=float, default=20.0, help="shock peak acceleration, g (default: 20)")
    synth_parser.set_defaults(func=_cmd_synth)

    run_parser = subparsers.add_parser("run", help="compute ODS for a test directory")
    run_parser.add_argument("test_dir", help="test folder to read (see docs/data-format.md)")
    run_parser.add_argument("--out", default="outputs", help="folder for the viewer, tables and results (default: outputs)")
    run_parser.add_argument("--df", type=float, default=0.625, help="target frequency resolution, Hz (default: 0.625)")
    _add_renamed_option(run_parser, "--fmin-hz", "--fmin", type=float, default=20.0, help="lower edge of the analysis band, Hz (default: 20)")
    _add_renamed_option(run_parser, "--fmax-hz", "--fmax", type=float, default=2000.0, help="upper edge of the analysis band, Hz (default: 2000)")
    _add_renamed_option(run_parser, "--prominence-db", "--prominence", type=float, default=3.0, help="peak prominence, dB (default: 3)")
    run_parser.add_argument(
        "--min-coh", type=float, default=0.5, help="lowest power-weighted coherence, 0 to 1, for a peak to be kept (default: 0.5)"
    )
    run_parser.add_argument("--title", default=None, help="heading shown in the viewer (default: the test folder name)")
    run_parser.add_argument(
        "--allow-outside-links",
        action="store_true",
        help="accept input files that are links to files outside the test folder, such as a large time file kept elsewhere "
        "(default: refuse them, since a folder from someone else could link to any file)",
    )
    run_parser.set_defaults(func=_cmd_run)

    transient_parser = subparsers.add_parser("transient", help="time-domain ODS of a shock or other transient")
    transient_parser.add_argument("test_dir", help="test folder to read (see docs/data-format.md)")
    transient_parser.add_argument("--out", default="outputs", help="folder for the viewer, tables and results (default: outputs)")
    _add_renamed_option(transient_parser, "--start-s", "--t0", type=float, default=None, help="window start, s (default: record start)")
    _add_renamed_option(transient_parser, "--end-s", "--t1", type=float, default=None, help="window end, s (default: record end)")
    _add_renamed_option(
        transient_parser,
        "--highpass-hz",
        "--hp",
        type=float,
        default=5.0,
        help="high-pass corner, Hz: about 1/4 of the lowest mode of interest; lower lets integrated noise and drift in (default: 5)",
    )
    _add_renamed_option(transient_parser, "--lowpass-hz", "--lp", type=float, default=None, help="low-pass corner, Hz (default: none)")
    _add_renamed_option(
        transient_parser,
        "--baseline-s",
        "--baseline",
        type=float,
        default=None,
        help="offset-removal span at the window start, s (default 5%% of the window; 0: none)",
    )
    transient_parser.add_argument("--n-events", type=int, default=5, help="instants of largest deflection to report (default: 5)")
    _add_renamed_option(
        transient_parser, "--min-spacing-s", "--min-spacing", type=float, default=0.01, help="minimum time between events, s (default: 0.01)"
    )
    transient_parser.add_argument(
        "--no-svd",
        action="store_true",
        help="keep the spatially incoherent noise (default: remove it with a truncated SVD; the viewer can switch either way)",
    )
    transient_parser.add_argument("--svd-rank", type=int, default=None, help="directions the SVD keeps (default: automatic, Gavish-Donoho threshold)")
    transient_parser.add_argument("--max-points", type=int, default=4000, help="time samples kept in the viewer and time-history CSV (default: 4000)")
    transient_parser.add_argument("--title", default=None, help="heading shown in the viewer (default: the test folder name)")
    transient_parser.add_argument(
        "--allow-outside-links",
        action="store_true",
        help="accept input files that are links to files outside the test folder, such as a large time file kept elsewhere "
        "(default: refuse them, since a folder from someone else could link to any file)",
    )
    transient_parser.set_defaults(func=_cmd_transient)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    vars(args).pop("_spelling_given", None)  # the parser's bookkeeping, not a setting
    try:
        args.func(args)
    except (OSError, ValueError) as err:  # bad or missing input: a message, not a traceback
        raise SystemExit(f"ods: error: {err}") from None


if __name__ == "__main__":
    main()
