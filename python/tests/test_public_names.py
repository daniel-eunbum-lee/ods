"""Characterization test: pins today's public names (issue #35), not correct behaviour.

Each set below is exactly what the tool reports today: NPZ keys, CSV headers, the options
``--help`` lists, ``dataclasses.fields`` of the result objects and the signatures of the
documented functions. A rename pull request changes a set on purpose, in the same commit as the
rename (docs/se/rename-inventory.md). Through 0.7.x the NPZ keys keep their old names beside the
new ones (D-19, D-26); old command-line options, keywords and fields are kept by hidden options,
``**kwargs`` and warning aliases that these sets do not show, so the rename pull requests test
them separately (D-15, D-29). Any other change to a set is an unplanned interface change.
"""

from __future__ import annotations

import dataclasses
import inspect
import re
from pathlib import Path

import numpy as np
import pytest
from test_reference_role import _make_field

from ods.__main__ import main
import ods.io as ods_io
from ods.io import load_test
from ods.pipeline import SpectralResults, export_results, run
from ods.shapes import Peak
from ods.spectra import Spectra
from ods.synth import build_box_model, simulate, write_test
from ods.transient import Event, TransientResults, export_transient, run_transient

# ---------------------------------------------------------------- expected names

SPECTRAL_NPZ_FIELD = {
    "Gbb", "Gxx", "T", "channel_dirs", "channel_nodes", "channels", "coherence", "disp_mm_per_unit", "f", "fs",
    "n_avg", "nfft", "peak_coh_weighted", "peak_f", "peak_index", "peak_mpc_abs", "peak_shapes_mm_per_unit",
    "reference_channel", "reference_role",
}  # fmt: skip
SPECTRAL_NPZ_CONTROL = SPECTRAL_NPZ_FIELD | {
    "control_asd", "T_elastic", "T_rel", "control_channels", "control_scheme", "control_scale", "disp_elastic_mm_per_unit",
    "peak_shapes_elastic_mm_per_unit", "rigid_projector",
    "Gctrl", "ctrl_scale", "rigid_R",  # old key names, same values, through 0.7.x
}  # fmt: skip
TRANSIENT_NPZ_CONTROL = {
    "acc", "acc_elastic", "acc_rel", "channel_dirs", "channel_nodes", "channels", "control_channels",
    "disp_elastic_mm", "disp_mm", "disp_rel_mm", "event_channel", "event_index", "event_norm_mm", "event_t",
    "event_view", "fs", "highpass_hz", "lowpass_hz", "min_spacing_s", "reference_role", "rigid_projector", "svd_applied",
    "svd_n_directions", "svd_noise", "svd_rank", "svd_rank_auto", "svd_singular_values", "t", "start_s", "end_s", "baseline_s",
    "table_acc", "table_disp_mm", "units",
    "baseline", "hp", "lp", "min_spacing", "rigid_R", "svd", "svd_dirs", "svd_s", "t0", "t1",  # old key names, through 0.7.x
}  # fmt: skip
TRUTH_NPZ_RANDOM = {"fn", "node_ids", "participation", "phi", "zeta"}
TRUTH_NPZ_SHOCK = TRUTH_NPZ_RANDOM | {"t", "disp_rel_mm", "u_rel"}  # u_rel: old key name, through 0.7.x

PEAKS_CSV_FIELD = "peak,f_hz,mpc_abs,channel,node,dx,dy,dz,T_mag,T_phase_deg,disp_mm_per_g_ref,disp_phase_deg,coherence"
PEAKS_CSV_CONTROL = (
    "peak,f_hz,mpc_abs,channel,node,dx,dy,dz,T_mag,T_phase_deg,T_rel_mag,T_rel_phase_deg,disp_rel_mm_per_g,"
    "disp_rel_phase_deg,disp_elastic_mm_per_g,disp_elastic_phase_deg,coherence"
)
EVENTS_CSV_CONTROL = "event,t_s,norm_mm,channel,node,dx,dy,dz,acc_g,disp_mm,acc_rel_g,disp_rel_mm,acc_elastic_g,disp_elastic_mm"

# --help shows the new spellings only; the old ones (--hp, --t0, ...) still work through 0.7.x, hidden
CLI_OPTIONS = {
    "synth": {"--out", "--axis", "--fs", "--duration-s", "--seed", "--format", "--shock", "--pulse-ms", "--peak-g"},
    "run": {"--out", "--df", "--fmin-hz", "--fmax-hz", "--prominence-db", "--min-coh", "--title", "--allow-outside-links"},
    "transient": {
        "--out", "--start-s", "--end-s", "--highpass-hz", "--lowpass-hz", "--baseline-s", "--n-events", "--min-spacing-s",
        "--no-svd", "--svd-rank", "--max-points", "--title", "--allow-outside-links",
    },
}  # fmt: skip

FIELDS = {
    ods_io.TestData: [  # imported via the module so pytest does not try to collect it as a test class
        "fs", "units", "excitation_axis", "data", "channel_names", "channel_nodes", "channel_dirs", "control", "node_ids",
        "node_xyz", "node_is_base", "lines", "reference", "controls", "control_scheme",
    ],
    SpectralResults: [
        "test", "spectra", "T_rel", "T_elastic", "disp_mm_per_unit", "disp_elastic_mm_per_unit", "rigid_projector", "peaks", "band_hz",
        "control_asd", "control_scale",
    ],
    Spectra: ["f", "T", "coh", "Gbb", "Gxx", "nfft", "n_avg"],
    Peak: ["bin_index", "f", "indicator_db", "coh_weighted", "mpc"],
    TransientResults: [
        "test", "t", "window_s", "highpass_hz", "lowpass_hz", "baseline_s", "acc", "disp_mm", "acc_rel", "disp_rel_mm",
        "acc_elastic", "disp_elastic_mm", "table_acc", "table_disp_mm", "rigid_projector", "events", "min_spacing_s", "svd_applied",
        "svd_rank", "svd_rank_auto", "svd_n_directions", "svd_singular_values", "svd_noise", "events_raw", "events_svd", "acc_raw",
        "disp_raw_mm",
    ],
    Event: ["sample_index", "t", "norm_mm", "channel"],
}  # fmt: skip

SIGNATURES = {
    run: ["test", "df", "band_hz", "prominence_db", "min_coh"],
    export_results: ["res", "out_dir"],
    run_transient: ["test", "start_s", "end_s", "highpass_hz", "lowpass_hz", "baseline_s", "n_events", "min_spacing_s", "svd", "svd_rank"],
    export_transient: ["res", "out_dir", "max_points"],
    load_test: ["test_dir", "allow_outside_links"],
}

# ---------------------------------------------------------------- fixtures


@pytest.fixture(scope="module")
def outputs(tmp_path_factory) -> dict[str, Path]:
    """Output folders of a shaker test, the same test as field data, and a shock test, plus the test folders."""
    root = tmp_path_factory.mktemp("names")
    model = build_box_model()
    write_test(root / "shaker", model, simulate(model, "Z", fs=2048.0, duration_s=8.0, seed=3))
    _make_field(root / "shaker", root / "field")
    main(["synth", "--out", str(root / "shock"), "--shock", "--fs", "4096"])
    for name in ("shaker", "field"):
        export_results(run(load_test(root / name), df=2.0), root / f"out_{name}")
    export_transient(run_transient(load_test(root / "shock")), root / "out_shock")
    return {name: root / name for name in ("shaker", "field", "shock", "out_shaker", "out_field", "out_shock")}


def _npz_keys(path: Path) -> set[str]:
    with np.load(path) as z:
        return set(z.files)


def _header(path: Path) -> str:
    return path.read_text(encoding="utf-8").splitlines()[0]


# ---------------------------------------------------------------- outputs


@pytest.mark.parametrize(
    ("folder", "expected"),
    [("out_shaker", SPECTRAL_NPZ_CONTROL), ("out_field", SPECTRAL_NPZ_FIELD)],
)
def test_spectral_npz_keys(outputs, folder, expected):
    assert _npz_keys(outputs[folder] / "ods_results.npz") == expected


def test_transient_npz_keys(outputs):
    assert _npz_keys(outputs["out_shock"] / "transient_results.npz") == TRANSIENT_NPZ_CONTROL


def test_truth_npz_keys(outputs):
    assert _npz_keys(outputs["shaker"] / "truth.npz") == TRUTH_NPZ_RANDOM
    assert _npz_keys(outputs["shock"] / "truth.npz") == TRUTH_NPZ_SHOCK


@pytest.mark.parametrize(("folder", "expected"), [("out_shaker", PEAKS_CSV_CONTROL), ("out_field", PEAKS_CSV_FIELD)])
def test_peaks_csv_header(outputs, folder, expected):
    assert _header(outputs[folder] / "ods_peaks.csv") == expected


@pytest.mark.parametrize("folder", ["out_shaker", "out_field"])
def test_spectral_csv_headers(outputs, folder):
    """Per-channel columns: ``f_hz`` first, then the channel name with a fixed suffix (units here: g)."""
    names = [str(c) for c in np.load(outputs[folder] / "ods_results.npz")["channels"]]
    out = outputs[folder]
    assert _header(out / "transmissibility.csv").split(",") == ["f_hz"] + [f"{n}_mag" for n in names] + [f"{n}_phase_deg" for n in names]
    assert _header(out / "coherence.csv").split(",") == ["f_hz"] + names
    assert _header(out / "asd.csv").split(",") == ["f_hz"] + [f"{n}_g^2/Hz" for n in names]


def test_transient_csv_headers(outputs):
    out = outputs["out_shock"]
    assert _header(out / "transient_events.csv") == EVENTS_CSV_CONTROL
    columns = _header(out / "transient_time_histories.csv").split(",")
    assert columns[0] == "t_s"
    assert columns[1:] and all(re.fullmatch(r".+_(absolute|relative|elastic)_disp_mm", c) for c in columns[1:])


def test_output_file_names(outputs):
    assert {p.name for p in outputs["out_shaker"].iterdir()} >= {
        "ods_results.npz", "ods_peaks.csv", "transmissibility.csv", "coherence.csv", "asd.csv",
    }  # fmt: skip
    assert {p.name for p in outputs["out_shock"].iterdir()} >= {
        "transient_results.npz", "transient_events.csv", "transient_time_histories.csv",
    }  # fmt: skip


# ---------------------------------------------------------------- command line and Python API


@pytest.mark.parametrize("command", sorted(CLI_OPTIONS))
def test_cli_options(command, capsys, monkeypatch):
    monkeypatch.setenv("PYTHON_COLORS", "0")  # Python 3.14 argparse colours help when FORCE_COLOR is set
    with pytest.raises(SystemExit) as exit_info:
        main([command, "--help"])
    assert exit_info.value.code == 0
    help_text = re.sub(r"\x1b\[[0-9;]*m", "", capsys.readouterr().out)  # in case colour is still on
    options = set(re.findall(r"(?<![\w-])--[a-z0-9][a-z0-9-]*", help_text)) - {"--help"}
    assert options == CLI_OPTIONS[command]


@pytest.mark.parametrize("cls", list(FIELDS), ids=lambda c: c.__name__)
def test_result_fields(cls):
    assert [f.name for f in dataclasses.fields(cls)] == FIELDS[cls]


@pytest.mark.parametrize("fn", list(SIGNATURES), ids=lambda f: f.__name__)
def test_documented_function_signatures(fn):
    assert list(inspect.signature(fn).parameters) == SIGNATURES[fn]
