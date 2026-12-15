"""Write the time-domain (transient) parity fixture: a short synthetic shock + Python's results.

    cd python && uv run python ../testdata/generate/make_shock_fixture.py

Creates testdata/data/parity-shock/ with the test folder (time.mat etc.) and expected.mat holding
the Python transient pipeline's views and events. Both suites process the same folder with the
options in testdata/cases/parity-shock.json and assert the results agree. Like the spectral parity
fixture, this detects drift between the implementations; accuracy against exact solutions is
checked by the SDOF and box-model tests in python/tests/test_transient.py.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import scipy.io

from ods.io import load_test
from ods.synth import build_box_model, simulate_shock, write_test
from ods.transient import run_transient

OUT = Path(__file__).resolve().parents[1] / "data" / "parity-shock"
SPEC = json.loads((OUT.parents[1] / "cases" / "parity-shock.json").read_text())
O = SPEC["options"]


def main() -> None:
    model = build_box_model()
    # fs 1024, 0.5 s: 512 samples x 28 channels keeps the golden file small.
    sim = simulate_shock(model, "Z", fs=1024.0, duration_s=0.5, seed=5)
    write_test(OUT, model, sim, fmt="mat")
    (OUT / "truth.npz").unlink()  # parity only needs the data

    res = run_transient(load_test(OUT), start_s=O["t0"], end_s=O["t1"], highpass_hz=O["hp"], n_events=O["n_events"], min_spacing_s=O["min_spacing"],
                        svd=O["svd"], svd_rank=O["svd_rank"])
    expected = {
        "tr_t": res.t,
        "tr_disp": res.disp_mm,
        "tr_acc_el": res.acc_elastic,
        "tr_disp_el": res.disp_elastic_mm,
        "tr_table_disp": res.table_disp_mm,
        "tr_event_index": np.array([e.sample_index + 1 for e in res.events], dtype=float),  # 1-based
        "tr_event_t": np.array([e.t for e in res.events]),
        "tr_disp_raw": res.disp_raw_mm if res.svd_applied else res.disp_mm,
        "tr_event_index_raw": np.array([e.sample_index + 1 for e in res.events_raw], dtype=float),
        "tr_svd_rank": float(res.svd_rank),
        "tr_svd_dirs": float(res.svd_n_directions),
        "tr_svd_s": res.svd_singular_values,
        "tr_svd_noise": res.svd_noise,
    }
    scipy.io.savemat(OUT / "expected.mat", expected, do_compression=True)
    print(f"wrote {OUT} ({len(res.events)} events: {', '.join(f'{e.t:.4f}' for e in res.events)} s)")


if __name__ == "__main__":
    main()
