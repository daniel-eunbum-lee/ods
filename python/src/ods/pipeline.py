"""End-to-end processing: test data -> spectra -> peaks -> ODS shapes, plus file export."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .io import TestData
from .shapes import Peak, accel_to_displacement, find_peaks, relative_transmissibility, rigid_body_projector
from .spectra import Spectra, combine_controls, compute_spectra, nfft_for_resolution


@dataclass
class Results:
    test: TestData
    spectra: Spectra
    # The relative and elastic views need the table motion, so they are None without a control.
    T_rel: np.ndarray | None  # (nf, nch) transmissibility relative to the table, (unit/unit)
    T_el: np.ndarray | None  # (nf, nch) elastic part: rigid-body motion removed (control column = 0)
    # With a control: displacement relative to the table, mm per unit of table accel.
    # Field data (reference only): absolute displacement, mm per unit of reference accel.
    disp: np.ndarray  # (nf, nch)
    disp_el: np.ndarray | None  # (nf, nch) elastic displacement, mm per unit of input accel
    rigid_R: np.ndarray | None  # (nresp, nresp) rigid-body removal projector over response channels
    peaks: list[Peak]
    band: tuple[float, float]
    # Shaker test only (None for field data): the combined control ASD in table units (units^2/Hz)
    # and the real per-bin scale s = sqrt((G_pp / g_p^2) / G_ctrl) applied to T (1 for one control).
    G_ctrl: np.ndarray | None = None
    ctrl_scale: np.ndarray | None = None


def check_reference_signals(test: TestData) -> None:
    """Raise if a control (or the field reference) is constant or not finite: nothing to reference to."""
    for c in test.controls if test.has_control else [test.reference]:
        if not np.std(test.data[:, c]) > 0:  # also catches NaN
            role = "Control" if test.has_control else "Reference"
            raise ValueError(f"{role} channel {test.channel_names[c]!r} is constant (or not finite): no reference signal")


def control_gains(test: TestData) -> np.ndarray:
    """g = d_c . e per control: what each control reads per unit table acceleration.

    A control more than 60 deg off the excitation axis (|g| < 0.5) is rejected as a probable
    setup error. Only call with a control (shaker test).
    """
    gains = test.channel_dirs[test.controls] @ test.excitation_axis
    for c, g in zip(test.controls, gains):
        if abs(g) < 0.5:
            name = f"Control {test.channel_names[c]!r}" if test.controls.size > 1 else "Control"
            raise ValueError(
                f"{name} direction is {np.degrees(np.arccos(min(1.0, abs(g)))):.0f} deg from the excitation "
                "axis; check its direction in channels.csv and excitation_axis in test.json"
            )
    return gains


def run(
    test: TestData,
    df: float = 0.625,
    band: tuple[float, float] = (20.0, 2000.0),
    prominence_db: float = 3.0,
    min_coh: float = 0.5,
) -> Results:
    ref = test.reference
    check_reference_signals(test)
    if not df > 0:
        raise ValueError(f"df must be a positive frequency resolution (Hz), got {df!r}")
    nfft = nfft_for_resolution(test.fs, df)
    sp = compute_spectra(test.data, ref, test.fs, nfft)
    resp = test.responses

    if not test.has_control:
        # Field data: T is per unit acceleration of the reference sensor along its own axis.
        # No table motion is known, so there is no relative or elastic view.
        disp = accel_to_displacement(sp.T, sp.f, test.units)
        others = test.others
        peaks = find_peaks(sp.f, sp.T[:, others], sp.coh[:, others], band, prominence_db, min_coh, power=sp.Gxx[:, others])
        return Results(test, sp, None, None, disp, None, None, peaks, band)

    # H1 is referenced to what the control reads, (d_ctrl . e) * table acceleration. Rescale so
    # T is per unit table acceleration along e; otherwise an inverted (-Z) or skewed control
    # breaks the relative view and the base-node motion.
    gains = control_gains(test)
    gain = float(gains[list(test.controls).index(test.control)])
    # b = gain * a_table, so H1 against b is T_true / gain: multiply to get T per unit a_table.
    sp.T = sp.T * gain
    # Several controls: the phase stays referenced to control p, but the magnitude is rescaled
    # per bin to the control ASD the controller held to the profile (average or max of the
    # controls), so |T| reads "per unit of controlled level". s is real, so phase is untouched;
    # one control gives s = 1 exactly.
    G_ctrl = combine_controls(sp.Gxx, test.controls, gains, test.control_scheme)
    T_table = sp.T  # per unit table acceleration (at control p), before the controller's scaling
    if test.controls.size > 1:
        G_p = sp.Gxx[:, test.control] / gain**2
        with np.errstate(divide="ignore", invalid="ignore"):
            s = np.sqrt(G_p / G_ctrl)
        s = np.where(np.isfinite(s) & (G_ctrl > 0), s, 1.0)
        sp.T = sp.T * s[:, None]
    else:
        s = np.ones_like(sp.f)
    # The table moves rigidly by s (per unit controlled level) along e, so subtract s * (d.e).
    T_rel = relative_transmissibility(sp.T, test.channel_dirs, test.excitation_axis, s if test.controls.size > 1 else None)
    T_rel[:, test.control] = 0.0  # the phase reference: zero relative motion by definition
    disp = accel_to_displacement(T_rel, sp.f, test.units)

    node_pos = dict(zip(test.node_ids.tolist(), test.node_xyz))
    positions = np.array([node_pos[int(n)] for n in test.channel_nodes[resp]])
    R = rigid_body_projector(positions, test.channel_dirs[resp])
    T_el = np.zeros_like(T_rel)
    T_el[:, resp] = T_rel[:, resp] @ R.T  # table motion is rigid too, so T or T_rel give the same result
    disp_el = accel_to_displacement(T_el, sp.f, test.units)

    # Peaks come from T per unit table motion: s(f) follows the control spectra, not the unit.
    # Under max control a fixture resonance dips s, which flattens a real mode on its flank
    # (parity-multi at df 2 Hz loses the 224 Hz mode if peaks are picked from the scaled T).
    # s is one real number per bin, so MPC and the |T|^2-weighted coherence are unaffected.
    peaks = find_peaks(sp.f, T_table[:, resp], sp.coh[:, resp], band, prominence_db, min_coh)
    return Results(test, sp, T_rel, T_el, disp, disp_el, R, peaks, band, G_ctrl, s)


def csv_cell(text: str) -> str:
    """One CSV field from user text (a channel name or units), safe to open in a spreadsheet.

    A leading = + - @ (or tab / CR) makes Excel and LibreOffice evaluate the cell as a formula,
    so it gets a ' prefix (the OWASP recommendation). A comma, quote or line break would shift
    the columns, so such a field is quoted as in RFC 4180.
    """
    text = str(text)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        text = "'" + text
    if any(ch in text for ch in ',"\r\n'):
        text = '"' + text.replace('"', '""') + '"'
    return text


def export(res: Results, out_dir: Path) -> list[Path]:
    """Write NPZ (everything) + CSVs (spectra and per-peak shapes). Returns written paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    t, sp = res.test, res.spectra
    names = t.channel_names
    written = []

    pk_idx = [pk.index for pk in res.peaks]
    # Relative / elastic arrays exist only with a control (shaker test); field data leaves them out.
    views = (
        dict(
            T_rel=res.T_rel,
            T_elastic=res.T_el,
            disp_elastic_mm_per_unit=res.disp_el,
            rigid_R=res.rigid_R,
            peak_shapes_elastic_mm_per_unit=res.disp_el[pk_idx],
            control_channels=t.controls,
            control_scheme=t.control_scheme or "single",
            Gctrl=res.G_ctrl,
            ctrl_scale=res.ctrl_scale,
        )
        if t.has_control
        else {}
    )
    p = out_dir / "ods_results.npz"
    np.savez_compressed(
        p,
        f=sp.f,
        T=sp.T,
        disp_mm_per_unit=res.disp,
        **views,
        reference_role="control" if t.has_control else "reference",
        reference_channel=t.reference,
        coherence=sp.coh,
        Gbb=sp.Gbb,
        Gxx=sp.Gxx,
        channels=np.array(names),
        channel_nodes=t.channel_nodes,
        channel_dirs=t.channel_dirs,
        peak_f=np.array([pk.f for pk in res.peaks]),
        peak_index=np.array([pk.index for pk in res.peaks], dtype=int),
        peak_mpc_abs=np.array([pk.mpc for pk in res.peaks]),
        peak_coh_weighted=np.array([pk.coh for pk in res.peaks]),
        peak_shapes_mm_per_unit=res.disp[pk_idx],
        nfft=sp.nfft,
        n_avg=sp.n_avg,
        fs=t.fs,
    )
    written.append(p)

    keep = sp.f <= res.band[1]
    f = sp.f[keep]

    def _table(path: Path, header: list[str], cols: list[np.ndarray]) -> None:
        np.savetxt(path, np.column_stack(cols), delimiter=",", header=",".join(map(csv_cell, header)), comments="", fmt="%.6g", encoding="utf-8")
        written.append(path)

    _table(
        out_dir / "transmissibility.csv",
        ["f_hz"] + [f"{n}_mag" for n in names] + [f"{n}_phase_deg" for n in names],
        [f, np.abs(sp.T[keep]), np.degrees(np.angle(sp.T[keep]))],
    )
    _table(out_dir / "coherence.csv", ["f_hz"] + names, [f, sp.coh[keep]])
    unit2 = f"{t.units}^2/Hz"
    asd_head, asd_cols = ["f_hz"] + [f"{n}_{unit2}" for n in names], [f, sp.Gxx[keep]]
    if t.has_control and t.controls.size > 1:  # the combined control spectrum the controller held
        asd_head.append(f"control_{t.control_scheme}_{unit2}")
        asd_cols.append(res.G_ctrl[keep])
    _table(out_dir / "asd.csv", asd_head, asd_cols)

    p = out_dir / "ods_peaks.csv"
    with open(p, "w", encoding="utf-8") as fh:
        header = "peak,f_hz,mpc_abs,channel,node,dx,dy,dz,T_mag,T_phase_deg".split(",")
        if t.has_control:
            header += [
                "T_rel_mag",
                "T_rel_phase_deg",
                f"disp_rel_mm_per_{t.units}",
                "disp_rel_phase_deg",
                f"disp_elastic_mm_per_{t.units}",
                "disp_elastic_phase_deg",
            ]
        else:  # field data: absolute displacement per unit of reference acceleration
            header += [f"disp_mm_per_{t.units}_ref", "disp_phase_deg"]
        header.append("coherence")
        fh.write(",".join(map(csv_cell, header)) + "\n")

        def _mp(z: complex) -> str:
            return f"{abs(z):.6g},{np.degrees(np.angle(z)):.2f}"

        for i, pk in enumerate(res.peaks, start=1):
            k = pk.index
            for c in t.responses:
                dx, dy, dz = t.channel_dirs[c]
                if t.has_control:
                    vals = f"{_mp(sp.T[k, c])},{_mp(res.T_rel[k, c])},{_mp(res.disp[k, c])},{_mp(res.disp_el[k, c])}"
                else:
                    vals = f"{_mp(sp.T[k, c])},{_mp(res.disp[k, c])}"
                fh.write(f"{i},{pk.f:.3f},{pk.mpc:.3f},{csv_cell(names[c])},{t.channel_nodes[c]},{dx:g},{dy:g},{dz:g},{vals},{sp.coh[k, c]:.4f}\n")
    written.append(p)
    return written
