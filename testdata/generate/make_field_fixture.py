"""Write the field-data (role=reference) parity fixture from the shaker parity fixture.

    cd python && uv run python ../testdata/generate/make_field_fixture.py

Creates testdata/data/parity-field/: the data in testdata/data/parity without the table channel
(CTRL), with N5Z marked role=reference and no excitation_axis, as a field test would be set up.
expected.mat holds the Python pipeline's results; both suites check theirs against it, so this
detects drift between the two implementations of the reference mode, not that either is right.
Run make_parity_fixture.py first if the parity data itself changes.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import scipy.io

from ods.io import load_test
from ods.pipeline import run

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "parity"
OUT = ROOT / "data" / "parity-field"
REFERENCE = "N5Z"
SPEC = json.loads((ROOT / "cases" / "parity-box-field.json").read_text())
OPTS = dict(df=SPEC["options"]["df"], band_hz=tuple(SPEC["options"]["band"]))


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name in ("geometry.csv", "lines.csv"):
        shutil.copy(SRC / name, OUT / name)

    z = scipy.io.loadmat(SRC / "time.mat")
    names = [str(np.squeeze(c)).strip() for c in z["channels"].ravel()]
    keep = [i for i, n in enumerate(names) if n != "CTRL"]
    chans = np.empty((len(keep), 1), dtype=object)  # a MATLAB cell array, as ods.synth writes it
    chans[:, 0] = [names[i] for i in keep]
    scipy.io.savemat(OUT / "time.mat", {"data": z["data"][:, keep], "channels": chans, "fs": z["fs"]}, do_compression=True)

    rows = (SRC / "channels.csv").read_text(encoding="utf-8").splitlines()
    rows = [r for r in rows if not r.startswith("CTRL,")]
    rows = [r.rsplit(",", 1)[0] + ",reference" if r.startswith(REFERENCE + ",") else r for r in rows]
    (OUT / "channels.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    meta = json.loads((SRC / "test.json").read_text(encoding="utf-8"))
    del meta["excitation_axis"]
    (OUT / "test.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    res = run(load_test(OUT), **OPTS)
    sp = res.spectra
    expected = {
        "df": OPTS["df"],
        "band": np.array(OPTS["band"]),
        "f": sp.f,
        "T": sp.T,
        "coh": sp.coh,
        "Gbb": sp.Gbb,
        "Gxx": sp.Gxx,
        "disp": res.disp_mm_per_unit,
        "nfft": sp.nfft,
        "n_avg": sp.n_avg,
        "peak_index": np.array([p.bin_index + 1 for p in res.peaks], dtype=float),  # 1-based
        "peak_f": np.array([p.f for p in res.peaks]),
        "peak_mpc": np.array([p.mpc for p in res.peaks]),
        "peak_coh": np.array([p.coh_weighted for p in res.peaks]),
    }
    scipy.io.savemat(OUT / "expected.mat", expected, do_compression=True)
    print(f"wrote {OUT} ({len(res.peaks)} peaks: {', '.join(f'{p.f:.1f}' for p in res.peaks)} Hz)")


if __name__ == "__main__":
    main()
