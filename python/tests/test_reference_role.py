"""Field data: a role=reference channel instead of a control, with the Absolute view only.

The field test is made from the synthetic shaker test by dropping the table accelerometer and
marking a sensor on the box as the reference, so the control-mode results are a known answer.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import numpy as np
import pytest

from ods.__main__ import main
from ods.io import load_test
from ods.pipeline import export_results, run
from ods.shapes import mac
from ods.synth import build_box_model, simulate, write_test
from ods.viewer import build_viewer

REF = "N5Z"  # top corner, vertical: moves in every Z-driven mode of interest


def _make_field(shaker: Path, out: Path, reference: str = REF) -> Path:
    """Copy of a synthetic shaker test without the table channel, ``reference`` marked as the reference."""
    shutil.copytree(shaker, out)
    z = dict(np.load(out / "time.npz"))
    names = [str(c) for c in z["channels"]]
    keep = [i for i, n in enumerate(names) if n != "CTRL"]
    z["data"], z["channels"] = z["data"][:, keep], np.array([names[i] for i in keep])
    np.savez(out / "time.npz", **z)
    rows = (out / "channels.csv").read_text(encoding="utf-8").splitlines()
    rows = [r for r in rows if not r.startswith("CTRL,")]
    rows = [re.sub(r",response$", ",reference", r) if r.startswith(reference + ",") else r for r in rows]
    (out / "channels.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    meta = json.loads((out / "test.json").read_text(encoding="utf-8"))
    del meta["excitation_axis"]
    (out / "test.json").write_text(json.dumps(meta), encoding="utf-8")
    return out


@pytest.fixture(scope="module")
def both(tmp_path_factory):
    """(shaker folder, field folder, shaker results, field results)."""
    root = tmp_path_factory.mktemp("refrole")
    shaker = root / "shaker"
    model = build_box_model()
    write_test(shaker, model, simulate(model, "Z", fs=5120.0, duration_s=20.0, seed=3))
    field = _make_field(shaker, root / "field")
    return shaker, field, run(load_test(shaker), df=1.25), run(load_test(field), df=1.25)


def _set_roles(d: Path, roles: dict[str, str]) -> None:
    rows = (d / "channels.csv").read_text(encoding="utf-8").splitlines()
    out = [rows[0]]
    for r in rows[1:]:
        name = r.split(",")[0]
        out.append(re.sub(r",[^,]*$", "," + roles[name], r) if name in roles else r)
    (d / "channels.csv").write_text("\n".join(out) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- loading


def test_reference_only_loads_without_control_or_excitation(both):
    _, field, _, res = both
    t = res.test
    assert t.control is None and not t.has_control
    assert t.channel_names[t.reference] == REF
    assert t.excitation_axis is None
    # The reference is a sensor on the structure, so it is part of the shape.
    assert t.reference in t.responses.tolist() and len(t.responses) == len(t.channel_names)
    assert t.reference not in t.others.tolist()


def test_control_mode_is_unchanged(both):
    _, _, res, _ = both
    t = res.test
    assert t.has_control and t.reference == t.control
    assert t.control not in t.responses.tolist()


@pytest.mark.parametrize(
    "roles, message",
    [
        ({REF: "response"}, "found 0 control and 0 reference"),
        ({"N1Z": "reference"}, "found 0 control and 2 reference"),
    ],
)
def test_reference_count_must_be_one(both, tmp_path, roles, message):
    d = shutil.copytree(both[1], tmp_path / "t")
    _set_roles(d, roles)
    with pytest.raises(ValueError, match=message):
        load_test(d)


def test_two_controls_need_a_control_scheme(both, tmp_path):
    d = shutil.copytree(both[0], tmp_path / "t")
    _set_roles(d, {"N1Z": "control"})
    with pytest.raises(ValueError, match="2 channels have role=control: set control_scheme"):
        load_test(d)


def test_control_and_reference_together_are_rejected(both, tmp_path):
    d = shutil.copytree(both[0], tmp_path / "t")
    _set_roles(d, {REF: "reference"})
    with pytest.raises(ValueError, match="both role=control and role=reference"):
        load_test(d)


def test_a_reference_with_no_other_channel_is_rejected(tmp_path):
    d = tmp_path / "t"
    d.mkdir()
    (d / "time.csv").write_text("A\n" + "\n".join(str(np.sin(i)) for i in range(64)) + "\n", encoding="utf-8")
    (d / "test.json").write_text(json.dumps({"fs": 100}), encoding="utf-8")
    (d / "geometry.csv").write_text("node,x,y,z\n1,0,0,0\n", encoding="utf-8")
    (d / "channels.csv").write_text("channel,node,direction,role\nA,1,+Z,reference\n", encoding="utf-8")
    with pytest.raises(ValueError, match="at least one channel besides"):
        load_test(d)


def test_excitation_axis_with_a_reference_is_rejected(both, tmp_path):
    d = shutil.copytree(both[1], tmp_path / "t")
    meta = json.loads((d / "test.json").read_text(encoding="utf-8"))
    (d / "test.json").write_text(json.dumps({**meta, "excitation_axis": "Z"}), encoding="utf-8")
    with pytest.raises(ValueError, match="excitation_axis applies only to a shaker test"):
        load_test(d)
    (d / "test.json").write_text(json.dumps({**meta, "excitation_axis": None}), encoding="utf-8")
    assert load_test(d).excitation_axis is None  # null means "not set" and is fine


def test_constant_reference_channel_is_rejected(both):
    import dataclasses

    t = both[3].test
    data = t.data.copy()
    data[:, t.reference] = 1.0
    with pytest.raises(ValueError, match=f"Reference channel '{REF}' is constant"):
        run(dataclasses.replace(t, data=data), df=4.0)


# ---------------------------------------------------------------- processing


def test_reference_mode_has_no_relative_or_elastic_view(both):
    res = both[3]
    assert res.T_rel is None and res.T_elastic is None and res.disp_elastic_mm_per_unit is None and res.rigid_projector is None
    r = res.test.reference
    np.testing.assert_allclose(res.spectra.T[1:, r], 1.0, rtol=0, atol=1e-12)  # H1 of a channel with itself
    np.testing.assert_allclose(res.spectra.coh[1:, r], 1.0, rtol=0, atol=1e-12)


def test_reference_mode_displacement_is_absolute_per_unit_reference(both):
    res = both[3]
    f, T = res.spectra.f, res.spectra.T
    k = int(np.argmin(np.abs(f - 100.0)))
    w2 = (2 * np.pi * f[k]) ** 2
    np.testing.assert_allclose(res.disp_mm_per_unit[k], T[k] * -9.80665e3 / w2, rtol=1e-12)  # mm per g at the reference


@pytest.mark.parametrize("fn", [54.6, 283.3, 348.7])  # as test_ods_matches_true_modes
def test_field_shape_equals_the_shaker_shape_up_to_scale(both, fn):
    """Same motion, other reference: T_field[:, c] = T_ctrl[:, c] / T_ctrl[:, ref], so MAC ~ 1."""
    _, _, ctrl, field = both
    pk = min(field.peaks, key=lambda p: abs(p.f - fn))
    assert abs(pk.f - fn) <= 4 * field.spectra.f[1]  # ASD peaks include the shaped input profile
    names_c, names_f = ctrl.test.channel_names, field.test.channel_names
    cols_c = [names_c.index(n) for n in names_f]
    assert mac(field.spectra.T[pk.bin_index], ctrl.spectra.T[pk.bin_index, cols_c]) > 0.995


def test_field_peaks_are_picked_from_the_response_asd(both):
    """Every peak is a local maximum of the summed non-reference ASD, not of the T-norm."""
    res = both[3]
    s = res.spectra.Gxx[:, res.test.others].sum(axis=1)
    for p in res.peaks:
        assert s[p.bin_index] >= s[p.bin_index - 1] and s[p.bin_index] >= s[p.bin_index + 1]
        assert p.indicator_db == pytest.approx(10 * np.log10(s[p.bin_index]), rel=1e-9)


# ---------------------------------------------------------------- outputs


def test_field_export_leaves_out_relative_and_elastic(both, tmp_path):
    res = both[3]
    export_results(res, tmp_path)
    z = np.load(tmp_path / "ods_results.npz")
    assert not {"T_rel", "T_elastic", "disp_elastic_mm_per_unit", "rigid_R", "peak_shapes_elastic_mm_per_unit"} & set(z.files)
    assert str(z["reference_role"]) == "reference" and int(z["reference_channel"]) == res.test.reference
    header = (tmp_path / "ods_peaks.csv").read_text(encoding="utf-8").splitlines()[0].split(",")
    assert header[-3:] == ["disp_mm_per_g_ref", "disp_phase_deg", "coherence"]
    assert not any("rel" in h or "elastic" in h for h in header)
    rows = (tmp_path / "ods_peaks.csv").read_text(encoding="utf-8").splitlines()[1:]
    assert len(rows) == len(res.peaks) * len(res.test.channel_names)  # the reference is a row too
    assert all(len(r.split(",")) == len(header) for r in rows)


def test_shaker_export_keeps_every_view(both, tmp_path):
    export_results(both[2], tmp_path)
    z = np.load(tmp_path / "ods_results.npz")
    assert {"T_rel", "T_elastic", "rigid_R", "peak_shapes_elastic_mm_per_unit"} <= set(z.files)
    assert str(z["reference_role"]) == "control"


def _viewer_data(res, path: Path) -> dict:
    html = build_viewer(res, path).read_text(encoding="utf-8")
    m = re.search(r'<script id="ods-data" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


def test_field_viewer_offers_the_absolute_view_only(both, tmp_path):
    res = both[3]
    d = _viewer_data(res, tmp_path / "v.html")
    assert d["meta"]["control"] == -1 and d["meta"]["reference"] == res.test.reference
    assert d["meta"]["excitation"] == [] and d["rigidProjector"] == []
    assert len(d["asd"]) == len(res.test.channel_names)  # the spectrum shows ASDs
    assert d["responses"] == list(range(len(res.test.channel_names)))
    assert d["meta"]["inputRms"] == pytest.approx(np.std(res.test.data[:, res.test.reference]), rel=1e-9)


def test_shaker_viewer_data_has_every_view(both, tmp_path):
    res = both[2]
    d = _viewer_data(res, tmp_path / "v.html")
    assert d["meta"]["control"] == res.test.control == d["meta"]["reference"]
    assert d["rigidProjector"] and "asd" not in d


def test_cli_runs_field_data_and_compares_with_the_truth(both, tmp_path, capsys):
    main(["run", str(both[1]), "--out", str(tmp_path / "o"), "--df", "2", "--fmax-hz", "400"])
    text = capsys.readouterr().out
    assert "absolute view only" in text and "MAC abs" in text and "MAC rel" not in text


def test_field_reference_on_a_base_node_is_used(both, tmp_path):
    """A reference on a base node is accepted and projected (node 100 gets a projector).

    The drawing rule (base nodes use their own sensors without a control) is checked in MATLAB
    (testReferenceRole, ods.nodeShapes); the viewer JS mirrors it.
    """
    shaker = both[0]
    d = tmp_path / "f"
    shutil.copytree(shaker, d)
    _set_roles(d, {"CTRL": "reference"})  # the table accelerometer, node 100 (base=1), as reference
    meta = json.loads((d / "test.json").read_text(encoding="utf-8"))
    del meta["excitation_axis"]
    (d / "test.json").write_text(json.dumps(meta), encoding="utf-8")
    res = run(load_test(d), df=4.0)
    data = _viewer_data(res, tmp_path / "v.html")
    ref = res.test.reference
    assert str(res.test.channel_nodes[ref]) in data["projectors"]  # the viewer draws node 100 from its sensor
