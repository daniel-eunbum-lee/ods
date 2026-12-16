"""Several control channels combined as a vibration controller does (average or max).

Uses the shared fixture testdata/data/parity-multi (see make_multicontrol_fixture.py): the
parity shaker data plus CTRL3 (-CTRL + noise, first column) and CTRL2 (CTRL behind a 180 Hz,
Q 8 fixture resonance), scheme max, CTRL named the phase reference.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import numpy as np
import pytest
import scipy.io

from ods.__main__ import main
from ods.io import load_test
from ods.pipeline import export_results, run
from ods.spectra import combine_controls
from ods.viewer import build_viewer

TESTDATA = Path(__file__).resolve().parents[2] / "testdata"
MULTI = TESTDATA / "data" / "parity-multi"
SINGLE = TESTDATA / "data" / "parity"
if not MULTI.is_dir():
    pytest.skip("testdata/ not present", allow_module_level=True)
OPTS = dict(df=4.0, band_hz=(20.0, 450.0))


def _copy(src: Path, dst: Path, meta: dict | None = None, roles: dict[str, str] | None = None) -> Path:
    """Copy a test folder, updating test.json keys (None deletes) and channels ("direction,role")."""
    shutil.copytree(src, dst)
    m = json.loads((dst / "test.json").read_text(encoding="utf-8"))
    for k, v in (meta or {}).items():
        if v is None:
            m.pop(k, None)
        else:
            m[k] = v
    (dst / "test.json").write_text(json.dumps(m), encoding="utf-8")
    if roles:
        rows = (dst / "channels.csv").read_text(encoding="utf-8").splitlines()
        out = [rows[0]]
        for r in rows[1:]:
            name = r.split(",")[0]
            out.append(f"{name},{r.split(',')[1]},{roles[name]}" if name in roles else r)
        (dst / "channels.csv").write_text("\n".join(out) + "\n", encoding="utf-8")
    return dst


def _with_copies_of_ctrl(dst: Path, sign3: float = -1.0) -> Path:
    """The parity test plus exact copies of CTRL: CTRL2 (+Z) and CTRL3 (sign3 x CTRL, -Z)."""
    shutil.copytree(SINGLE, dst)
    z = scipy.io.loadmat(dst / "time.mat")
    names = [str(np.squeeze(c)).strip() for c in z["channels"].ravel()]
    ctrl = z["data"][:, names.index("CTRL")]
    data = np.column_stack([z["data"], ctrl, sign3 * ctrl])
    chans = np.empty((len(names) + 2, 1), dtype=object)
    chans[:, 0] = [*names, "CTRL2", "CTRL3"]
    scipy.io.savemat(dst / "time.mat", {"data": data, "channels": chans, "fs": z["fs"]})
    with open(dst / "channels.csv", "a", encoding="utf-8") as fh:
        fh.write("CTRL2,101,+Z,control\nCTRL3,103,-Z,control\n")
    m = json.loads((dst / "test.json").read_text(encoding="utf-8"))
    m["control_scheme"] = "average"
    (dst / "test.json").write_text(json.dumps(m), encoding="utf-8")
    return dst


@pytest.fixture(scope="module")
def multi():
    return run(load_test(MULTI), **OPTS)


@pytest.fixture(scope="module")
def single():
    return run(load_test(SINGLE), **OPTS)


# ---------------------------------------------------------------- loading


def test_loads_every_control_and_the_named_phase_reference(multi):
    t = multi.test
    assert [t.channel_names[c] for c in t.controls] == ["CTRL3", "CTRL", "CTRL2"]
    assert t.channel_names[t.control] == "CTRL" == t.channel_names[t.reference]
    assert t.control_scheme == "max"
    assert not set(t.controls) & set(t.responses.tolist())  # no control is part of the shape
    assert len(t.responses) == len(t.channel_names) - 3


def test_phase_reference_defaults_to_the_first_control(tmp_path):
    t = load_test(_copy(MULTI, tmp_path / "t", meta={"control_reference": None}))
    assert t.channel_names[t.control] == "CTRL3"


@pytest.mark.parametrize(
    ("meta", "message"),
    [
        ({"control_scheme": None}, "3 channels have role=control: set control_scheme"),
        ({"control_scheme": "rms"}, "control_scheme must be 'average' or 'max'"),
        ({"control_scheme": 2}, "control_scheme must be 'average' or 'max'"),
        ({"control_reference": "N1Z"}, "control_reference must name a role=control channel"),
        ({"control_reference": "nope"}, "control_reference must name a role=control channel"),
    ],
)
def test_bad_control_settings_are_rejected(tmp_path, meta, message):
    with pytest.raises(ValueError, match=message):
        load_test(_copy(MULTI, tmp_path / "t", meta=meta))


@pytest.mark.parametrize(("key", "value"), [("control_scheme", "max"), ("control_reference", "CTRL")])
def test_control_settings_without_a_control_are_rejected(tmp_path, key, value):
    meta = {"excitation_axis": None, "control_scheme": None, "control_reference": None}
    roles = {"CTRL": "+Z,response", "CTRL2": "+Z,response", "CTRL3": "-Z,response", "N5Z": "+Z,reference"}
    d = _copy(MULTI, tmp_path / "t", meta={**meta, key: value}, roles=roles)
    with pytest.raises(ValueError, match=f"{key} applies only to a shaker test"):
        load_test(d)


def test_all_channels_controls_is_rejected(tmp_path):
    d = _copy(SINGLE, tmp_path / "t", meta={"control_scheme": "average"}, roles={f"N{i}{a}": "+Z,control" for i in range(1, 10) for a in "XYZ"})
    with pytest.raises(ValueError, match="Need at least one channel besides the control"):
        load_test(d)


def test_a_scheme_with_one_control_changes_nothing(tmp_path, single):
    res = run(load_test(_copy(SINGLE, tmp_path / "t", meta={"control_scheme": "max"})), **OPTS)
    np.testing.assert_array_equal(res.spectra.T, single.spectra.T)
    np.testing.assert_array_equal(res.T_rel, single.T_rel)
    np.testing.assert_array_equal(res.control_scale, np.ones_like(res.spectra.f))


def test_a_skewed_control_is_named(tmp_path):
    with pytest.raises(ValueError, match="Control 'CTRL2' direction is 90 deg"):
        run(load_test(_copy(MULTI, tmp_path / "t", roles={"CTRL2": "+X,control"})), **OPTS)


def test_a_constant_control_is_named(tmp_path):
    d = _copy(MULTI, tmp_path / "t")
    z = scipy.io.loadmat(d / "time.mat")
    z["data"][:, -1] = 0.0  # CTRL2
    scipy.io.savemat(d / "time.mat", {k: z[k] for k in ("data", "channels", "fs")})
    with pytest.raises(ValueError, match="Control channel 'CTRL2' is constant"):
        run(load_test(d), **OPTS)


# ---------------------------------------------------------------- method


def test_combine_controls_averages_or_maxes_gain_corrected_asds():
    G = np.array([[1.0, 4.0, 8.0], [2.0, 2.0, 0.5]])  # (nf=2, nch=3)
    gains = np.array([1.0, -2.0, 1.0])  # channel 1 reads 2x the table, inverted
    np.testing.assert_allclose(combine_controls(G, np.array([0, 1]), gains[:2], "average"), [1.0, 1.25])
    np.testing.assert_allclose(combine_controls(G, np.array([0, 1, 2]), gains, "max"), [8.0, 2.0])
    np.testing.assert_allclose(combine_controls(G, np.array([1]), gains[1:2], None), [1.0, 0.5])
    with pytest.raises(ValueError, match="Unknown control_scheme"):
        combine_controls(G, np.array([0, 1]), gains[:2], "min")


def test_identical_controls_reproduce_the_single_control_run(tmp_path, single):
    """Exact copies of CTRL (one inverted): s = 1 and every view equals the one-control result."""
    res = run(load_test(_with_copies_of_ctrl(tmp_path / "t")), **OPTS)
    np.testing.assert_allclose(res.control_scale[1:], 1.0, rtol=1e-12)
    resp = single.test.responses
    np.testing.assert_allclose(res.spectra.T[:, resp], single.spectra.T[:, resp], rtol=1e-10, atol=1e-14)
    np.testing.assert_allclose(res.T_elastic[:, resp], single.T_elastic[:, resp], rtol=1e-9, atol=1e-12)
    np.testing.assert_allclose(res.control_asd, single.control_asd, rtol=1e-12)
    assert [p.f for p in res.peaks] == [p.f for p in single.peaks]
    # The copies are the table too: no motion relative to it.
    np.testing.assert_allclose(res.T_rel[:, res.test.controls], 0.0, atol=1e-10)


def test_scale_is_the_controlled_level(multi):
    t, sp = multi.test, multi.spectra
    gains = t.channel_dirs[t.controls] @ t.excitation_axis
    G_tab = sp.Gxx[:, t.controls] / gains**2
    np.testing.assert_allclose(multi.control_asd, G_tab.max(axis=1), rtol=1e-12)
    s = multi.control_scale
    np.testing.assert_allclose(s[1:], np.sqrt(sp.Gbb[1:] / multi.control_asd[1:]), rtol=1e-12)
    assert np.all(s <= 1 + 1e-12)  # max: the phase reference is never above the max
    k = int(np.argmin(np.abs(sp.f - 180.0)))
    assert 0.08 < s[k] < 0.2  # the Q = 8 fixture mode under CTRL2: s ~ 1/Q
    assert np.all(np.abs(s[(sp.f > 300) & (sp.f < 450)] - 1) < 0.05)  # well above it CTRL dominates


def test_average_scheme(tmp_path):
    res = run(load_test(_copy(MULTI, tmp_path / "t", meta={"control_scheme": "average"})), **OPTS)
    t, sp = res.test, res.spectra
    gains = t.channel_dirs[t.controls] @ t.excitation_axis
    np.testing.assert_allclose(res.control_asd, (sp.Gxx[:, t.controls] / gains**2).mean(axis=1), rtol=1e-12)


def test_t_is_scaled_and_relative_view_subtracts_the_scaled_table(multi, single):
    t, s = multi.test, multi.control_scale
    resp = single.test.responses
    off = len([c for c in t.controls if c < t.control])  # CTRL3 inserted before every parity column
    np.testing.assert_allclose(multi.spectra.T[:, resp + off], s[:, None] * single.spectra.T[:, resp], rtol=1e-10, atol=1e-14)
    np.testing.assert_allclose(multi.T_rel[:, resp + off], s[:, None] * single.T_rel[:, resp], rtol=1e-10, atol=1e-14)
    assert np.all(multi.T_rel[:, t.control] == 0)
    i3 = t.channel_names.index("CTRL3")  # -CTRL + 1 % noise: about the table, inverted sensor
    band = (multi.spectra.f > 20) & (multi.spectra.f < 450)
    assert np.abs(multi.T_rel[band, i3]).max() < 0.02


def test_peaks_ignore_the_scaling(multi, single):
    assert [p.f for p in multi.peaks] == [p.f for p in single.peaks]
    np.testing.assert_allclose([p.mpc for p in multi.peaks], [p.mpc for p in single.peaks], rtol=1e-9)


def test_inverted_control_as_phase_reference_gives_the_same_shapes(tmp_path, multi):
    res = run(load_test(_copy(MULTI, tmp_path / "t", meta={"control_reference": "CTRL3"})), **OPTS)
    resp = multi.test.responses
    for p in multi.peaks:
        a, b = multi.spectra.T[p.bin_index, resp], res.spectra.T[p.bin_index, resp]
        assert np.abs(np.vdot(a, b)) ** 2 / (np.vdot(a, a).real * np.vdot(b, b).real) > 0.999
        assert np.linalg.norm(b) == pytest.approx(np.linalg.norm(a), rel=0.05)  # no sign or gain flip


# ---------------------------------------------------------------- outputs


def test_export_writes_the_control_spectrum(multi, tmp_path):
    export_results(multi, tmp_path)
    z = np.load(tmp_path / "ods_results.npz")
    assert str(z["control_scheme"]) == "max" and z["control_channels"].tolist() == multi.test.controls.tolist()
    assert int(z["reference_channel"]) == multi.test.control
    np.testing.assert_array_equal(z["control_asd"], multi.control_asd)
    np.testing.assert_array_equal(z["control_scale"], multi.control_scale)
    header = (tmp_path / "asd.csv").read_text(encoding="utf-8").splitlines()[0].split(",")
    assert header[-1] == "control_max_g^2/Hz" and len(header) == len(multi.test.channel_names) + 2


def test_single_control_export_has_no_combined_column(single, tmp_path):
    export_results(single, tmp_path)
    assert str(np.load(tmp_path / "ods_results.npz")["control_scheme"]) == "single"
    assert "control_" not in (tmp_path / "asd.csv").read_text(encoding="utf-8").splitlines()[0]


def _viewer_data(res, path: Path) -> dict:
    html = build_viewer(res, path).read_text(encoding="utf-8")
    m = re.search(r'<script id="ods-data" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


def test_viewer_gets_controls_scheme_and_scale(multi, tmp_path):
    d = _viewer_data(multi, tmp_path / "v.html")
    t, sp = multi.test, multi.spectra
    assert d["meta"]["controls"] == t.controls.tolist() and d["meta"]["controlScheme"] == "max"
    assert d["meta"]["control"] == t.control
    assert len(d["tableScale"]) == len(d["f"]) and max(d["tableScale"]) <= 1 + 1e-9
    df = sp.f[1] - sp.f[0]
    assert d["meta"]["inputRms"] == pytest.approx(np.sqrt(multi.control_asd[1:].sum() * df), rel=1e-9)


def test_single_control_viewer_has_no_scale(single, tmp_path):
    d = _viewer_data(single, tmp_path / "v.html")
    assert "tableScale" not in d and d["meta"]["controls"] == [single.test.control]


def test_cli_runs_a_multi_control_test(tmp_path, capsys):
    main(["run", str(MULTI), "--out", str(tmp_path / "o"), "--df", "4", "--fmax-hz", "450"])
    assert "3 controls (max)" in capsys.readouterr().out
    assert (tmp_path / "o" / "ods_viewer.html").is_file()


def test_peaks_come_from_the_unscaled_t_at_finer_resolution():
    """At df 2 Hz the max-scheme scale flattens the real 224 Hz mode on the fixture-resonance flank.

    Picking from the scaled T would lose it; the single-control run finds it too.
    """
    res = run(load_test(MULTI), df=2.0, band_hz=(20.0, 450.0))
    single = run(load_test(SINGLE), df=2.0, band_hz=(20.0, 450.0))
    assert 224.0 in [p.f for p in res.peaks]
    assert [p.f for p in res.peaks] == [p.f for p in single.peaks]


def test_a_control_missing_from_the_time_data_is_rejected(tmp_path):
    d = _copy(MULTI, tmp_path / "t")
    with open(d / "channels.csv", "a", encoding="utf-8") as fh:
        fh.write("CTRL4,102,+Z,control\n")
    with pytest.raises(ValueError, match=r"role=control channel\(s\) in channels.csv but not in the time data: \['CTRL4'\]"):
        load_test(d)


def test_field_viewer_scheme_is_none(tmp_path):
    res = run(load_test(TESTDATA / "data" / "parity-field"), **OPTS)
    d = _viewer_data(res, tmp_path / "v.html")
    assert d["meta"]["controlScheme"] == "none" and d["meta"]["controls"] == []
