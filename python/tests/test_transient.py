"""Time-domain (transient) ODS: filter and integration, views, events, export, viewer and CLI.

Accuracy is checked two ways:
* an SDOF under a half-sine base pulse, against an ODE solve that shares no code with the FFT
  path (the ODE set-up is itself checked against the closed-form undamped in-pulse response);
* the synthetic box under a half-sine, against the modal truth (no filtering, no integration).

The SVD noise removal (on by default) is checked on the same box: with sensor noise it restores
the elastic event shapes that a low high-pass leaves noisy, without noise it changes nothing that
matters, and one noise matrix cleans every view consistently.
"""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import json
import re
import warnings
from pathlib import Path

import numpy as np
import pytest
import scipy.integrate

import ods.transient as transient
from ods import G0
from ods.__main__ import main
from ods.io import load_test
from ods.shapes import mac
from ods.synth import build_box_model, half_sine, simulate_shock, write_test
from ods.transient import (
    SVD_MIN_DIRECTIONS,
    export_transient,
    gavish_donoho_omega,
    svd_projector,
    find_events,
    transient_filter,
    filter_and_integrate,
    run_transient,
    taper,
    transient_memory_bytes,
)
from ods.viewer import build_transient_viewer

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(transient.__file__).with_name("transient_viewer_template.html")


@pytest.fixture(scope="module")
def shock(tmp_path_factory):
    """(folder, sim) of the synthetic box under an 11 ms, 20 g half-sine, with sensor noise."""
    d = tmp_path_factory.mktemp("shock") / "box"
    model = build_box_model()
    sim = simulate_shock(model)
    write_test(d, model, sim)
    return d, sim


@pytest.fixture(scope="module")
def shock_clean(tmp_path_factory):
    """The same shock without sensor noise: isolates the filter and integration error."""
    d = tmp_path_factory.mktemp("shock") / "clean"
    model = build_box_model()
    sim = simulate_shock(model, noise_asd=0.0)
    write_test(d, model, sim)
    return d, sim


# ---------- filter, taper, integration ----------


def test_transient_filter_is_a_zero_phase_band_pass():
    fs, nfft = 1000.0, 4096
    f = np.fft.rfftfreq(nfft, 1 / fs)
    H = transient_filter(nfft, fs, highpass_hz=10.0, lowpass_hz=200.0)
    assert H.dtype.kind == "f" and H[0] == 0.0  # real gain: no phase; DC removed
    k_hp, k_lp, k_mid = (int(np.argmin(np.abs(f - v))) for v in (10.0, 200.0, 50.0))
    assert H[k_hp] == pytest.approx(1 / np.sqrt(2), abs=0.01)  # -3 dB at each corner
    assert H[k_lp] == pytest.approx(1 / np.sqrt(2), abs=0.01)
    assert H[k_mid] == pytest.approx(1.0, abs=1e-3)
    assert np.all(transient_filter(nfft, fs, highpass_hz=10.0) <= 1.0)


def test_taper_rises_over_two_percent_at_each_end():
    w = taper(1000)
    assert w[0] > 0 and w[19] < 1 and np.all(w[20:980] == 1) and w[-1] == w[0]
    assert np.allclose(w[:20], w[::-1][:20])


def test_sine_displacement_amplitude_and_sign():
    """1 g at 50 Hz is g0 / (2 pi 50)^2 = 99.36 um, opposite in sign to the acceleration."""
    fs = 5120.0
    t = np.arange(int(4 * fs)) / fs
    a = np.sin(2 * np.pi * 50 * t)
    acc, disp = filter_and_integrate(a[:, None], fs, highpass_hz=2.0, units="g")
    mid = slice(int(1 * fs), int(3 * fs))
    basis = np.column_stack([np.sin(2 * np.pi * 50 * t[mid]), np.cos(2 * np.pi * 50 * t[mid])])
    (s, c), *_ = np.linalg.lstsq(basis, disp[mid, 0], rcond=None)
    expected_mm = G0 / (2 * np.pi * 50) ** 2 * 1e3
    assert expected_mm == pytest.approx(0.09936, rel=1e-4)
    assert s == pytest.approx(-expected_mm, rel=2e-3)  # x = -a / w^2: in antiphase
    assert abs(c) < 1e-3 * expected_mm
    assert np.max(np.abs(acc[mid, 0] - a[mid])) < 1e-3  # 50 Hz is in the pass band
    _, disp_si = filter_and_integrate(a[:, None], fs, highpass_hz=2.0, units="m/s^2")
    assert np.max(np.abs(disp_si[mid] * G0 - disp[mid])) < 1e-9  # g -> m/s^2 conversion only


def test_baseline_removes_an_offset_before_integration():
    """A constant offset would integrate into a parabola; the pre-event mean removes it."""
    fs = 2048.0
    t = np.arange(int(2 * fs)) / fs
    pulse = half_sine(t, 0.5, 0.011, 10.0)
    _, clean = filter_and_integrate(pulse[:, None], fs, highpass_hz=2.0, n_baseline=200)
    _, offset = filter_and_integrate((pulse + 0.3)[:, None], fs, highpass_hz=2.0, n_baseline=200)
    assert np.max(np.abs(offset - clean)) < 1e-9 * np.max(np.abs(clean)) + 1e-12


# ---------- analytic benchmark: SDOF under a half-sine base pulse ----------

FN, ZETA, WIDTH, PEAK, START = 100.0, 0.05, 0.011, 20.0, 0.1


def _sdof_reference(fs: float, duration: float, zeta: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(t, base accel g, relative displacement m) from an ODE solve of z'' + 2 zeta wn z' + wn^2 z = -a_b."""
    t = np.arange(int(round(duration * fs))) / fs
    wn = 2 * np.pi * FN

    def rhs(tt, y):
        return [y[1], -half_sine(tt, START, WIDTH, PEAK) * G0 - 2 * zeta * wn * y[1] - wn**2 * y[0]]

    sol = scipy.integrate.solve_ivp(rhs, (0, t[-1]), [0.0, 0.0], t_eval=t, rtol=1e-10, atol=1e-14, max_step=1 / fs)
    assert sol.success
    return t, half_sine(t, START, WIDTH, PEAK), sol.y


def test_sdof_reference_matches_the_undamped_closed_form():
    """In the pulse, undamped: z = -A g0 / (wn^2 - W^2) (sin W t - (W/wn) sin wn t), W = pi / width."""
    fs = 20480.0
    t, _, y = _sdof_reference(fs, 0.13, zeta=0.0)
    wn, W = 2 * np.pi * FN, np.pi / WIDTH
    tau = t - START
    inside = (tau >= 0) & (tau <= WIDTH)
    exact = -PEAK * G0 / (wn**2 - W**2) * (np.sin(W * tau[inside]) - W / wn * np.sin(wn * tau[inside]))
    assert np.max(np.abs(y[0][inside] - exact)) < 1e-7 * np.max(np.abs(exact))


def test_sdof_half_sine_relative_displacement_matches_ode(record_metric):
    fs = 20480.0
    t, base, y = _sdof_reference(fs, 1.0, ZETA)
    wn = 2 * np.pi * FN
    z_mm = y[0] * 1e3
    # Absolute acceleration = z'' + a_b, which the equation of motion gives as -2 zeta wn z' - wn^2 z.
    a_abs = (-2 * ZETA * wn * y[1] - wn**2 * y[0]) / G0  # g
    data = np.column_stack([base, a_abs])
    for highpass_hz, limit in ((0.1, 0.01), (1.0, 0.015)):
        # At a 0.1 Hz high-pass on 1 s the corner is below the bin spacing: this checks the integration itself.
        _, disp = filter_and_integrate(data, fs, highpass_hz=highpass_hz, units="g", n_baseline=int(0.05 * fs))
        rel = disp[:, 1] - disp[:, 0]
        peak_err = abs(np.max(np.abs(rel)) / np.max(np.abs(z_mm)) - 1)
        hist_err = np.max(np.abs(rel - z_mm)) / np.max(np.abs(z_mm))
        record_metric(f"sdof_halfsine_peak_error_hp{highpass_hz:g}", peak_err, limit, units="fraction")
        record_metric(f"sdof_halfsine_history_error_hp{highpass_hz:g}", hist_err, 0.02, units="fraction of peak")
        assert peak_err < limit, f"high-pass {highpass_hz} Hz: peak relative displacement off by {peak_err:.2%}"
        assert hist_err < 0.02
    assert np.max(np.abs(z_mm)) == pytest.approx(0.789, rel=0.01)  # magnitude sanity: ~0.8 mm


# ---------- the synthetic box against its modal truth ----------


def test_box_shock_matches_the_noise_free_truth(shock_clean, record_metric):
    """Without noise and with a low high-pass, the pipeline reproduces the truth to < 0.5 % FS."""
    d, sim = shock_clean
    test = load_test(d)
    with pytest.warns(UserWarning, match="shorter than 2/hp"):  # a negligible high-pass, on purpose
        res = run_transient(test, highpass_hz=0.1)
    u = sim["shock"]["disp_rel_mm"]  # (N, 3n): channels are axis-aligned triaxes in DOF order
    resp = test.responses
    err_rel = np.max(np.abs(res.disp_rel_mm[:, resp] - u)) / np.max(np.abs(u))
    el = u @ res.rigid_projector.T
    err_el = np.max(np.abs(res.disp_elastic_mm[:, resp] - el)) / np.max(np.abs(el))
    record_metric("box_shock_rel_disp_error", err_rel, 0.005, units="fraction of full scale")
    record_metric("box_shock_elastic_disp_error", err_el, 0.005, units="fraction of full scale")
    assert err_rel < 0.005 and err_el < 0.005
    assert np.max(np.abs(res.disp_rel_mm[:, test.control])) < 1e-9  # the table relative to itself


def test_box_shock_event_shapes_with_sensor_noise(shock, record_metric):
    """With noise the high-pass must sit well above the noise integration: at 10 Hz the elastic
    shapes at the events match the truth (MAC >= 0.99) and the first event is the true peak."""
    d, sim = shock
    test = load_test(d)
    res = run_transient(test, highpass_hz=10.0)
    resp = test.responses
    el = sim["shock"]["disp_rel_mm"] @ res.rigid_projector.T
    assert len(res.events) == 5
    true_peak = int(np.argmax(np.linalg.norm(el, axis=1)))
    assert abs(res.events[0].sample_index - true_peak) <= 1
    worst = min(mac(res.disp_elastic_mm[e.sample_index, resp], el[e.sample_index]) for e in res.events[:3])
    record_metric("box_shock_event_mac_elastic_min", worst, 0.99, op=">")
    assert worst >= 0.99
    assert all(res.events[i].norm_mm >= res.events[i + 1].norm_mm for i in range(len(res.events) - 1))


# ---------- views ----------


def _rigid_test(shock_dir: Path):
    """The box channels driven by pure rigid motion: table along Z plus a sway and a rotation."""
    test = load_test(shock_dir)
    fs, n = test.fs, test.data.shape[0]
    t = np.arange(n) / fs
    b = half_sine(t, 0.1, 0.011, 20.0)
    v = np.column_stack([half_sine(t, 0.12, 0.02, 3.0), -half_sine(t, 0.13, 0.03, 2.0), 0 * t])  # g
    alpha = np.column_stack([0 * t, half_sine(t, 0.11, 0.025, 40.0), half_sine(t, 0.14, 0.02, -25.0)])  # g/m
    pos = dict(zip(test.node_ids.tolist(), test.node_xyz))
    data = np.zeros_like(test.data, dtype=float)
    for c in range(data.shape[1]):
        d = test.channel_dirs[c]
        if c == test.control:
            data[:, c] = b * (d @ test.excitation_axis)
        else:
            p = pos[int(test.channel_nodes[c])]
            acc = b[:, None] * test.excitation_axis + v + np.cross(alpha, p)
            data[:, c] = acc @ d
    return dataclasses.replace(test, data=data), b


def test_rigid_motion_has_no_elastic_part(shock):
    test, b = _rigid_test(shock[0])
    res = run_transient(test, highpass_hz=2.0)
    resp = test.responses
    assert np.max(np.abs(res.disp_rel_mm[:, resp])) > 0.1  # there is relative (rigid) motion ...
    assert np.max(np.abs(res.disp_elastic_mm)) < 1e-9 * np.max(np.abs(res.disp_rel_mm))  # ... and none of it is elastic
    assert np.max(np.abs(res.acc_elastic)) < 1e-9 * np.max(np.abs(res.acc_rel))
    assert np.allclose(res.table_acc, res.acc[:, test.control])


@pytest.mark.parametrize("direction", [(0.0, 0.0, -1.0), (0.6, 0.0, 0.8)], ids=["inverted", "skewed"])
def test_inverted_or_skewed_control_gives_the_same_views(shock, direction):
    """A control mounted upside down or tilted reads g = d.e of the table; dividing by g undoes it."""
    test = load_test(shock[0])
    ref = run_transient(test)
    d = np.array(direction)
    g = d @ test.excitation_axis
    data = test.data.astype(float).copy()
    data[:, test.control] *= g
    dirs = test.channel_dirs.copy()
    dirs[test.control] = d
    res = run_transient(dataclasses.replace(test, data=data, channel_dirs=dirs))
    for name in ("disp_rel_mm", "disp_elastic_mm", "acc_rel", "table_disp_mm"):
        a, r = getattr(res, name), getattr(ref, name)
        assert np.max(np.abs(a - r)) < 1e-6 * np.max(np.abs(r)), name
    assert [e.sample_index for e in res.events] == [e.sample_index for e in ref.events]


@pytest.mark.parametrize("scheme", ["average", "max"])
def test_several_controls_use_their_gain_corrected_average(shock, scheme):
    """A second, inverted copy of the control gives the same table and views under either scheme."""
    test = load_test(shock[0])
    ref = run_transient(test)
    c = test.control
    data = np.column_stack([test.data, -test.data[:, c]])
    t2 = dataclasses.replace(
        test,
        data=data,
        channel_names=test.channel_names + ["CTRL2"],
        channel_nodes=np.append(test.channel_nodes, test.channel_nodes[c]),
        channel_dirs=np.vstack([test.channel_dirs, -test.channel_dirs[c]]),
        controls=np.array([c, data.shape[1] - 1]),
        control_scheme=scheme,
    )
    res = run_transient(t2)
    assert np.allclose(res.table_disp_mm, ref.table_disp_mm, rtol=0, atol=1e-9 * np.max(np.abs(ref.table_disp_mm)))
    assert np.allclose(res.disp_elastic_mm[:, : ref.disp_elastic_mm.shape[1]], ref.disp_elastic_mm, atol=1e-9 * np.max(np.abs(ref.disp_elastic_mm)))


def _field(test):
    """The box test without the table channel, a top-corner Z sensor marked as the reference."""
    keep = [i for i in range(len(test.channel_names)) if i != test.control]
    names = [test.channel_names[i] for i in keep]
    return dataclasses.replace(
        test,
        data=test.data[:, keep],
        channel_names=names,
        channel_nodes=test.channel_nodes[keep],
        channel_dirs=test.channel_dirs[keep],
        control=None,
        reference=names.index("N5Z"),
        controls=np.array([], dtype=int),
        excitation_axis=None,
    )


def test_field_data_gives_the_absolute_view_only(shock, tmp_path):
    test = load_test(shock[0])
    field = _field(test)
    res = run_transient(field)
    assert res.acc_rel is None and res.disp_elastic_mm is None and res.rigid_projector is None and res.table_acc is None
    assert res.event_view == "absolute" and res.events
    # Without the SVD, the absolute motion does not depend on the roles (with it, the subspace is
    # taken from the absolute rather than the elastic acceleration, so it differs).
    shaker = run_transient(test, svd=False)
    keep = [i for i in range(len(test.channel_names)) if i != test.control]
    assert np.allclose(res.disp_raw_mm, shaker.disp_mm[:, keep])
    # Field data: the noise matrix is I - P over the responses, from the absolute acceleration.
    N = res.svd_noise
    assert res.svd_applied and np.allclose(N, N.T) and np.allclose(N @ N, N, atol=1e-12)
    resp = field.responses
    # Tolerances relative to the data: the products round differently with each BLAS (CI platforms).
    assert np.allclose(res.disp_mm[:, resp], res.disp_raw_mm[:, resp] - res.disp_raw_mm[:, resp] @ N, atol=1e-12 * np.abs(res.disp_raw_mm).max())
    assert np.allclose(res.acc[:, resp], res.acc_raw[:, resp] - res.acc_raw[:, resp] @ N, atol=1e-12 * np.abs(res.acc_raw).max())
    assert np.allclose(np.eye(resp.size) - N, svd_projector(res.acc_raw[:, resp])[0], atol=1e-12)
    export_transient(res, tmp_path)
    z = np.load(tmp_path / "transient_results.npz")
    assert not {"acc_rel", "disp_rel_mm", "acc_elastic", "disp_elastic_mm", "rigid_R"} & set(z.files)
    assert str(z["reference_role"]) == "reference"
    head = (tmp_path / "transient_events.csv").read_text(encoding="utf-8").splitlines()[0]
    assert "elastic" not in head and "rel" not in head
    data = _viewer_data(build_transient_viewer(res, tmp_path / "v.html"))
    assert data["meta"]["control"] == -1 and "tableAcc" not in data and data["rigidProjector"] == []


# ---------- events ----------


def test_find_events_largest_first_and_spaced():
    v = np.array([0, 1, 0, 5, 0, 0, 4, 4, 0, 3, 0, 0], dtype=float)
    assert find_events(v, 10, 1) == [3, 6, 9, 1]  # a plateau counts once, at its start
    assert find_events(v, 2, 1) == [3, 6]
    assert find_events(v, 10, 3) == [3, 6, 9, 0][:3]  # 1 is within 3 samples of 3
    assert find_events(v, 0, 1) == [] and find_events(np.zeros(5), 3, 1) == []
    assert find_events(np.array([2.0, 1.0]), 3, 1) == []


def test_window_sets_the_time_axis_and_keeps_the_events(shock):
    test = load_test(shock[0])
    full = run_transient(test, highpass_hz=10.0)
    win = run_transient(test, start_s=0.05, end_s=0.6, highpass_hz=10.0)
    assert win.t[0] == pytest.approx(0.05) and win.t.size == int(round(0.55 * test.fs))
    assert win.window_s == pytest.approx((0.05, 0.6))
    assert abs(win.events[0].t - full.events[0].t) <= 1 / test.fs


# ---------- validation ----------


def test_window_shorter_than_two_high_pass_periods_warns(shock, recwarn):
    test = load_test(shock[0])
    run_transient(test, highpass_hz=5.0)  # 1 s >= 2/5 s: no warning
    assert not [w for w in recwarn if "2/hp" in str(w.message)]
    with pytest.warns(UserWarning, match=r"shorter than 2/hp = 0.4 s"):
        run_transient(test, start_s=0.08, end_s=0.2, highpass_hz=5.0)


def test_cli_prints_the_short_window_warning_in_one_line(shock, tmp_path, capsys):
    main(["transient", str(shock[0]), "--out", str(tmp_path / "o"), "--start-s", "0.08", "--end-s", "0.2"])
    assert re.search(r"^ods: warning: The window \(0\.1\d* s\) is shorter than 2/hp = 0\.4 s", capsys.readouterr().err, re.M)
    with pytest.raises(SystemExit, match="max-points must be >= 2"):
        main(["transient", str(shock[0]), "--out", str(tmp_path / "p"), "--max-points", "1"])
    assert not (tmp_path / "p").exists()  # refused before anything is written


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        (dict(highpass_hz=0.0), "highpass_hz must be"),
        (dict(highpass_hz=3000.0), "highpass_hz must be"),
        (dict(highpass_hz=float("nan")), "highpass_hz must be"),
        (dict(highpass_hz=10.0, lowpass_hz=5.0), "lowpass_hz must lie"),
        (dict(lowpass_hz=2560.0), "lowpass_hz must lie"),
        (dict(start_s=0.5, end_s=0.5), "Window must"),
        (dict(start_s=-0.1), "Window must"),
        (dict(end_s=2.0), "Window must"),
        (dict(start_s=0.5, end_s=0.51, highpass_hz=200.0), "at least 64"),
        (dict(baseline_s=-1.0), "baseline_s must"),
        (dict(baseline_s=5.0), "baseline_s must"),
        (dict(n_events=-1), "n_events must"),
        (dict(min_spacing_s=-0.1), "min_spacing_s must"),
    ],
)
def test_bad_options_are_rejected(shock, kwargs, message):
    with pytest.raises(ValueError, match=message):
        run_transient(load_test(shock[0]), **kwargs)


def test_constant_control_and_perpendicular_control_are_rejected(shock):
    test = load_test(shock[0])
    data = test.data.copy()
    data[:, test.control] = 0.0
    with pytest.raises(ValueError, match="is constant"):
        run_transient(dataclasses.replace(test, data=data))
    dirs = test.channel_dirs.copy()
    dirs[test.control] = [1.0, 0.0, 0.0]
    with pytest.raises(ValueError, match="deg from the excitation"):
        run_transient(dataclasses.replace(test, channel_dirs=dirs))


def test_too_large_a_window_is_refused_before_allocating(shock, monkeypatch):
    monkeypatch.setattr(transient, "MAX_TIME_DATA_BYTES", 1000)
    with pytest.raises(ValueError, match="choose a shorter window"):
        run_transient(load_test(shock[0]))


def test_window_memory_estimate_matches_matlab_at_the_limit():
    """The same values as MATLAB's testTransientMemoryEstimate, so both accept the same windows (#41)."""
    limit = 8 * 2**30
    assert transient_memory_bytes(1000, 3) == 489216  # small window: the filtering stage dominates
    assert transient_memory_bytes(100000, 64) == 614400000  # 12 (N, nch) float64 arrays
    assert transient_memory_bytes(1398101, 64) <= limit < transient_memory_bytes(1398102, 64)
    # Two channels: the FFT padding doubles from 2^25 to 2^26 points one sample past 2^24.
    assert transient_memory_bytes(2**24, 2) <= limit < transient_memory_bytes(2**24 + 1, 2)
    for bad in ((0, 3), (1000, 2.5), (-5, 3), (True, 3)):
        with pytest.raises(ValueError, match="positive integer"):
            transient_memory_bytes(*bad)


def test_run_transient_uses_the_memory_estimate(shock, monkeypatch):
    test = load_test(shock[0])
    need = transient_memory_bytes(*test.data.shape)
    monkeypatch.setattr(transient, "MAX_TIME_DATA_BYTES", need)
    run_transient(test)  # exactly at the limit: accepted
    monkeypatch.setattr(transient, "MAX_TIME_DATA_BYTES", need - 1)
    with pytest.raises(ValueError, match="choose a shorter window"):
        run_transient(test)


def _channel_subset(test, n_responses: int, field: bool):
    """The test with its first control and first n_responses responses; field: without the control role."""
    cols = np.concatenate([test.controls[:1], test.responses[:n_responses]])
    sub = dataclasses.replace(test, data=np.ascontiguousarray(test.data[:, cols]), channel_names=[test.channel_names[c] for c in cols],
                              channel_nodes=test.channel_nodes[cols], channel_dirs=test.channel_dirs[cols], control=0, controls=np.array([0]))
    if field:
        sub = dataclasses.replace(sub, control=None, controls=None, excitation_axis=None, reference=0)
    return sub


@pytest.mark.parametrize("field", [False, True], ids=["control", "field"])
@pytest.mark.parametrize("n_responses", [1, 27])
@pytest.mark.parametrize("n_samples", [4096, 4097], ids=["nfft=2N", "nfft=4N"])
def test_run_transient_peak_memory_is_within_the_estimate(shock, field, n_responses, n_samples):
    """Peak of the array allocations tracemalloc sees (numpy reports its arrays to it; FFT and BLAS scratch
    space is not counted) <= transient_memory_bytes. The estimate itself was fitted to peak RSS too."""
    import tracemalloc

    test = _channel_subset(load_test(shock[0]), n_responses, field)
    fs = test.fs
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = run_transient(test, start_s=0.0, end_s=n_samples / fs, highpass_hz=10.0)
        peak = tracemalloc.get_traced_memory()[1] - base
    finally:
        tracemalloc.stop()
    assert res.t.size == n_samples
    need = transient_memory_bytes(n_samples, test.data.shape[1])
    record_window = n_samples * test.data.shape[1] * 8
    assert peak <= need, f"peak {peak / record_window:.1f} x the window, estimate {need / record_window:.1f} x"


# ---------- export ----------


def test_export_writes_every_view_and_safe_csv(shock, tmp_path):
    test = load_test(shock[0])
    names = list(test.channel_names)
    names[1] = '=HYPERLINK("x"),1'
    res = run_transient(dataclasses.replace(test, channel_names=names), n_events=3)
    paths = export_transient(res, tmp_path, max_points=1000)
    assert {p.name for p in paths} == {"transient_results.npz", "transient_events.csv", "transient_time_histories.csv"}
    z = np.load(tmp_path / "transient_results.npz")
    expected_keys = {"t", "acc", "disp_mm", "acc_rel", "disp_rel_mm", "acc_elastic", "disp_elastic_mm", "rigid_projector", "table_acc", "event_t"}
    assert expected_keys <= set(z.files)
    assert np.array_equal(z["disp_elastic_mm"], res.disp_elastic_mm) and float(z["highpass_hz"]) == res.highpass_hz and np.isnan(z["lowpass_hz"])
    rows = (tmp_path / "transient_events.csv").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1 + 3 * test.responses.size
    assert rows[0].split(",")[-1] == "disp_elastic_mm"
    assert any(r.split(",")[0] == "1" and "\"'=HYPERLINK(\"\"x\"\"),1\"" in r for r in rows)  # quoted and defused
    hist = np.loadtxt(tmp_path / "transient_time_histories.csv", delimiter=",", skiprows=1)
    assert hist.shape[0] <= 1000 + 3 and hist.shape[1] == 1 + test.responses.size
    assert all(np.min(np.abs(hist[:, 0] - et)) < 1e-8 for et in z["event_t"])  # event samples are kept


# ---------- viewer ----------


def _viewer_data(path: Path) -> dict:
    html = path.read_text(encoding="utf-8")
    block = re.search(r'<script id="ods-data" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert not re.search(r"[<>&]", block)
    return json.loads(block)


def test_viewer_embeds_decimated_data_with_the_events(shock, tmp_path):
    test = load_test(shock[0])
    res = run_transient(test)
    data = _viewer_data(build_transient_viewer(res, tmp_path / "v.html", title="<i>t</i>", max_points=500))
    assert data["meta"]["title"] == "<i>t</i>" and data["meta"]["step"] == int(np.ceil(res.t.size / 500))
    assert len(data["t"]) <= 500 + len(res.events_svd) + len(res.events_raw)
    assert data["meta"]["svd"] is True and data["meta"]["svdRank"] == res.svd_rank and data["meta"]["svdNDirections"] == res.svd_n_directions
    N = np.array(data["svdNoise"])
    for events, key, svd in ((res.events_svd, "events", True), (res.events_raw, "eventsRaw", False)):
        assert len(data[key]) == len(events)
        for e, ev in zip(events, data[key]):
            assert data["t"][ev["sample"]] == pytest.approx(e.t, abs=1e-9)
            # What the page computes: the raw arrays are embedded, then rel, el and (on) el - el N.
            rel = np.array(data["disp"])[res.test.responses, ev["sample"]] - np.array(data["tableDisp"])[ev["sample"]] * (
                res.test.channel_dirs[res.test.responses] @ res.test.excitation_axis
            )
            el = np.array(data["rigidProjector"]) @ rel
            if svd:
                el = el - N @ el
            assert np.linalg.norm(el) == pytest.approx(e.norm_mm, rel=1e-3)
    idx = np.rint((np.array(data["t"]) - res.t[0]) * test.fs).astype(int)  # the embedded samples
    assert np.allclose(np.array(data["disp"]).T, res.disp_raw_mm[idx], rtol=1e-6, atol=1e-6 * np.abs(res.disp_raw_mm).max())
    assert len(data["acc"]) == len(test.channel_names) and data["meta"]["control"] == test.control
    off = _viewer_data(build_transient_viewer(run_transient(test, svd=False), tmp_path / "off.html", max_points=500))
    assert off["meta"]["svd"] is False and off["svdNoise"] == data["svdNoise"] and off["eventsRaw"] == data["eventsRaw"]
    assert off["disp"] == data["disp"]  # the same raw data either way: only the opening state differs


def test_transient_viewer_csp_allows_only_its_own_script():
    template = TEMPLATE.read_bytes()
    assert b"\r" not in template
    html = template.decode("utf-8")
    declared = re.search(r"script-src 'sha256-([A-Za-z0-9+/=]+)'", html).group(1)
    script = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
    actual = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()
    assert declared == actual, f"script changed: set script-src 'sha256-{actual}' in both transient viewer templates"


def test_matlab_transient_viewer_template_matches_python():
    copy = ROOT / "matlab" / "toolbox" / "resources" / "transient_viewer_template.html"
    if not copy.exists():
        pytest.skip("MATLAB folder not present (e.g. an installed package)")
    assert copy.read_bytes() == TEMPLATE.read_bytes()


# ---------- SVD noise removal ----------


def _low_rank(n: int = 2000, nc: int = 30, rank: int = 4, noise: float = 0.01, seed: int = 0):
    rng = np.random.default_rng(seed)
    basis = np.linalg.qr(rng.standard_normal((nc, rank)))[0]
    x = rng.standard_normal((n, rank)) * np.array([10.0, 6.0, 3.0, 1.5][:rank]) @ basis.T
    return x + noise * rng.standard_normal((n, nc)), basis


def test_gavish_donoho_omega_matches_the_paper():
    # The paper's values: 4/sqrt(3) * ... -> about 2.858 for a square matrix, 1.43 in the thin limit
    assert gavish_donoho_omega(1.0) == pytest.approx(2.858, abs=0.005)
    assert gavish_donoho_omega(0.0) == pytest.approx(1.43)
    assert gavish_donoho_omega(0.5) < gavish_donoho_omega(1.0)


def test_svd_projector_finds_the_signal_subspace():
    x, basis = _low_rank()
    P, s, dirs, rank, rank_auto = svd_projector(x)
    assert (dirs, rank, rank_auto) == (30, 4, 4)
    assert np.all(np.diff(s) <= 0) and s.size == 30
    assert np.allclose(P, P.T) and np.allclose(P @ P, P, atol=1e-12)
    assert np.allclose(P @ basis, basis, atol=1e-3)  # the signal directions are kept
    assert np.allclose(svd_projector(-x)[0], P, atol=1e-12)  # singular-vector signs do not matter
    P2, _, _, r2, ra2 = svd_projector(x, svd_rank=2)
    assert (r2, ra2) == (2, 4) and np.trace(P2) == pytest.approx(2.0)
    # Taking the Gram product of the whole array and then the columns is the same as slicing first
    wide = np.hstack([np.ones((x.shape[0], 1)), x])
    Pc, sc, *_ = svd_projector(wide, columns=np.arange(1, 31))
    assert np.allclose(Pc, P, atol=1e-12) and np.allclose(sc, s)
    # and the singular values match a full SVD to well within the Gram method's resolution
    assert np.allclose(s, np.linalg.svd(x, compute_uv=False), rtol=1e-8)


def test_svd_projector_ignores_null_directions_and_zero_data():
    x, _ = _low_rank()
    R = np.eye(30)
    R[:6, :6] = 0.0  # as rigid-body removal: six directions are exactly null
    P, s, dirs, rank, _ = svd_projector(x @ R)
    assert dirs == 24 and rank >= 1 and np.allclose(R @ P, P, atol=1e-12)
    P0, s0, d0, r0, ra0 = svd_projector(np.zeros((100, 5)))
    assert (d0, r0, ra0) == (0, 0, 0) and not P0.any() and not s0.any()


@pytest.mark.parametrize("rank", [0, 31, True, 2.0, -1])
def test_svd_projector_rejects_bad_ranks(rank):
    with pytest.raises(ValueError, match="svd_rank must be an integer from 1 to 30"):
        svd_projector(_low_rank()[0], svd_rank=rank)


def test_svd_projector_rejects_bad_shapes():
    with pytest.raises(ValueError, match="at least one channel"):
        svd_projector(np.zeros((10, 0)))
    with pytest.raises(ValueError, match="at least one channel"):
        svd_projector(np.zeros(10))
    with pytest.raises(ValueError, match="at least one channel"):
        svd_projector(np.zeros((10, 3)), columns=np.array([], dtype=int))


def test_svd_restores_the_event_shapes_at_a_low_high_pass(shock, record_metric):
    """At a 2 Hz high-pass integrated sensor noise spoils the elastic shapes (MAC ~0.7); the SVD restores them."""
    d, sim = shock
    test = load_test(d)
    resp = test.responses
    raw, res = run_transient(test, highpass_hz=2.0, svd=False), run_transient(test, highpass_hz=2.0)
    el = sim["shock"]["disp_rel_mm"] @ res.rigid_projector.T
    worst_raw = min(mac(raw.disp_elastic_mm[e.sample_index, resp], el[e.sample_index]) for e in raw.events[:3])
    worst = min(mac(res.disp_elastic_mm[e.sample_index, resp], el[e.sample_index]) for e in res.events[:3])
    record_metric("box_shock_event_mac_elastic_min_hp2_svd", worst, 0.99, op=">")
    assert worst_raw < 0.9 and worst >= 0.99
    err_raw = np.sqrt(np.mean((raw.disp_elastic_mm[:, resp] - el) ** 2))
    err = np.sqrt(np.mean((res.disp_elastic_mm[:, resp] - el) ** 2))
    assert err < 0.5 * err_raw  # rms error over the whole window at least halved
    true_peak = int(np.argmax(np.linalg.norm(el, axis=1)))
    assert abs(res.events[0].sample_index - true_peak) <= 1


def test_svd_leaves_noise_free_data_unchanged(shock_clean):
    """Without noise the SVD changes the result by < 0.2 % of peak (it keeps 9 of 21 directions)."""
    test = load_test(shock_clean[0])
    with pytest.warns(UserWarning, match="shorter than 2/hp"):  # a negligible high-pass, on purpose
        raw, res = run_transient(test, highpass_hz=0.1, svd=False), run_transient(test, highpass_hz=0.1)
    assert 1 <= res.svd_rank < res.svd_n_directions == test.responses.size - 6
    for a, b in ((res.disp_elastic_mm, raw.disp_elastic_mm), (res.disp_rel_mm, raw.disp_rel_mm), (res.acc_elastic, raw.acc_elastic)):
        assert np.max(np.abs(a - b)) < 2e-3 * np.max(np.abs(b))


def test_svd_off_keeps_the_raw_arrays_and_the_same_noise_matrix(shock):
    test = load_test(shock[0])
    on, off = run_transient(test), run_transient(test, svd=False)
    assert on.svd_applied and not off.svd_applied and off.acc_raw is None and off.disp_raw_mm is None
    assert np.array_equal(off.acc, on.acc_raw) and np.array_equal(off.disp_mm, on.disp_raw_mm)
    assert np.array_equal(off.svd_noise, on.svd_noise) and off.svd_rank == on.svd_rank
    assert off.events == off.events_raw == on.events_raw and on.events == on.events_svd == off.events_svd


def test_one_noise_matrix_cleans_every_view(shock):
    """R - P removes the same elastic noise from the absolute, relative and elastic views; the
    rigid and table motion and the control channels are untouched."""
    test = load_test(shock[0])
    on, off = run_transient(test), run_transient(test, svd=False)
    resp, N, R = test.responses, on.svd_noise, on.rigid_projector
    assert np.allclose(N, N.T) and np.allclose(N @ N, N, atol=1e-10) and np.allclose(R @ N, N, atol=1e-10)
    rigid = test.channel_dirs[resp] @ test.excitation_axis
    assert np.max(np.abs(N @ rigid)) < 1e-10 * np.linalg.norm(rigid)  # the table's translation is not noise
    for a_on, a_off in ((on.acc, off.acc), (on.disp_mm, off.disp_mm), (on.acc_rel, off.acc_rel),
                        (on.disp_rel_mm, off.disp_rel_mm), (on.acc_elastic, off.acc_elastic), (on.disp_elastic_mm, off.disp_elastic_mm)):
        scale = np.abs(a_off).max()
        assert np.allclose(a_on[:, resp], a_off[:, resp] - a_off[:, resp] @ N, atol=1e-12 * scale)
        assert np.array_equal(a_on[:, test.controls], a_off[:, test.controls])
    # same table motion removed (relative to the table displacement, ~16 mm here: a fixed 1e-12 mm
    # was within 25 % of plain rounding and failed on other BLAS builds in CI)
    assert np.allclose(on.disp_mm - on.disp_rel_mm, off.disp_mm - off.disp_rel_mm, atol=1e-12 * np.abs(off.disp_mm).max())
    assert np.array_equal(on.table_disp_mm, off.table_disp_mm)
    # the elastic view is the relative view projected on P
    P = R - N
    assert np.allclose(on.disp_elastic_mm[:, resp], off.disp_rel_mm[:, resp] @ P, atol=1e-12 * np.abs(off.disp_rel_mm).max())


def test_svd_rank_override(shock):
    test = load_test(shock[0])
    res = run_transient(test, svd_rank=6)
    assert res.svd_rank == 6 and res.svd_rank_auto != 6
    assert np.trace(res.rigid_projector - res.svd_noise) == pytest.approx(6.0)
    with pytest.raises(ValueError, match="svd_rank must be an integer from 1 to 21"):
        run_transient(test, svd_rank=22)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [(dict(svd="yes"), "svd must be True or False"), (dict(svd_rank=0), "svd_rank must be a positive"),
     (dict(svd_rank=2.5), "svd_rank must be a positive"), (dict(svd_rank=True), "svd_rank must be a positive")],
)
def test_bad_svd_options_are_rejected(shock, kwargs, message):
    with pytest.raises(ValueError, match=message):
        run_transient(load_test(shock[0]), **kwargs)


def _few_channels(test, n_resp: int):
    """The box test with the control and only the first ``n_resp`` response channels."""
    keep = [test.control] + [int(c) for c in test.responses[:n_resp]]
    names = [test.channel_names[i] for i in keep]
    return dataclasses.replace(
        test, data=test.data[:, keep], channel_names=names, channel_nodes=test.channel_nodes[keep],
        channel_dirs=test.channel_dirs[keep], control=0, reference=0, controls=np.array([0]),
    )


def test_few_channel_directions_warn_unless_the_rank_is_set(shock):
    test = _few_channels(load_test(shock[0]), 12)
    with pytest.warns(UserWarning, match=r"Only \d+ independent channel directions"):
        res = run_transient(test)
    assert 0 < res.svd_n_directions < SVD_MIN_DIRECTIONS
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        run_transient(test, svd_rank=2)
        run_transient(test, svd=False, svd_rank=2)


def test_svd_leaves_data_with_no_structure_unchanged(tmp_path):
    """A shock too weak to stand above the sensor noise: rank 0 would wipe out the elastic
    view and pick events from rounding residue, so the SVD warns and keeps every direction."""
    model = build_box_model()
    write_test(tmp_path / "weak", model, simulate_shock(model, peak_g=0.01))
    test = load_test(tmp_path / "weak")
    with pytest.warns(UserWarning, match="No channel direction stands above the noise"):
        res = run_transient(test)
    raw = run_transient(test, svd=False)
    assert res.svd_rank_auto == 0 and res.svd_rank == res.svd_n_directions and not res.svd_noise.any()
    assert np.array_equal(res.disp_elastic_mm, raw.disp_elastic_mm) and res.events == raw.events
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert run_transient(test, svd_rank=2).svd_rank == 2  # an explicit rank is used as given


def test_cli_reports_when_the_svd_finds_nothing(tmp_path, capsys):
    model = build_box_model()
    write_test(tmp_path / "weak", model, simulate_shock(model, peak_g=0.01))
    for extra, state in (([], "none"), (["--no-svd"], "off")):
        main(["transient", str(tmp_path / "weak"), "--out", str(tmp_path / "o"), *extra])
        out = capsys.readouterr().out
        assert f"SVD noise removal: {state} (no direction stands above the noise; the data are unchanged either way)" in out


def test_hand_built_results_without_svd_fields_export_and_view(shock, tmp_path):
    res = dataclasses.replace(run_transient(load_test(shock[0]), svd=False), svd_noise=None, svd_singular_values=None,
                              events_raw=None, events_svd=None, svd_rank=0, svd_n_directions=0)
    export_transient(res, tmp_path)
    z = np.load(tmp_path / "transient_results.npz")  # loads without allow_pickle
    assert not {"svd", "svd_s", "svd_noise"} & set(z.files)
    data = _viewer_data(build_transient_viewer(res, tmp_path / "v.html"))
    assert data["svdNoise"] == [] and data["eventsRaw"] == data["events"]  # the page disables its switch


def test_export_records_the_svd(shock, tmp_path):
    test = load_test(shock[0])
    res = run_transient(test, n_events=2)
    export_transient(res, tmp_path / "on")
    z = np.load(tmp_path / "on" / "transient_results.npz")
    assert bool(z["svd_applied"]) and int(z["svd_rank"]) == res.svd_rank and int(z["svd_n_directions"]) == res.svd_n_directions
    assert int(z["svd_rank_auto"]) == res.svd_rank_auto and np.array_equal(z["svd_singular_values"], res.svd_singular_values)
    assert np.array_equal(z["svd_noise"], res.svd_noise) and np.array_equal(z["disp_elastic_mm"], res.disp_elastic_mm)
    off = run_transient(test, n_events=2, svd=False)
    export_transient(off, tmp_path / "off")
    z = np.load(tmp_path / "off" / "transient_results.npz")
    assert not bool(z["svd_applied"]) and np.array_equal(z["disp_elastic_mm"], off.disp_elastic_mm)
    # the time-history CSV keeps the samples of both event sets, as the viewer does
    hist = np.loadtxt(tmp_path / "off" / "transient_time_histories.csv", delimiter=",", skiprows=1)
    for e in off.events_svd + off.events_raw:
        assert np.min(np.abs(hist[:, 0] - e.t)) < 1e-8


def test_cli_svd_options(shock, tmp_path, capsys):
    main(["transient", str(shock[0]), "--out", str(tmp_path / "a"), "--highpass-hz", "2"])
    out = capsys.readouterr().out
    assert re.search(r"^SVD noise removal: rank \d+ of 21 \(auto\)$", out, re.M)
    main(["transient", str(shock[0]), "--out", str(tmp_path / "b"), "--highpass-hz", "2", "--no-svd"])
    out = capsys.readouterr().out
    assert re.search(r"^SVD noise removal: off \(rank \d+ of 21 in the viewer's switch\)$", out, re.M)
    assert not bool(np.load(tmp_path / "b" / "transient_results.npz")["svd_applied"])
    main(["transient", str(shock[0]), "--out", str(tmp_path / "c"), "--svd-rank", "5"])
    assert re.search(r"^SVD noise removal: rank 5 of 21 \(set by --svd-rank; auto \d+\)$", capsys.readouterr().out, re.M)
    with pytest.raises(SystemExit, match=r"ods: error: svd_rank must be an integer from 1 to 21"):
        main(["transient", str(shock[0]), "--out", str(tmp_path / "d"), "--svd-rank", "40"])
    with pytest.raises(SystemExit, match=r"ods: error: svd_rank must be a positive"):
        main(["transient", str(shock[0]), "--out", str(tmp_path / "e"), "--svd-rank", "0"])


# ---------- command line ----------


def test_cli_synth_shock_and_transient(tmp_path, capsys):
    d, out = tmp_path / "s", tmp_path / "o"
    main(["synth", "--shock", "--out", str(d), "--fs", "4096", "--duration-s", "0.5", "--pulse-ms", "6", "--peak-g", "50"])
    assert "6 ms 50 g half-sine" in capsys.readouterr().out
    assert {"disp_rel_mm", "u_rel"} <= set(np.load(d / "truth.npz").files)
    main(["transient", str(d), "--out", str(out), "--highpass-hz", "10", "--n-events", "3", "--max-points", "800", "--title", "cli shock"])
    text = capsys.readouterr().out
    assert "3 events (elastic displacement)" in text and "high-pass 10 Hz" in text and "MAC el" in text
    assert {p.name for p in out.iterdir()} == {"transient_results.npz", "transient_events.csv", "transient_time_histories.csv", "ods_transient_viewer.html"}
    assert "cli shock" in (out / "ods_transient_viewer.html").read_text(encoding="utf-8")


def test_cli_transient_reports_bad_options_in_one_line(shock, tmp_path):
    with pytest.raises(SystemExit, match=r"ods: error: highpass_hz must be"):
        main(["transient", str(shock[0]), "--out", str(tmp_path / "o"), "--highpass-hz", "0"])


def test_cli_transient_on_a_random_vibration_test_skips_the_truth_comparison(tmp_path, capsys):
    d = tmp_path / "r"
    main(["synth", "--out", str(d), "--fs", "1024", "--duration-s", "2"])
    capsys.readouterr()
    main(["transient", str(d), "--out", str(tmp_path / "o")])
    assert "MAC el" not in capsys.readouterr().out  # random truth has no time history to compare
