"""Write the multi-control parity fixture from the shaker parity fixture.

    cd python && uv run python ../testdata/generate/make_multicontrol_fixture.py

Creates testdata/data/parity-multi/: the data in testdata/data/parity plus two more control
channels, as a test controlled from several accelerometers would record them.
- CTRL3 (first column, base node 103, -Z): -CTRL plus a little noise. It exercises the gain sign,
  and as the first control it would be the default phase reference.
- CTRL (base node 100, +Z), named the phase reference by control_reference.
- CTRL2 (base node 101, +Z): CTRL through a base-excited SDOF filter, a fixture resonance at
  180 Hz with Q = 8, plus noise. Under max control it dominates near 180 Hz, so the
  scale s = sqrt(G_CTRL / G_max) dips to about 1/8 there.
control_scheme is "max". expected.mat holds the Python pipeline's results; both suites check
theirs against it, so this detects drift between the two implementations, not that either is
right. Run make_parity_fixture.py first if the parity data itself changes.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import scipy.io
import scipy.signal

from ods.io import load_test
from ods.pipeline import run

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "parity"
OUT = ROOT / "data" / "parity-multi"
SPEC = json.loads((ROOT / "cases" / "parity-box-multi.json").read_text())
OPTS = dict(df=SPEC["options"]["df"], band_hz=tuple(SPEC["options"]["band"]))
F_FIXTURE, Q_FIXTURE = 180.0, 8.0


def fixture_filter(x: np.ndarray, fs: float) -> np.ndarray:
    """Base-excited SDOF transmissibility (2 zeta wn s + wn^2) / (s^2 + 2 zeta wn s + wn^2), bilinear.

    wn is prewarped so the digital resonance lands at F_FIXTURE (the bilinear map pulls it down).
    """
    wn, zeta = 2 * fs * np.tan(np.pi * F_FIXTURE / fs), 1 / (2 * Q_FIXTURE)
    b, a = scipy.signal.bilinear([2 * zeta * wn, wn**2], [1, 2 * zeta * wn, wn**2], fs=fs)
    return scipy.signal.lfilter(b, a, x)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name in ("geometry.csv", "lines.csv"):
        shutil.copy(SRC / name, OUT / name)

    z = scipy.io.loadmat(SRC / "time.mat")
    fs = float(np.squeeze(z["fs"]))
    names = [str(np.squeeze(c)).strip() for c in z["channels"].ravel()]
    data = z["data"]
    ctrl = data[:, names.index("CTRL")]
    rng = np.random.default_rng(5)
    noise = 0.01 * np.std(ctrl)
    ctrl2 = fixture_filter(ctrl, fs) + noise * rng.standard_normal(ctrl.size)
    ctrl3 = -ctrl + noise * rng.standard_normal(ctrl.size)
    data = np.column_stack([ctrl3, data, ctrl2])
    names = ["CTRL3", *names, "CTRL2"]
    chans = np.empty((len(names), 1), dtype=object)  # a MATLAB cell array, as ods.synth writes it
    chans[:, 0] = names
    scipy.io.savemat(OUT / "time.mat", {"data": data, "channels": chans, "fs": z["fs"]}, do_compression=True)

    rows = (SRC / "channels.csv").read_text(encoding="utf-8").splitlines()
    rows = [rows[0], "CTRL3,103,-Z,control", *rows[1:], "CTRL2,101,+Z,control"]
    (OUT / "channels.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    meta = json.loads((SRC / "test.json").read_text(encoding="utf-8"))
    meta.update(control_scheme="max", control_reference="CTRL")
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
        "Gctrl": res.control_asd,
        "ctrl_scale": res.control_scale,
        "T_rel": res.T_rel,
        "T_el": res.T_elastic,
        "disp": res.disp_mm_per_unit,
        "disp_el": res.disp_elastic_mm_per_unit,
        "rigid_R": res.rigid_projector,
        "nfft": sp.nfft,
        "n_avg": sp.n_avg,
        "peak_index": np.array([p.bin_index + 1 for p in res.peaks], dtype=float),  # 1-based
        "peak_f": np.array([p.f for p in res.peaks]),
        "peak_mpc": np.array([p.mpc for p in res.peaks]),
        "peak_coh": np.array([p.coh_weighted for p in res.peaks]),
    }
    scipy.io.savemat(OUT / "expected.mat", expected, do_compression=True)
    k = int(np.argmin(np.abs(sp.f - F_FIXTURE)))
    print(
        f"wrote {OUT} ({len(res.peaks)} peaks: {', '.join(f'{p.f:.1f}' for p in res.peaks)} Hz; "
        f"scale at {sp.f[k]:.0f} Hz = {res.control_scale[k]:.3f}, min {res.control_scale[1:].min():.3f})"
    )


if __name__ == "__main__":
    main()
