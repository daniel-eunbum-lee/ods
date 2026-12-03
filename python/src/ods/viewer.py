"""Build the standalone HTML ODS viewer (no external scripts; data embedded as JSON)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import G0
from .pipeline import Results
from .shapes import node_projectors

_TEMPLATE = Path(__file__).with_name("viewer_template.html")
_TRANSIENT_TEMPLATE = Path(__file__).with_name("transient_viewer_template.html")
# Above this the embedded data makes the page slow to open; the CLI says so (lower --max-points).
VIEWER_WARN_BYTES = 20 * 2**20


def _rounded(a: np.ndarray, sig: int = 5) -> list[float]:
    """Round to ``sig`` significant figures to keep the embedded JSON small."""
    return [float(f"{v:.{sig}g}") for v in np.asarray(a, dtype=float)]


def _finite(obj):
    """Replace NaN/inf with 0 throughout: JSON has no NaN, and one would blank the whole viewer.

    The MATLAB builder writes 0 for non-finite numbers too.
    """
    if isinstance(obj, float):
        return obj if np.isfinite(obj) else 0.0
    if isinstance(obj, dict):
        return {k: _finite(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_finite(v) for v in obj]
    return obj


def embed_json(data: dict) -> str:
    """JSON that is safe inside <script type="application/json">.

    Escaping every < (not only </) also stops "<!--<script" in a channel name from switching the
    HTML parser into a state where the page's own </script> no longer ends the data block.
    \\u003c etc. are ordinary JSON escapes, so JSON.parse returns the original text.
    """
    text = json.dumps(_finite(data), separators=(",", ":"), allow_nan=False)
    return text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def build_viewer(res: Results, out_path: Path, title: str = "Shaker test") -> Path:
    """Write the viewer page. Without a control (field data) only the Absolute view is offered."""
    t, sp = res.test, res.spectra
    keep = (sp.f >= res.band[0] * 0.8) & (sp.f <= res.band[1])
    idx_map = -np.ones(sp.f.size, dtype=int)
    idx_map[keep] = np.arange(int(keep.sum()))

    proj = node_projectors(t.node_ids, t.channel_nodes, t.channel_dirs, t.responses)
    multi = t.has_control and t.controls.size > 1
    if multi:  # rms of the combined control spectrum the controller held to the profile
        grms = float(np.sqrt(np.sum(res.G_ctrl[1:]) * (sp.f[1] - sp.f[0])))
    elif t.has_control:
        # The control reads g = d_ctrl . e of the table, so its rms is |g| x the table rms. run()
        # rejects |g| < 0.5; the guard only protects hand-built results from dividing by ~0.
        grms = float(np.std(t.data[:, t.control]) / max(abs(t.channel_dirs[t.control] @ t.excitation_axis), 0.5))
    else:
        grms = float(np.std(t.data[:, t.reference]))  # field data: rms at the reference sensor
    data = {
        "meta": {
            "title": title,
            "fs": t.fs,
            "df": float(sp.f[1] - sp.f[0]),
            "n_avg": sp.n_avg,
            "units": t.units,
            "to_si": G0 if t.units.lower() == "g" else 1.0,
            "excitation": t.excitation_axis.tolist() if t.has_control else [],
            "band": list(res.band),
            "control": int(t.control) if t.has_control else -1,  # -1: field data, Absolute view only
            "reference": int(t.reference),
            "controls": t.controls.tolist(),
            "scheme": (t.control_scheme or "single") if t.has_control else "none",
            "grms": grms,
        },
        "f": _rounded(sp.f[keep], 7),
        "ch": [
            {"name": n, "node": int(nd), "dir": [round(float(v), 6) for v in d]}
            for n, nd, d in zip(t.channel_names, t.channel_nodes, t.channel_dirs)
        ],
        "Tre": [_rounded(sp.T[keep, c].real) for c in range(sp.T.shape[1])],
        "Tim": [_rounded(sp.T[keep, c].imag) for c in range(sp.T.shape[1])],
        "coh": [_rounded(sp.coh[keep, c], 4) for c in range(sp.T.shape[1])],
        "nodes": [
            {"id": int(i), "x": float(x), "y": float(y), "z": float(z), "base": bool(b)}
            for i, (x, y, z), b in zip(t.node_ids, t.node_xyz, t.node_is_base)
        ],
        "lines": [[int(a), int(b)] for a, b in t.lines],
        "resp": t.responses.tolist(),
        "rigidR": np.round(res.rigid_R, 8).tolist() if res.rigid_R is not None else [],
        "proj": {str(nid): {"idx": idx.tolist(), "P": np.round(P, 8).tolist()} for nid, (idx, P) in proj.items()},
        "peaks": [
            {"i": int(idx_map[p.index]), "f": p.f, "db": p.indicator_db, "coh": p.coh}
            for p in res.peaks
            if idx_map[p.index] >= 0
        ],
    }
    if multi:  # table motion per unit of controlled level, for the relative view and base nodes
        data["scale"] = _rounded(res.ctrl_scale[keep], 6)
    if not t.has_control:  # field data: peaks come from the response ASDs, so plot those
        data["asd"] = [_rounded(sp.Gxx[keep, c]) for c in range(sp.Gxx.shape[1])]
    # read_text turns any CRLF into LF and newline="\n" keeps it that way on Windows: the page's
    # Content-Security-Policy allows its script by a hash of the exact (LF) script text.
    html = _TEMPLATE.read_text(encoding="utf-8").replace("/*__ODS_DATA__*/", embed_json(data))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8", newline="\n")
    return out_path


def _geometry(t) -> dict:
    """Nodes, wireframe lines, channels and the per-node projectors, as the transient viewer embeds them
    (the spectral viewer builds the same keys inline in ``build_viewer``)."""
    proj = node_projectors(t.node_ids, t.channel_nodes, t.channel_dirs, t.responses)
    return {
        "ch": [
            {"name": n, "node": int(nd), "dir": [round(float(v), 6) for v in d]}
            for n, nd, d in zip(t.channel_names, t.channel_nodes, t.channel_dirs)
        ],
        "nodes": [
            {"id": int(i), "x": float(x), "y": float(y), "z": float(z), "base": bool(b)}
            for i, (x, y, z), b in zip(t.node_ids, t.node_xyz, t.node_is_base)
        ],
        "lines": [[int(a), int(b)] for a, b in t.lines],
        "resp": t.responses.tolist(),
        "proj": {str(nid): {"idx": idx.tolist(), "P": np.round(P, 8).tolist()} for nid, (idx, P) in proj.items()},
    }


def build_transient_viewer(res, out_path: Path, title: str = "Shock test", max_points: int = 4000) -> Path:
    """Write the time-domain viewer page for a ``transient.TransientResults``.

    Only the absolute acceleration and displacement (and the table motion) are embedded; the page
    derives the relative and elastic views from them, as the spectral viewer does. They keep 7
    significant figures: the elastic part can be ~1e-3 of the absolute motion it is the
    difference of, and 5 figures left 0.2 % error in it. Every k-th
    sample is kept (plus the event samples) so the page stays small; that is stated on the page.

    The arrays are embedded **without** the SVD cleaning, with its noise matrix N (nresp x nresp)
    and both event lists, so the page can switch the cleaning on and off; it opens in the state
    ``res.svd`` names.
    """
    from .transient import all_events, display_indices

    t = res.test
    idx = display_indices(res.t.size, all_events(res), max_points)
    pos = {int(i): j for j, i in enumerate(idx)}
    step = max(1, int(np.ceil(res.t.size / max_points)))
    # The cleaning is a projection (N is idempotent), so the raw arrays cannot be rebuilt from the
    # cleaned ones: run_transient keeps them.
    acc = res.acc if res.acc_raw is None else res.acc_raw
    disp = res.disp if res.disp_raw is None else res.disp_raw

    def ev(events):
        return [{"i": pos[e.index], "t": e.t, "norm": e.norm_mm, "ch": e.channel} for e in (res.events if events is None else events)]

    data = {
        "meta": {
            "title": title,
            "fs": t.fs,
            "units": t.units,
            "excitation": t.excitation_axis.tolist() if t.has_control else [],
            "control": int(t.control) if t.has_control else -1,
            "controls": t.controls.tolist(),
            "hp": res.hp,
            "lp": res.lp,
            "baseline": round(res.baseline, 6),
            "window": [round(res.window[0], 6), round(res.window[1], 6)],
            "min_spacing": res.min_spacing,
            "event_view": res.event_view,
            "n_samples": int(res.t.size),
            "step": step,
            "svd": bool(res.svd),
            "svd_rank": int(res.svd_rank),
            "svd_dirs": int(res.svd_dirs),
        },
        "t": _rounded(res.t[idx], 9),
        "acc": [_rounded(acc[idx, c], 7) for c in range(acc.shape[1])],
        "disp": [_rounded(disp[idx, c], 7) for c in range(disp.shape[1])],
        "rigidR": np.round(res.rigid_R, 8).tolist() if res.rigid_R is not None else [],
        "svdN": np.round(res.svd_noise, 10).tolist() if res.svd_noise is not None else [],  # []: no switch
        "events": ev(res.events_svd),
        "eventsRaw": ev(res.events_raw),
        **_geometry(t),
    }
    if t.has_control:
        data["tableAcc"] = _rounded(res.table_acc[idx], 7)
        data["tableDisp"] = _rounded(res.table_disp[idx], 7)
    html = _TRANSIENT_TEMPLATE.read_text(encoding="utf-8").replace("/*__ODS_DATA__*/", embed_json(data))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8", newline="\n")
    return out_path
