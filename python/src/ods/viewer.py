"""Build the standalone HTML ODS viewer (no external scripts; data embedded as JSON)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import G0
from .pipeline import SpectralResults
from .shapes import node_projectors

_TEMPLATE = Path(__file__).with_name("viewer_template.html")
_TRANSIENT_TEMPLATE = Path(__file__).with_name("transient_viewer_template.html")
# Above this the embedded data makes the page slow to open; the CLI says so (lower --max-points).
VIEWER_WARN_BYTES = 20 * 2**20


def _round_sig_figs(a: np.ndarray, sig_figs: int = 5) -> list[float]:
    """Round to ``sig_figs`` significant figures to keep the embedded JSON small."""
    return [float(f"{value:.{sig_figs}g}") for value in np.asarray(a, dtype=float)]


def _replace_nonfinite(obj):
    """Replace NaN/inf with 0 throughout: JSON has no NaN, and one would blank the whole viewer.

    The MATLAB builder writes 0 for non-finite numbers too.
    """
    if isinstance(obj, float):
        return obj if np.isfinite(obj) else 0.0
    if isinstance(obj, dict):
        return {k: _replace_nonfinite(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_replace_nonfinite(v) for v in obj]
    return obj


def embed_json(data: dict) -> str:
    """JSON that is safe inside <script type="application/json">.

    Escaping every < (not only </) also stops "<!--<script" in a channel name from switching the
    HTML parser into a state where the page's own </script> no longer ends the data block.
    \\u003c etc. are ordinary JSON escapes, so JSON.parse returns the original text.
    """
    text = json.dumps(_replace_nonfinite(data), separators=(",", ":"), allow_nan=False)
    return text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def build_viewer(res: SpectralResults, out_path: Path, title: str = "Shaker test") -> Path:
    """Write the viewer page. Without a control (field data) only the Absolute view is offered."""
    test, spectra = res.test, res.spectra
    in_view = (spectra.f >= res.band_hz[0] * 0.8) & (spectra.f <= res.band_hz[1])
    bin_to_display_index = -np.ones(spectra.f.size, dtype=int)
    bin_to_display_index[in_view] = np.arange(int(in_view.sum()))

    projectors = node_projectors(test.node_ids, test.channel_nodes, test.channel_dirs, test.responses)
    several_controls = test.has_control and test.controls.size > 1
    if several_controls:  # rms of the combined control spectrum the controller held to the profile
        input_rms = float(np.sqrt(np.sum(res.control_asd[1:]) * (spectra.f[1] - spectra.f[0])))
    elif test.has_control:
        # The control reads g = d_ctrl . e of the table, so its rms is |g| x the table rms. run()
        # rejects |g| < 0.5; the guard only protects hand-built results from dividing by ~0.
        input_rms = float(np.std(test.data[:, test.control]) / max(abs(test.channel_dirs[test.control] @ test.excitation_axis), 0.5))
    else:
        input_rms = float(np.std(test.data[:, test.reference]))  # field data: rms at the reference sensor
    data = {
        "meta": {
            "title": title,
            "fs": test.fs,
            "df": float(spectra.f[1] - spectra.f[0]),
            "nAvg": spectra.n_avg,
            "units": test.units,
            "toSi": G0 if test.units.lower() == "g" else 1.0,
            "excitation": test.excitation_axis.tolist() if test.has_control else [],
            "bandHz": list(res.band_hz),
            "control": int(test.control) if test.has_control else -1,  # -1: field data, Absolute view only
            "reference": int(test.reference),
            "controls": test.controls.tolist(),
            "controlScheme": (test.control_scheme or "single") if test.has_control else "none",
            "inputRms": input_rms,
        },
        "f": _round_sig_figs(spectra.f[in_view], 7),
        "channels": [
            {"name": name, "node": int(node), "dir": [round(float(v), 6) for v in direction]}
            for name, node, direction in zip(test.channel_names, test.channel_nodes, test.channel_dirs)
        ],
        "Tre": [_round_sig_figs(spectra.T[in_view, c].real) for c in range(spectra.T.shape[1])],
        "Tim": [_round_sig_figs(spectra.T[in_view, c].imag) for c in range(spectra.T.shape[1])],
        "coh": [_round_sig_figs(spectra.coh[in_view, c], 4) for c in range(spectra.T.shape[1])],
        "nodes": [
            {"id": int(i), "x": float(x), "y": float(y), "z": float(z), "base": bool(b)}
            for i, (x, y, z), b in zip(test.node_ids, test.node_xyz, test.node_is_base)
        ],
        "lines": [[int(a), int(b)] for a, b in test.lines],
        "responses": test.responses.tolist(),
        "rigidProjector": np.round(res.rigid_projector, 8).tolist() if res.rigid_projector is not None else [],
        "projectors": {
            str(node_id): {"channelIdx": channel_idx.tolist(), "P": np.round(P, 8).tolist()} for node_id, (channel_idx, P) in projectors.items()
        },
        "peaks": [
            {"bin": int(bin_to_display_index[peak.bin_index]), "f": peak.f, "indicatorDb": peak.indicator_db, "coh": peak.coh_weighted}
            for peak in res.peaks
            if bin_to_display_index[peak.bin_index] >= 0
        ],
    }
    if several_controls:  # table motion per unit of controlled level, for the relative view and base nodes
        data["tableScale"] = _round_sig_figs(res.control_scale[in_view], 6)
    if not test.has_control:  # field data: peaks come from the response ASDs, so plot those
        data["asd"] = [_round_sig_figs(spectra.Gxx[in_view, c]) for c in range(spectra.Gxx.shape[1])]
    # read_text turns any CRLF into LF and newline="\n" keeps it that way on Windows: the page's
    # Content-Security-Policy allows its script by a hash of the exact (LF) script text.
    html = _TEMPLATE.read_text(encoding="utf-8").replace("/*__ODS_DATA__*/", embed_json(data))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8", newline="\n")
    return out_path


def _geometry_json(test) -> dict:
    """Nodes, wireframe lines, channels and the per-node projectors, as the transient viewer embeds them
    (the spectral viewer builds the same keys inline in ``build_viewer``)."""
    projectors = node_projectors(test.node_ids, test.channel_nodes, test.channel_dirs, test.responses)
    return {
        "channels": [
            {"name": name, "node": int(node), "dir": [round(float(v), 6) for v in direction]}
            for name, node, direction in zip(test.channel_names, test.channel_nodes, test.channel_dirs)
        ],
        "nodes": [
            {"id": int(i), "x": float(x), "y": float(y), "z": float(z), "base": bool(b)}
            for i, (x, y, z), b in zip(test.node_ids, test.node_xyz, test.node_is_base)
        ],
        "lines": [[int(a), int(b)] for a, b in test.lines],
        "responses": test.responses.tolist(),
        "projectors": {
            str(node_id): {"channelIdx": channel_idx.tolist(), "P": np.round(P, 8).tolist()} for node_id, (channel_idx, P) in projectors.items()
        },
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
    ``res.svd_applied`` names.
    """
    from .transient import all_events, transient_display_indices

    test = res.test
    display_samples = transient_display_indices(res.t.size, all_events(res), max_points)
    display_position = {int(i): j for j, i in enumerate(display_samples)}
    decimation_step = max(1, int(np.ceil(res.t.size / max_points)))
    # The cleaning is a projection (N is idempotent), so the raw arrays cannot be rebuilt from the
    # cleaned ones: run_transient keeps them.
    acc = res.acc if res.acc_raw is None else res.acc_raw
    disp = res.disp_mm if res.disp_raw_mm is None else res.disp_raw_mm

    def _events_json(events):
        chosen = res.events if events is None else events
        return [{"sample": display_position[event.sample_index], "t": event.t, "normMm": event.norm_mm, "channel": event.channel} for event in chosen]

    data = {
        "meta": {
            "title": title,
            "fs": test.fs,
            "units": test.units,
            "excitation": test.excitation_axis.tolist() if test.has_control else [],
            "control": int(test.control) if test.has_control else -1,
            "controls": test.controls.tolist(),
            "highpassHz": res.highpass_hz,
            "lowpassHz": res.lowpass_hz,
            "baselineS": round(res.baseline_s, 6),
            "windowS": [round(res.window_s[0], 6), round(res.window_s[1], 6)],
            "minSpacingS": res.min_spacing_s,
            "eventView": res.event_view,
            "nSamples": int(res.t.size),
            "step": decimation_step,
            "svd": bool(res.svd_applied),
            "svdRank": int(res.svd_rank),
            "svdNDirections": int(res.svd_n_directions),
        },
        "t": _round_sig_figs(res.t[display_samples], 9),
        "acc": [_round_sig_figs(acc[display_samples, c], 7) for c in range(acc.shape[1])],
        "disp": [_round_sig_figs(disp[display_samples, c], 7) for c in range(disp.shape[1])],
        "rigidProjector": np.round(res.rigid_projector, 8).tolist() if res.rigid_projector is not None else [],
        "svdNoise": np.round(res.svd_noise, 10).tolist() if res.svd_noise is not None else [],  # []: no switch
        "events": _events_json(res.events_svd),
        "eventsRaw": _events_json(res.events_raw),
        **_geometry_json(test),
    }
    if test.has_control:
        data["tableAcc"] = _round_sig_figs(res.table_acc[display_samples], 7)
        data["tableDisp"] = _round_sig_figs(res.table_disp_mm[display_samples], 7)
    html = _TRANSIENT_TEMPLATE.read_text(encoding="utf-8").replace("/*__ODS_DATA__*/", embed_json(data))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8", newline="\n")
    return out_path
