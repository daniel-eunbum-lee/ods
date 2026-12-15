"""Runner for the language-neutral cases in testdata/ (the MATLAB runner reads the same files).

Each case names an input folder, pipeline options, a golden output file and a list of checks with
tolerances; see testdata/README.md for the format and the comparison rule.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import scipy.io

from ods.io import load_test
from ods.pipeline import run
from ods.transient import run_transient

TESTDATA = Path(__file__).resolve().parents[2] / "testdata"
if not TESTDATA.is_dir():  # e.g. tests run from an sdist, which does not ship the shared data
    pytest.skip("testdata/ not present", allow_module_level=True)
CASES = sorted((TESTDATA / "cases").glob("*.json"))


def _actuals(res) -> dict[str, np.ndarray]:
    """The quantities a case may check, under the names used in the golden files.

    Peak bins are 1-based in the golden files (MATLAB indexing). Field data (role=reference)
    has no T_rel, T_el, disp_el, rigid_R, Gctrl or ctrl_scale (None here), so its cases do not check them.
    """
    sp = res.spectra
    return {
        "f": sp.f,
        "T": sp.T,
        "coh": sp.coh,
        "Gbb": sp.Gbb,
        "Gxx": sp.Gxx,
        "T_rel": res.T_rel,
        "T_el": res.T_elastic,
        "disp": res.disp_mm_per_unit,
        "disp_el": res.disp_elastic_mm_per_unit,
        "rigid_R": res.rigid_projector,
        "Gctrl": res.control_asd,
        "ctrl_scale": res.control_scale,
        "nfft": sp.nfft,
        "n_avg": sp.n_avg,
        "peak_index": np.array([p.bin_index + 1 for p in res.peaks], dtype=float),
        "peak_f": np.array([p.f for p in res.peaks]),
        "peak_mpc": np.array([p.mpc for p in res.peaks]),
        "peak_coh": np.array([p.coh_weighted for p in res.peaks]),
    }


def _transient_actuals(res) -> dict[str, np.ndarray]:
    """The quantities a "pipeline": "transient" case may check. Event indices are 1-based."""
    return {
        "tr_t": res.t,
        "tr_disp": res.disp_mm,
        "tr_acc_el": res.acc_elastic,
        "tr_disp_el": res.disp_elastic_mm,
        "tr_table_disp": res.table_disp_mm,
        "tr_event_index": np.array([e.sample_index + 1 for e in res.events], dtype=float),
        "tr_event_t": np.array([e.t for e in res.events]),
        "tr_disp_raw": res.disp_raw_mm if res.svd_applied else res.disp_mm,
        "tr_event_index_raw": np.array([e.sample_index + 1 for e in res.events_raw], dtype=float),
        "tr_svd_rank": float(res.svd_rank),
        "tr_svd_dirs": float(res.svd_n_directions),
        "tr_svd_s": res.svd_singular_values,
        "tr_svd_noise": res.svd_noise,
    }


def _run_case(spec: dict) -> dict[str, np.ndarray]:
    """Run the case's pipeline: spectral (the default) or transient (``"pipeline": "transient"``)."""
    opts = spec["options"]
    test = load_test(TESTDATA / spec["input"])
    if spec.get("pipeline", "spectral") == "transient":
        res = run_transient(test, start_s=opts["t0"], end_s=opts["t1"], highpass_hz=opts["hp"], n_events=opts["n_events"],
                            min_spacing_s=opts["min_spacing"], svd=opts.get("svd", True), svd_rank=opts.get("svd_rank"))
        return _transient_actuals(res)
    return _actuals(run(test, df=float(opts["df"]), band_hz=tuple(opts["band"])))


def assert_close(actual, expected, check: dict) -> None:
    """|actual - expected| <= atol + atol_fullscale * max|expected| + rtol * |expected|, element-wise."""
    a = np.asarray(actual).ravel()
    e = np.asarray(expected).ravel()
    assert a.size == e.size, f"{a.size} elements, expected {e.size}"
    assert np.array_equal(np.isnan(a), np.isnan(e)), "NaN in different places"
    keep = ~np.isnan(e)
    a, e = a[keep], e[keep]
    if e.size == 0:
        return
    tol = check["atol"] + check["atol_fullscale"] * np.abs(e).max() + check["rtol"] * np.abs(e)
    err = np.abs(a - e)
    worst = int(np.argmax(err - tol))
    assert np.all(err <= tol), f"element {worst}: differs by {err[worst]:.3g}, tolerance {tol[worst]:.3g}"


@pytest.fixture(scope="module")
def evaluated():
    """Run each case's pipeline once and share it between that case's checks."""
    cache: dict[str, tuple[dict, dict, dict]] = {}

    def get(path: Path):
        if path.name not in cache:
            spec = json.loads(path.read_text())
            golden = scipy.io.loadmat(TESTDATA / spec["expected"])
            cache[path.name] = (spec, _run_case(spec), golden)
        return cache[path.name]

    return get


def _params():
    for path in CASES:
        spec = json.loads(path.read_text())
        for check in spec["checks"]:
            yield pytest.param(path, check, id=f"{spec['id']}-{check['quantity']}")


def test_cases_are_present():
    assert CASES, f"no shared cases found in {TESTDATA / 'cases'}"


def test_case_specs_are_well_formed():
    # Same keys in the same order in every check: MATLAB's jsondecode returns a struct array only then.
    required = ["quantity", "rtol", "atol", "atol_fullscale"]
    for path in CASES:
        spec = json.loads(path.read_text())
        assert {"id", "description", "input", "options", "expected", "checks"} <= spec.keys(), path.name
        assert spec["id"] == path.stem, f"{path.name}: id must equal the file name"
        assert (TESTDATA / spec["input"]).is_dir() and (TESTDATA / spec["expected"]).is_file(), path.name
        assert spec["checks"], f"{path.name}: a case with no checks would pass vacuously"
        assert spec.get("pipeline", "spectral") in ("spectral", "transient"), f"{path.name}: unknown pipeline"
        for check in spec["checks"]:
            assert list(check) == required, f"{path.name}: {check}"


@pytest.mark.parametrize(("path", "check"), list(_params()))
def test_shared_case(evaluated, path, check):
    _, actual, golden = evaluated(path)
    name = check["quantity"]
    assert name in actual, f"runner does not expose quantity {name!r}"
    assert_close(actual[name], golden[name], check)
