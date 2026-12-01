# Changelog

## 0.2.0

Adds field data (`role=reference`) and several control channels (`control_scheme` average / max).

- Several control channels: mark each `role=control` and set `control_scheme` (`"average"` or `"max"`) in `test.json`, as the vibration controller combined them. One control (`control_reference`, default the first) sets the phase; |T| is scaled per bin to the combined control level, so it reads per g of controlled input. All three views are kept; peaks are picked before the scaling. Single-control results are unchanged. Python and MATLAB; new shared case `parity-box-multi`.
- `ods_results.npz` / `.mat` gain `control_channels`, `control_scheme`, `Gctrl` (combined control ASD) and `ctrl_scale` (s); `asd.csv` gains a `control_<scheme>` column with several controls.
- New loader errors: several controls without `control_scheme`, an unknown scheme, a `control_reference` that is not a control, and control settings on field data.
- MATLAB now also rejects a constant control channel.
- Field data: mark one sensor `role=reference` in `channels.csv` instead of a `control`. Shapes are referenced to that sensor (mm per g at the reference), only the Absolute view is offered (Relative and Elastic are disabled in the viewer and left out of the exports), and peaks are picked from the summed response ASD. Shaker tests with `role=control` are unchanged. Python and MATLAB; new shared case `parity-box-field`.
- `ods_results.npz` / `.mat` gain `reference_role` (`control` or `reference`) and `reference_channel`.
- New loader errors: both a control and a reference, more than one reference, or `excitation_axis` set without a control.

## 0.1.0

First tagged release. The MATLAB version does not yet have the Python input checks listed below, so this is 0.x rather than 1.0.

- Transmissibility-based ODS from shaker tests (H1, coherence, absolute / relative / elastic views, peak picking, MPC/MAC), in Python and in MATLAB, with a standalone HTML viewer.
- Checked against the exact solution of a base-driven cantilever beam, and Python against MATLAB on shared cases (`docs/sqa.md`).
- Input folders are treated as untrusted; CSV and viewer output is safe to open.
- Python: bad input now stops with a clear message (the MATLAB version does not check these yet): NaN or infinite samples, channel names that do not match the data columns, a non-positive sample rate or resolution, a constant control channel, a missing test folder. The command line prints a one-line `ods: error:` and exits with code 1 instead of a traceback.
- Two demo viewers in `docs/demo/`: the synthetic box on isolators and the cantilever benchmark. Rebuild them with `testdata/generate/make_demo_viewers.py`.

Known limits: the MATLAB loader lacks the new input checks; not validated against real measured data; `ruff format` is not enforced. See `docs/sqa.md`, section 6.
