"""Old Python public names keep working through 0.7.x with a DeprecationWarning (issue #35, DSR-MNT-10).

Each renamed keyword, result field, class and function of the documented API
(docs/se/rename-inventory.md §2 to §4) still works under its old name, warns with a message naming
the new one, and gives exactly what the new name gives. So does each renamed command-line option
(it warns on stderr), and the NPZ files carry each renamed key under its old name too, with the
same values. The old names go in 0.8.0.
"""

from __future__ import annotations

import dataclasses
import shutil
import warnings

import numpy as np
import pytest
from test_transient import shock  # noqa: F401  (fixture: a shock test folder and its simulation)

import ods.pipeline as pipeline
from ods.__main__ import _build_parser, main
from ods.io import load_test
from ods.pipeline import SpectralResults, export_results, run
from ods.shapes import Peak
from ods.synth import build_box_model, simulate, write_test
from ods.transient import Event, TransientResults, export_transient, run_transient

SPECTRAL_FIELDS = {
    "T_el": "T_elastic", "disp": "disp_mm_per_unit", "disp_el": "disp_elastic_mm_per_unit", "rigid_R": "rigid_projector",
    "band": "band_hz", "G_ctrl": "control_asd", "ctrl_scale": "control_scale",
}  # fmt: skip
TRANSIENT_FIELDS = {
    "window": "window_s", "hp": "highpass_hz", "lp": "lowpass_hz", "baseline": "baseline_s", "disp": "disp_mm",
    "disp_rel": "disp_rel_mm", "acc_el": "acc_elastic", "disp_el": "disp_elastic_mm", "table_disp": "table_disp_mm",
    "rigid_R": "rigid_projector", "min_spacing": "min_spacing_s", "svd": "svd_applied", "svd_dirs": "svd_n_directions",
    "svd_s": "svd_singular_values", "disp_raw": "disp_raw_mm",
}  # fmt: skip
PEAK_FIELDS = {"index": "bin_index", "coh": "coh_weighted"}
EVENT_FIELDS = {"index": "sample_index"}
TRANSIENT_KWARGS = {
    "t0": ("start_s", 0.05), "t1": ("end_s", 0.6), "hp": ("highpass_hz", 10.0), "lp": ("lowpass_hz", 400.0),
    "baseline": ("baseline_s", 0.02), "min_spacing": ("min_spacing_s", 0.02),
}  # fmt: skip
CLI_OPTIONS = {  # command: {old spelling: (new spelling, a value other than the default)}
    "synth": {"--duration": ("--duration-s", "2"), "--peak": ("--peak-g", "30")},
    "run": {"--fmin": ("--fmin-hz", "30"), "--fmax": ("--fmax-hz", "400"), "--prominence": ("--prominence-db", "4")},
    "transient": {
        "--t0": ("--start-s", "0.05"), "--t1": ("--end-s", "0.6"), "--hp": ("--highpass-hz", "10"), "--lp": ("--lowpass-hz", "400"),
        "--baseline": ("--baseline-s", "0.02"), "--min-spacing": ("--min-spacing-s", "0.02"),
    },
}  # fmt: skip
CLI_CASES = [(command, old, new, value) for command, options in CLI_OPTIONS.items() for old, (new, value) in options.items()]
NPZ_KEYS = {  # file: {old key: new key}
    "ods_results.npz": {"rigid_R": "rigid_projector", "Gctrl": "control_asd", "ctrl_scale": "control_scale"},
    "transient_results.npz": {
        "hp": "highpass_hz", "lp": "lowpass_hz", "baseline": "baseline_s", "t0": "start_s", "t1": "end_s",
        "min_spacing": "min_spacing_s", "svd": "svd_applied", "svd_dirs": "svd_n_directions", "svd_s": "svd_singular_values",
        "rigid_R": "rigid_projector",
    },
}  # fmt: skip


@pytest.fixture(scope="module")
def shaker(tmp_path_factory):
    folder = tmp_path_factory.mktemp("deprecated") / "shaker"
    model = build_box_model()
    write_test(folder, model, simulate(model, "Z", fs=1024.0, duration_s=4.0, seed=7))
    return load_test(folder)


@pytest.fixture(scope="module")
def spectral(shaker) -> SpectralResults:
    return run(shaker, df=2.0)


@pytest.fixture(scope="module")
def transient(shock) -> TransientResults:  # noqa: F811
    return run_transient(load_test(shock[0]), lowpass_hz=400.0)


def _assert_alias(obj, old: str, new: str) -> None:
    """Reading ``old`` warns, names ``new`` and returns the very object ``new`` holds; writing it sets ``new``."""
    with pytest.warns(DeprecationWarning, match=rf"\.{old} is deprecated and will be removed in 0\.8\.0; use .*\.{new}$"):
        value = getattr(obj, old)
    assert value is getattr(obj, new)
    copy = dataclasses.replace(obj)
    with pytest.warns(DeprecationWarning, match=rf"\.{old} is deprecated"):
        setattr(copy, old, "sentinel")
    assert getattr(copy, new) == "sentinel"


@pytest.mark.parametrize(("old", "new"), SPECTRAL_FIELDS.items())
def test_old_spectral_result_fields_warn_and_alias_the_new_ones(spectral, old, new):
    _assert_alias(spectral, old, new)


@pytest.mark.parametrize(("old", "new"), TRANSIENT_FIELDS.items())
def test_old_transient_result_fields_warn_and_alias_the_new_ones(transient, old, new):
    _assert_alias(transient, old, new)


@pytest.mark.parametrize(("old", "new"), PEAK_FIELDS.items())
def test_old_peak_fields_warn_and_alias_the_new_ones(spectral, old, new):
    assert spectral.peaks
    _assert_alias(spectral.peaks[0], old, new)


@pytest.mark.parametrize(("old", "new"), EVENT_FIELDS.items())
def test_old_event_fields_warn_and_alias_the_new_ones(transient, old, new):
    assert transient.events
    _assert_alias(transient.events[0], old, new)


@pytest.mark.parametrize("kind", ["spectral", "transient", "peak", "event"])
def test_old_field_names_work_as_constructor_keywords(spectral, transient, kind):
    """Building a result with an old field name as a keyword warns and sets the new field; giving the
    old and the new name together is an error (so ``dataclasses.replace(obj, old=v)``, which passes
    every current field, raises it too: use the new name there)."""
    obj, renamed = {
        "spectral": (spectral, SPECTRAL_FIELDS), "transient": (transient, TRANSIENT_FIELDS),
        "peak": (spectral.peaks[0], PEAK_FIELDS), "event": (transient.events[0], EVENT_FIELDS),
    }[kind]  # fmt: skip
    cls, name = type(obj), type(obj).__name__
    current = {f.name: getattr(obj, f.name) for f in dataclasses.fields(obj)}
    for old, new in renamed.items():
        kwargs = {k: v for k, v in current.items() if k != new} | {old: "sentinel"}
        with pytest.warns(DeprecationWarning, match=rf"^{name}\({old}=\) is deprecated and will be removed in 0\.8\.0; use {new}=$"):
            built = cls(**kwargs)
        assert getattr(built, new) == "sentinel"
    old, new = next(iter(renamed.items()))
    with pytest.raises(TypeError, match=rf"{name}\(\) got both {old}= \(deprecated\) and {new}="):
        dataclasses.replace(obj, **{old: 0})


def test_old_names_are_not_dataclass_fields():
    """The aliases are properties: repr, == and dataclasses.fields show only the new names."""
    for cls, renamed in [(SpectralResults, SPECTRAL_FIELDS), (TransientResults, TRANSIENT_FIELDS), (Peak, PEAK_FIELDS), (Event, EVENT_FIELDS)]:
        names = {f.name for f in dataclasses.fields(cls)}
        assert not names & set(renamed) and set(renamed.values()) <= names


@pytest.mark.parametrize(("old", "new"), [("Results", "SpectralResults"), ("export", "export_results")])
def test_old_module_names_warn_and_are_the_new_objects(old, new):
    with pytest.warns(DeprecationWarning, match=rf"ods\.pipeline\.{old} is deprecated and will be removed in 0\.8\.0; use ods\.pipeline\.{new}$"):
        assert getattr(pipeline, old) is getattr(pipeline, new)
    with pytest.warns(DeprecationWarning, match=rf"ods\.pipeline\.{old} is deprecated"):
        exec(f"from ods.pipeline import {old}", {})
    with pytest.raises(AttributeError, match="has no attribute 'no_such_name'"):
        pipeline.no_such_name  # noqa: B018


def test_old_export_still_writes_the_same_files(spectral, tmp_path):
    with pytest.warns(DeprecationWarning, match="export is deprecated"):
        old_export = pipeline.export
    written_old = old_export(spectral, tmp_path / "old")
    written_new = export_results(spectral, tmp_path / "new")
    assert [p.name for p in written_old] == [p.name for p in written_new]
    for a, b in zip(written_old, written_new):
        if a.suffix == ".npz":  # the zip records the write time, so compare the arrays
            with np.load(a) as za, np.load(b) as zb:
                assert za.files == zb.files
                for key in za.files:
                    np.testing.assert_array_equal(za[key], zb[key])
        else:
            assert a.read_bytes() == b.read_bytes()


def test_old_band_keyword_warns_and_gives_the_same_result(shaker, spectral):
    with pytest.warns(DeprecationWarning, match=r"run\(band=\) is deprecated and will be removed in 0\.8\.0; use band_hz=$"):
        old = run(shaker, df=2.0, band=(20.0, 2000.0))
    assert old.band_hz == spectral.band_hz
    assert [p.bin_index for p in old.peaks] == [p.bin_index for p in spectral.peaks]
    np.testing.assert_array_equal(old.disp_mm_per_unit, spectral.disp_mm_per_unit)


@pytest.mark.parametrize("old", TRANSIENT_KWARGS)
def test_old_run_transient_keywords_warn_and_give_the_same_result(shock, old):  # noqa: F811
    test = load_test(shock[0])
    new, value = TRANSIENT_KWARGS[old]
    with pytest.warns(DeprecationWarning, match=rf"run_transient\({old}=\) is deprecated and will be removed in 0\.8\.0; use {new}=$"):
        res_old = run_transient(test, **{old: value}, svd=False)
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        res_new = run_transient(test, **{new: value}, svd=False)
    assert res_old.window_s == res_new.window_s and res_old.highpass_hz == res_new.highpass_hz
    assert res_old.lowpass_hz == res_new.lowpass_hz and res_old.baseline_s == res_new.baseline_s
    assert res_old.min_spacing_s == res_new.min_spacing_s
    np.testing.assert_array_equal(res_old.disp_mm, res_new.disp_mm)
    assert [e.sample_index for e in res_old.events] == [e.sample_index for e in res_new.events]


@pytest.mark.parametrize(("call", "old", "new"), [("run", "band", "band_hz"), ("run_transient", "hp", "highpass_hz")])
def test_old_and_new_keyword_together_is_an_error(shaker, call, old, new):
    fn = {"run": run, "run_transient": run_transient}[call]
    value = (20.0, 2000.0) if old == "band" else 10.0
    with pytest.raises(TypeError, match=rf"{call}\(\) got both {old}= \(deprecated\) and {new}="):
        fn(shaker, **{old: value, new: value})


def _parse(command: str, *options: str) -> dict:
    """The settings ``ods <command> ... <options>`` parses to (the test folder is not read)."""
    argv = [command] + ([] if command == "synth" else ["test_dir"]) + list(options)
    settings = vars(_build_parser().parse_args(argv))
    settings.pop("_spelling_given", None)  # bookkeeping of which spelling was used
    return settings


@pytest.mark.parametrize(("command", "old", "new", "value"), CLI_CASES)
def test_old_cli_option_warns_and_sets_the_new_option(capsys, command, old, new, value):
    new_settings = _parse(command, new, value)
    assert capsys.readouterr().err == ""
    old_settings = _parse(command, old, value)
    assert capsys.readouterr().err == f"ods: warning: {old} is deprecated and will be removed in 0.8.0; use {new}\n"
    assert old_settings == new_settings
    assert new_settings[new.lstrip("-").replace("-", "_")] == float(value)  # the option was set, not left at its default


@pytest.mark.parametrize("options", [["--hp", "10", "--highpass-hz", "10"], ["--highpass-hz", "10", "--hp", "10"]])
def test_old_and_new_cli_option_together_is_an_error(capsys, options):
    with pytest.raises(SystemExit) as exit_info:
        _parse("transient", *options)
    assert exit_info.value.code == 2
    assert "give --highpass-hz or its deprecated old name --hp, not both" in capsys.readouterr().err
    assert _parse("transient", "--highpass-hz", "1", "--highpass-hz", "2")["highpass_hz"] == 2.0  # repeating one spelling: the last wins


def test_old_cli_options_give_the_same_outputs(shock, tmp_path, capsys):  # noqa: F811
    common = ["transient", str(shock[0]), "--n-events", "3", "--max-points", "500"]
    main(common + ["--out", str(tmp_path / "new"), "--start-s", "0.05", "--end-s", "0.6", "--highpass-hz", "10"])
    main(common + ["--out", str(tmp_path / "old"), "--t0", "0.05", "--t1", "0.6", "--hp", "10"])
    capsys.readouterr()
    new, old = np.load(tmp_path / "new" / "transient_results.npz"), np.load(tmp_path / "old" / "transient_results.npz")
    assert new.files == old.files
    for key in new.files:
        np.testing.assert_array_equal(old[key], new[key])
    for name in ("transient_events.csv", "transient_time_histories.csv"):
        assert (tmp_path / "old" / name).read_bytes() == (tmp_path / "new" / name).read_bytes()


def test_old_npz_keys_hold_the_new_keys_values(spectral, transient, tmp_path):
    export_results(spectral, tmp_path)
    export_transient(transient, tmp_path)
    for file_name, keys in NPZ_KEYS.items():
        saved = np.load(tmp_path / file_name)
        for old, new in keys.items():
            np.testing.assert_array_equal(saved[old], saved[new], err_msg=f"{file_name}: {old} vs {new}")


def test_shock_truth_keeps_u_rel_and_a_truth_file_with_only_u_rel_still_compares(shock, tmp_path, capsys):  # noqa: F811
    truth = np.load(shock[0] / "truth.npz")
    np.testing.assert_array_equal(truth["u_rel"], truth["disp_rel_mm"])
    folder = tmp_path / "written-before-0.7"
    shutil.copytree(shock[0], folder)
    np.savez_compressed(folder / "truth.npz", **{key: truth[key] for key in truth.files if key != "disp_rel_mm"})
    main(["transient", str(folder), "--out", str(tmp_path / "o"), "--n-events", "2", "--max-points", "500"])
    assert "MAC el" in capsys.readouterr().out
