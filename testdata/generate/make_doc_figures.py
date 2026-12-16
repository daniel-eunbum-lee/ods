"""Write the documentation figures that come from the tool itself (run from python/):

    uv run python ../testdata/generate/make_doc_figures.py

* docs/images/transient-svd.svg  the SVD noise removal of the time-domain ODS on the synthetic box
  (``ods synth --shock`` defaults: 11 ms, 20 g half-sine in Z, 0.005 g rms sensor noise) with a
  2 Hz high-pass: (a) the singular values of the elastic acceleration and the automatic threshold;
  (b) the elastic displacement of one channel, truth vs. without and with the SVD.

The SVG is written by hand (no plotting library) so the figure needs nothing beyond the package's
own dependencies, and its numbers are rounded so it is the same on every platform;
python/tests/test_doc_figures.py rebuilds it and compares. Regenerate it whenever the transient
processing changes. Colours: the dataviz reference palette (slot 1 blue, slot 2 orange), light
and dark steps, chosen by prefers-color-scheme.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np

from ods.io import load_test
from ods.shapes import mac
from ods.synth import build_box_model, simulate_shock, write_test
from ods.transient import gavish_donoho_omega, run_transient

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "images" / "transient-svd.svg"
HP = 2.0  # Hz: low enough that integrated sensor noise spoils the elastic shapes without the SVD
T_SPAN = (0.08, 0.30)  # s shown in panel (b): the pulse and the first part of the free decay

W, H = 960, 450
PANEL_A = (70, 60, 360, 300)  # x, y, width, height of the plot area
PANEL_B = (520, 60, 410, 300)

STYLE = """
  .viz { color-scheme: light; --surface: #ffffff; --text: #191919; --text2: #666666;
         --grid: #e7e7e7; --axis: #c2c2c2; --s1: #257de0; --s2: #f47230; --muted: #9c9c9c; }
  @media (prefers-color-scheme: dark) {
    .viz { color-scheme: dark; --surface: #191919; --text: #efefef; --text2: #9c9c9c;
           --grid: #303030; --axis: #474747; --s1: #338ced; --s2: #e76624; --muted: #666666; }
  }
  .bg { fill: var(--surface); }
  text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; fill: var(--text2); font-size: 12px; }
  .title { fill: var(--text); font-size: 14px; font-weight: 600; }
  .lab { fill: var(--text); }
  .grid { stroke: var(--grid); stroke-width: 1; }
  .axis { stroke: var(--axis); stroke-width: 1; }
  .kept { fill: var(--s1); stroke: var(--surface); stroke-width: 2; }
  .dropped { fill: var(--muted); stroke: var(--surface); stroke-width: 2; }
  .thr { stroke: var(--text2); stroke-width: 1.5; stroke-dasharray: 5 4; }
  .truth { fill: none; stroke: var(--text); stroke-width: 2; }
  .raw { fill: none; stroke: var(--s2); stroke-width: 1.5; }
  .svd { fill: none; stroke: var(--s1); stroke-width: 2; }
"""


def _f(v: float) -> str:
    """One decimal: enough for pixels, and coarse enough to be the same on every platform."""
    s = f"{v:.1f}"
    return "0.0" if s == "-0.0" else s


def _compute() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "box"
        model = build_box_model()
        sim = simulate_shock(model)
        write_test(d, model, sim)
        test = load_test(d)
        raw = run_transient(test, highpass_hz=HP, svd=False)
        res = run_transient(test, highpass_hz=HP)
    resp = test.responses
    truth = sim["shock"]["disp_rel_mm"] @ res.rigid_projector.T  # (N, nresp) elastic truth
    j = int(np.argmax(np.abs(truth).max(axis=0)))  # the channel with the largest elastic motion
    s = res.svd_singular_values[: res.svd_n_directions]
    tau = gavish_donoho_omega(res.svd_n_directions / res.t.size) * float(np.median(s))
    return {
        "s": s / s[0],
        "tau": tau / s[0],
        "rank": res.svd_rank,
        "dirs": res.svd_n_directions,
        "t": res.t,
        "truth": truth[:, j] * 1e3,  # um
        "raw": raw.disp_elastic_mm[:, resp[j]] * 1e3,
        "svd": res.disp_elastic_mm[:, resp[j]] * 1e3,
        "channel": test.channel_names[resp[j]],
        "mac_raw": min(mac(raw.disp_elastic_mm[e.sample_index, resp], truth[e.sample_index]) for e in raw.events[:3]),
        "mac_svd": min(mac(res.disp_elastic_mm[e.sample_index, resp], truth[e.sample_index]) for e in res.events[:3]),
    }


def _panel_a(c: dict) -> list[str]:
    x0, y0, w, h = PANEL_A
    lo, hi = -2.0, 0.0  # log10 of s / s_1
    n = c["s"].size

    def X(i: int) -> float:
        return x0 + (i + 0.5) / n * w

    def Y(v: float) -> float:
        return y0 + (hi - np.log10(max(v, 10**lo))) / (hi - lo) * h

    out = [f'<text class="title" x="{x0 - 50}" y="28">(a) Singular values of the elastic acceleration</text>']
    for e, lab in ((0.0, "1"), (-1.0, "0.1"), (-2.0, "0.01")):
        y = _f(Y(10**e))
        out.append(f'<line class="grid" x1="{x0}" x2="{x0 + w}" y1="{y}" y2="{y}"/>')
        out.append(f'<text x="{x0 - 8}" y="{y}" text-anchor="end" dominant-baseline="middle">{lab}</text>')
    out.append(f'<line class="axis" x1="{x0}" x2="{x0 + w}" y1="{y0 + h}" y2="{y0 + h}"/>')
    for i in range(n):
        if i == 0 or (i + 1) % 5 == 0:
            out.append(f'<text x="{_f(X(i))}" y="{y0 + h + 18}" text-anchor="middle">{i + 1}</text>')
    out.append(f'<text x="{x0 + w / 2}" y="{y0 + h + 38}" text-anchor="middle">direction (largest first)</text>')
    out.append(f'<text x="{x0 - 50}" y="{y0 - 12}">s / s₁ (log scale)</text>')
    ty = _f(Y(c["tau"]))
    out.append(f'<line class="thr" x1="{x0}" x2="{x0 + w}" y1="{ty}" y2="{ty}"/>')
    out.append(f'<text class="lab" x="{x0 + w}" y="{_f(Y(c["tau"]) - 8)}" text-anchor="end">automatic threshold ω(β)·median</text>')
    for i, v in enumerate(c["s"]):
        cls = "kept" if i < c["rank"] else "dropped"
        out.append(f'<circle class="{cls}" cx="{_f(X(i))}" cy="{_f(Y(v))}" r="5"/>')
    k = c["rank"] - 1
    out.append(f'<text class="lab" x="{_f(X(k) + 10)}" y="{_f(Y(c["s"][k]) + 4)}">kept: {c["rank"]} of {c["dirs"]}</text>')
    out.append(f'<text x="{_f(X(n - 1))}" y="{_f(Y(c["s"][-1]) + 22)}" text-anchor="end">removed as noise</text>')
    return out


def _panel_b(c: dict) -> list[str]:
    x0, y0, w, h = PANEL_B
    t = c["t"]
    keep = (t >= T_SPAN[0]) & (t <= T_SPAN[1])
    series = {k: c[k][keep] for k in ("truth", "raw", "svd")}
    tt = t[keep]
    top = float(np.ceil(max(np.abs(v).max() for v in series.values()) / 20.0) * 20.0)

    def X(v: float) -> float:
        return x0 + (v - T_SPAN[0]) / (T_SPAN[1] - T_SPAN[0]) * w

    def Y(v: float) -> float:
        return y0 + (top - v) / (2 * top) * h

    out = [f'<text class="title" x="{x0 - 50}" y="28">(b) Elastic displacement of {c["channel"]}, µm</text>']
    for v in np.linspace(-top, top, 5):
        y = _f(Y(v))
        out.append(f'<line class="{"axis" if v == 0 else "grid"}" x1="{x0}" x2="{x0 + w}" y1="{y}" y2="{y}"/>')
        out.append(f'<text x="{x0 - 8}" y="{y}" text-anchor="end" dominant-baseline="middle">{v:g}</text>')
    for v in np.arange(0.1, T_SPAN[1] + 1e-9, 0.05):
        out.append(f'<text x="{_f(X(v))}" y="{y0 + h + 18}" text-anchor="middle">{v:.2f}</text>')
    out.append(f'<text x="{x0 + w / 2}" y="{y0 + h + 38}" text-anchor="middle">time (s)</text>')
    for k in ("raw", "truth", "svd"):  # raw underneath, so the two that agree stay visible
        pts = " ".join(f"{_f(X(a))},{_f(Y(b))}" for a, b in zip(tt, series[k]))
        out.append(f'<polyline class="{k}" points="{pts}"/>')
    # Legend row with direct labels: identity never by colour alone (orange is < 3:1 on white).
    lx, ly = x0, y0 - 12
    for k, label in (("truth", "truth"), ("raw", "without SVD"), ("svd", f"with SVD (rank {c['rank']})")):
        out.append(f'<line class="{k}" x1="{lx}" x2="{lx + 22}" y1="{ly - 4}" y2="{ly - 4}"/>')
        out.append(f'<text class="lab" x="{lx + 28}" y="{ly}">{label}</text>')
        lx += 28 + 8 * len(label) + 20
    return out


def build_svg() -> str:
    c = _compute()
    caption = (
        f"Synthetic box, 11 ms 20 g half-sine, 0.005 g rms sensor noise, high-pass {HP:g} Hz.",
        f"Worst elastic MAC at the three largest events: {c['mac_raw']:.2f} without SVD, {c['mac_svd']:.3f} with it.",
    )
    body = [f'<rect class="bg" width="{W}" height="{H}"/>', *_panel_a(c), *_panel_b(c),
            f'<text x="20" y="{H - 30}">{caption[0]}</text>', f'<text x="20" y="{H - 12}">{caption[1]}</text>']
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" class="viz" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'role="img" aria-label="SVD noise removal on the synthetic box: singular values and one elastic displacement history">\n'
        f"<title>SVD noise removal of the time-domain ODS</title>\n<style>{STYLE}</style>\n" + "\n".join(body) + "\n</svg>\n"
    )


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(build_svg(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
