"""End-to-end processing: test data -> spectra -> peaks -> ODS shapes, plus file export."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ._compat import module_aliases, renamed_fields, renamed_kwargs
from .io import TestData
from .shapes import Peak, accel_to_displacement, find_peaks, relative_transmissibility, rigid_body_projector
from .spectra import Spectra, combine_controls, compute_spectra, nfft_for_resolution


@renamed_fields(  # old names, through 0.7.x (issue #35)
    T_el="T_elastic",
    disp="disp_mm_per_unit",
    disp_el="disp_elastic_mm_per_unit",
    rigid_R="rigid_projector",
    band="band_hz",
    G_ctrl="control_asd",
    ctrl_scale="control_scale",
)
@dataclass
class SpectralResults:
    """What ``run`` returns: spectra, transmissibility views, displacement (mm per unit of input
    acceleration) and peaks. Old field names work through 0.7.x with a DeprecationWarning."""

    test: TestData
    spectra: Spectra
    # The relative and elastic views need the table motion, so they are None without a control.
    T_rel: np.ndarray | None  # (nf, nch) transmissibility relative to the table, (unit/unit)
    T_elastic: np.ndarray | None  # (nf, nch) elastic part: rigid-body motion removed (control column = 0)
    # With a control: displacement relative to the table, mm per unit of table accel.
    # Field data (reference only): absolute displacement, mm per unit of reference accel.
    disp_mm_per_unit: np.ndarray  # (nf, nch)
    disp_elastic_mm_per_unit: np.ndarray | None  # (nf, nch) elastic displacement, mm per unit of input accel
    rigid_projector: np.ndarray | None  # (nresp, nresp) R: rigid-body removal projector over the response channels
    peaks: list[Peak]
    band_hz: tuple[float, float]  # (min, max) Hz
    # Shaker test only (None for field data): the combined control ASD in table units (units^2/Hz)
    # and the real per-bin scale s = sqrt((G_pp / g_p^2) / G_control) applied to T (1 for one control).
    control_asd: np.ndarray | None = None
    control_scale: np.ndarray | None = None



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


@renamed_kwargs(band="band_hz")
def run(
    test: TestData,
    df: float = 0.625,
    band_hz: tuple[float, float] = (20.0, 2000.0),
    prominence_db: float = 3.0,
    min_coh: float = 0.5,
) -> SpectralResults:
    """Spectral ODS of ``test``: spectra at resolution ``df`` (Hz), then peaks in ``band_hz``.

    ``band_hz`` is the (min, max) analysis band in Hz; a peak needs ``prominence_db`` dB of
    prominence and a weighted coherence of at least ``min_coh``. The keyword ``band`` still works
    through 0.7.x with a DeprecationWarning. Raises ``ValueError`` for a bad ``df`` or reference.
    """
    reference = test.reference
    check_reference_signals(test)
    if not df > 0:
        raise ValueError(f"df must be a positive frequency resolution (Hz), got {df!r}")
    nfft = nfft_for_resolution(test.fs, df)
    spectra = compute_spectra(test.data, reference, test.fs, nfft)
    resp = test.responses

    if not test.has_control:
        # Field data: T is per unit acceleration of the reference sensor along its own axis.
        # No table motion is known, so there is no relative or elastic view.
        disp = accel_to_displacement(spectra.T, spectra.f, test.units)
        others = test.others
        peaks = find_peaks(
            spectra.f, spectra.T[:, others], spectra.coh[:, others], band_hz, prominence_db, min_coh, channel_power=spectra.Gxx[:, others]
        )
        return SpectralResults(test, spectra, None, None, disp, None, None, peaks, band_hz)

    # H1 is referenced to what the control reads, (d_ctrl . e) * table acceleration. Rescale so
    # T is per unit table acceleration along e; otherwise an inverted (-Z) or skewed control
    # breaks the relative view and the base-node motion.
    gains = control_gains(test)
    phase_ref_gain = float(gains[list(test.controls).index(test.control)])
    # b = phase_ref_gain * a_table, so H1 against b is T_true / phase_ref_gain: multiply to get T per unit a_table.
    spectra.T = spectra.T * phase_ref_gain
    # Several controls: the phase stays referenced to control p, but the magnitude is rescaled
    # per bin to the control ASD the controller held to the profile (average or max of the
    # controls), so |T| reads "per unit of controlled level". control_scale is real, so phase
    # is untouched; one control gives control_scale = 1 exactly.
    control_asd = combine_controls(spectra.Gxx, test.controls, gains, test.control_scheme)
    T_table = spectra.T  # per unit table acceleration (at control p), before the controller's scaling
    if test.controls.size > 1:
        G_phase_ref = spectra.Gxx[:, test.control] / phase_ref_gain**2
        with np.errstate(divide="ignore", invalid="ignore"):
            control_scale = np.sqrt(G_phase_ref / control_asd)
        control_scale = np.where(np.isfinite(control_scale) & (control_asd > 0), control_scale, 1.0)
        spectra.T = spectra.T * control_scale[:, None]
    else:
        control_scale = np.ones_like(spectra.f)
    # The table moves rigidly by control_scale (per unit controlled level) along e, so subtract control_scale * (d.e).
    T_rel = relative_transmissibility(
        spectra.T, test.channel_dirs, test.excitation_axis, control_scale if test.controls.size > 1 else None
    )
    T_rel[:, test.control] = 0.0  # the phase reference: zero relative motion by definition
    disp = accel_to_displacement(T_rel, spectra.f, test.units)

    node_pos = dict(zip(test.node_ids.tolist(), test.node_xyz))
    positions = np.array([node_pos[int(n)] for n in test.channel_nodes[resp]])
    R = rigid_body_projector(positions, test.channel_dirs[resp])
    T_elastic = np.zeros_like(T_rel)
    T_elastic[:, resp] = T_rel[:, resp] @ R.T  # table motion is rigid too, so T or T_rel give the same result
    disp_elastic = accel_to_displacement(T_elastic, spectra.f, test.units)

    # Peaks come from T per unit table motion: control_scale(f) follows the control spectra, not the unit.
    # Under max control a fixture resonance dips control_scale, which flattens a real mode on its flank
    # (parity-multi at df 2 Hz loses the 224 Hz mode if peaks are picked from the scaled T).
    # control_scale is one real number per bin, so MPC and the |T|^2-weighted coherence are unaffected.
    peaks = find_peaks(spectra.f, T_table[:, resp], spectra.coh[:, resp], band_hz, prominence_db, min_coh)
    return SpectralResults(test, spectra, T_rel, T_elastic, disp, disp_elastic, R, peaks, band_hz, control_asd, control_scale)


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


def export_results(res: SpectralResults, out_dir: Path) -> list[Path]:
    """Write NPZ (everything) + CSVs (spectra and per-peak shapes). Returns written paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    test, spectra = res.test, res.spectra
    names = test.channel_names
    written = []

    peak_bins = [peak.bin_index for peak in res.peaks]
    # Relative / elastic arrays exist only with a control (shaker test); field data leaves them out.
    control_only_arrays = (
        dict(
            T_rel=res.T_rel,
            T_elastic=res.T_elastic,
            disp_elastic_mm_per_unit=res.disp_elastic_mm_per_unit,
            rigid_projector=res.rigid_projector,
            peak_shapes_elastic_mm_per_unit=res.disp_elastic_mm_per_unit[peak_bins],
            control_channels=test.controls,
            control_scheme=test.control_scheme or "single",
            control_asd=res.control_asd,
            control_scale=res.control_scale,
            # Old key names, with the same values, through 0.7.x (issue #35, D-19)
            rigid_R=res.rigid_projector,
            Gctrl=res.control_asd,
            ctrl_scale=res.control_scale,
        )
        if test.has_control
        else {}
    )
    out_path = out_dir / "ods_results.npz"
    np.savez_compressed(
        out_path,
        f=spectra.f,
        T=spectra.T,
        disp_mm_per_unit=res.disp_mm_per_unit,
        **control_only_arrays,
        reference_role="control" if test.has_control else "reference",
        reference_channel=test.reference,
        coherence=spectra.coh,
        Gbb=spectra.Gbb,
        Gxx=spectra.Gxx,
        channels=np.array(names),
        channel_nodes=test.channel_nodes,
        channel_dirs=test.channel_dirs,
        peak_f=np.array([peak.f for peak in res.peaks]),
        peak_index=np.array([peak.bin_index for peak in res.peaks], dtype=int),
        peak_mpc_abs=np.array([peak.mpc for peak in res.peaks]),
        peak_coh_weighted=np.array([peak.coh_weighted for peak in res.peaks]),
        peak_shapes_mm_per_unit=res.disp_mm_per_unit[peak_bins],
        nfft=spectra.nfft,
        n_avg=spectra.n_avg,
        fs=test.fs,
    )
    written.append(out_path)

    up_to_fmax = spectra.f <= res.band_hz[1]
    f = spectra.f[up_to_fmax]

    def _write_csv_table(path: Path, header: list[str], cols: list[np.ndarray]) -> None:
        np.savetxt(path, np.column_stack(cols), delimiter=",", header=",".join(map(csv_cell, header)), comments="", fmt="%.6g", encoding="utf-8")
        written.append(path)

    _write_csv_table(
        out_dir / "transmissibility.csv",
        ["f_hz"] + [f"{n}_mag" for n in names] + [f"{n}_phase_deg" for n in names],
        [f, np.abs(spectra.T[up_to_fmax]), np.degrees(np.angle(spectra.T[up_to_fmax]))],
    )
    _write_csv_table(out_dir / "coherence.csv", ["f_hz"] + names, [f, spectra.coh[up_to_fmax]])
    asd_unit = f"{test.units}^2/Hz"
    asd_head, asd_cols = ["f_hz"] + [f"{n}_{asd_unit}" for n in names], [f, spectra.Gxx[up_to_fmax]]
    if test.has_control and test.controls.size > 1:  # the combined control spectrum the controller held
        asd_head.append(f"control_{test.control_scheme}_{asd_unit}")
        asd_cols.append(res.control_asd[up_to_fmax])
    _write_csv_table(out_dir / "asd.csv", asd_head, asd_cols)

    out_path = out_dir / "ods_peaks.csv"
    with open(out_path, "w", encoding="utf-8") as fh:
        header = "peak,f_hz,mpc_abs,channel,node,dx,dy,dz,T_mag,T_phase_deg".split(",")
        if test.has_control:
            header += [
                "T_rel_mag",
                "T_rel_phase_deg",
                f"disp_rel_mm_per_{test.units}",
                "disp_rel_phase_deg",
                f"disp_elastic_mm_per_{test.units}",
                "disp_elastic_phase_deg",
            ]
        else:  # field data: absolute displacement per unit of reference acceleration
            header += [f"disp_mm_per_{test.units}_ref", "disp_phase_deg"]
        header.append("coherence")
        fh.write(",".join(map(csv_cell, header)) + "\n")

        def _mag_phase(z: complex) -> str:
            return f"{abs(z):.6g},{np.degrees(np.angle(z)):.2f}"

        for peak_number, peak in enumerate(res.peaks, start=1):
            bin_index = peak.bin_index
            for c in test.responses:
                dx, dy, dz = test.channel_dirs[c]
                if test.has_control:
                    vals = (
                        f"{_mag_phase(spectra.T[bin_index, c])},{_mag_phase(res.T_rel[bin_index, c])},"
                        f"{_mag_phase(res.disp_mm_per_unit[bin_index, c])},{_mag_phase(res.disp_elastic_mm_per_unit[bin_index, c])}"
                    )
                else:
                    vals = f"{_mag_phase(spectra.T[bin_index, c])},{_mag_phase(res.disp_mm_per_unit[bin_index, c])}"
                fh.write(
                    f"{peak_number},{peak.f:.3f},{peak.mpc:.3f},{csv_cell(names[c])},{test.channel_nodes[c]},"
                    f"{dx:g},{dy:g},{dz:g},{vals},{spectra.coh[bin_index, c]:.4f}\n"
                )
    written.append(out_path)
    return written


# Old names, through 0.7.x (issue #35): ``Results`` and ``export`` warn and serve the new ones.
__getattr__ = module_aliases(__name__, globals(), Results="SpectralResults", export="export_results")
