# Changelog

## Unreleased

- CI: the real-MATLAB job (`MATLAB tests (MATLAB, ubuntu-latest)`) is now blocking and a required check on `main`, so a change cannot merge unless the MATLAB suite, which checks MATLAB against the Python results on the shared cases, passes on real MATLAB. The Octave job stays as a rough check; GNU Octave is not a target platform.
- Docs: a systems-engineering baseline in `docs/se/`: stakeholder needs, a concept of operations, a decision log, and requirements at two levels (41 system requirements `SYS-nn` and their detailed requirements `DSR-<area>-<nn>`, each with its verification and status), with a gap report. `docs/se/requirements.md` is now the verification matrix of record; the `docs/sqa.md` table of R1–R19 is frozen as a historical mapping to the new system requirements, and R18 now states the SDOF limit the test uses (1 % at hp = 0.1 Hz, 1.5 % at hp = 1 Hz). A new test, `python/tests/test_requirements_doc.py`, checks on every CI run that the requirements document stays consistent (IDs, parent links, need coverage, status roll-ups and counts, cited tests). No change to the tool.
- Issue #35 (readable names), step 1: the approved rename list is in `docs/se/rename-inventory.md`, with the maintainer's decisions D-23 to D-37 in `docs/se/decisions.md` (and a candidate need, N-C2, for showing displacement in other units). New tests (`python/tests/test_public_names.py`, MATLAB `testPublicNames`) pin today's public names (NPZ/MAT keys, CSV headers, command-line options, result fields, documented signatures), so each rename is a deliberate, visible change. No name changes yet; the renames ship together in 0.7.0.
- Command line: every option of `ods synth`, `ods run` and `ods transient` and the test-folder argument now has help text, with its unit and default (`--out`, `--axis`, `--fs`, `--seed`, `--fmin`, `--fmax`, `--min-coh`, `--title` and the test folder had none). No option changes.
- Issue #35, step 3: local variables and private helpers in the Python package renamed to say what they hold and, where it has one, their unit (for example `a` → `args`, `sp` → `spectra`, `s` → `control_scale`, `i0`/`i1` → `start_sample`/`end_sample`, `_clean` → `_apply_svd_cleaning`). No public name changes; every output file is byte-identical to before.
- Issue #35, step 3b: Python functions and arguments that are not part of the documented interface renamed to match MATLAB and to carry units: `freq_filter` → `transient_filter`, `integrate_and_filter` → `filter_and_integrate`, `display_indices` → `transient_display_indices`, `synth.Model` → `BoxModel`; arguments `compute_spectra(control)` → `reference`, `relative_transmissibility(dirs, excitation, scale)` → `channel_dirs, excitation_axis, table_scale`, `rigid_body_projector(dirs)` → `channel_dirs`, `accel_to_displacement(A)` and the filter's `x` → `accel`, filter `hp`/`lp` → `highpass_hz`/`lowpass_hz`, `find_peaks(power)` → `channel_power`, `find_events(norm, min_sep)` → `norm_mm, min_spacing_samples`, `svd_projector(rank)` → `svd_rank` (outputs documented as `singular_values`, `n_directions`), `half_sine(start, width, peak)` → `start_s, width_s, peak_g`. These are internal (D-23), so the old names are not kept; a script that imported them must use the new ones. Outputs are byte-identical to before.
- Issue #35, step 4: local variables, private helpers and positional arguments in the MATLAB toolbox renamed to say what they hold and, where it has one, their unit, matching the Python names. Names that hid a MATLAB or Octave built-in are renamed (D-32; loop indices `i`, `j` kept, D-33, and `order`, a Control System Toolbox function, kept to match Python): `rank` → `svdRank`/`rankUsed`, `beta` → `aspectRatio`, `title` → `viewerTitle`, `path` → `filePath`, `text` → `dirText`, `line` → `csvLine`, `lines` → `textLines`, `power` → `channelPower`, `mode` → `viewMode`, `events` → `eventList` (and the local function `events` → `pickEvents`), `table` → `tableScale`, `full` → `twoSided`, `info` → `varInfo`, `peaks` → `peakList`, `pad` → `axisMargin`, `head` → `historyHeader`, `distance` → `minDistanceBins`, and `disp`'s near-namesake `dsp` → `dispMm`. Other examples: `svdClean` → `applySvdCleaning`, `t` (the test struct) → `test`, `sp` → `spectra`, `nBase` → `nBaselineSamples`, `minSep` → `minSpacingSamples`, `freq` → `freqHz`, `qty`/`rate` → `quantity`/`playbackRate`, `k` → `binIndex`, the JSON helpers `num`/`arr`/`mat`/`jstr`/`jbool` → `jsonNumber`/`jsonArray`/`jsonMatrix`/`jsonString`/`jsonBool`. Function help names the new arguments. Callers pass these arguments by position, so no call changes; the only visible difference is that two error messages now say `viewMode` (and `quantity`) instead of `mode` (and `qty`). Struct fields, name-value options and function names are unchanged (later steps). Every output of `ods.process` and `ods.runTransient`/`ods.exportTransient` on the shared cases is identical to before.
- Issue #35, step 5a: the data the writers embed in the two HTML viewers uses readable keys, with units where they have one (internal, D-31): `ch` → `channels`, `resp` → `responses`, `proj` → `projectors` (`idx` → `channelIdx`), `scale` → `tableScale`, `rigidR` → `rigidProjector`, `svdN` → `svdNoise`; peaks `i`, `db` → `bin`, `indicatorDb`; events `i`, `norm`, `ch` → `sample`, `normMm`, `channel`; `meta` keys in camelCase (`nAvg`, `toSi`, `bandHz`, `controlScheme`, `inputRms` (was `grms`), `highpassHz`, `lowpassHz`, `baselineS`, `windowS`, `minSpacingS`, `eventView`, `nSamples`, `svdRank`, `svdNDirections`). Python, MATLAB and both templates change together; the demo pages in `docs/demo/` are rebuilt and carry the same data under the new keys. A page saved by an older version keeps working (it carries its own script). No output file, NPZ/MAT key or CSV column changes. A new test (DSR-OUT-17) runs each kind of page through every view under a harness that records any read of a data key the page does not hold.
- Issue #35, step 5b: the JavaScript in both viewer templates uses readable names (internal): the page data `D` → `data`, the view state `S` → `state` (`S.k` → `state.bin` in the spectral viewer and `state.sample` in the transient one, `S.selCh` → `state.selectedChannel`), `NF`/`NT`/`NCH` → `N_BINS`/`N_SAMPLES`/`N_CHANNELS`, `REF` → `REF_CHANNEL`, `CTRLS` → `CONTROL_CHANNELS`, `resp` → `responseChannels`, `m` (the page metadata) → `pageMeta`, `SCALE`/`tableAt` → `TABLE_SCALE`/`tableScaleAt`, `SVD_N` → `SVD_NOISE`, `cv3` → `canvas3d`, `ext` → `modelExtent`, `obs` → `nonRefChannels`, `chanT`/`chanDb` → `channelT`/`channelDb`, `kLo`/`fLo`/`fHi` → `plotFirstBin`/`plotStartHz`/`plotEndHz`, `tLo`/`tHi` → `plotStartS`/`plotEndS`, `xOf`/`fOfX`/`kOfF` → `hzToX`/`xToHz`/`hzToBin` (spectral) and `xOf`/`tOfX`/`kOfT` → `timeToX`/`xToTime`/`timeToSample` (transient), `specY`/`cohY`/`histY` → `specToY`/`cohToY`/`histToY`, `shapeK` → `shapeBin`, `typed` → `bindViewInput`, `stem` → `viewFileStem`, `head` → `captionHead`. Lines the renames made longer than 150 characters are wrapped. The pages behave as before and the embedded data is unchanged; the demo pages are rebuilt. Short locals inside functions (`cv`, `tw`, `sr`, ...) keep their names for now. The DSR-OUT-17 test now also records a read of a view-state member the state does not hold.

## 0.6.0

- Both HTML viewers have **Az / El / Zoom** fields next to the view presets. Type an azimuth or elevation (degrees) or a zoom (%) and press Enter for an exact view. Elevation goes all the way round, by typing or dragging (e.g. Az −35, El 158 is Iso with Z pointing down). The fields follow the presets, dragging and the wheel, and the captions of the 3D-view PNG, the page PNG and the GIF record the angles (`az -35°, el 22°`). The MATLAB-built viewers have them too.

## 0.5.0

Adds SVD noise removal to the time-domain ODS. It is **on by default**, so `ods transient` / `ods.runTransient` results change.

- A truncated SVD of the elastic acceleration (absolute for field data) keeps the dominant spatial directions and removes the elastic part outside them from every view. The rank is chosen automatically (Gavish–Donoho hard threshold); the table and rigid motion are untouched. On the synthetic box at hp = 2 Hz, the worst event MAC goes from 0.78 to 0.998. The cost is about 15–20 % of the filtering time.
- `--no-svd` turns it off, and `--svd-rank N` sets the rank (MATLAB: `svd`, `svdRank`). With fewer than 10 independent channel directions, a warning suggests setting the rank. When no direction stands above the noise (no event in the window), the SVD warns and leaves the data unchanged instead of removing everything.
- The transient viewer has **SVD on / SVD off** buttons. They switch every view and the event list, and the page opens in the state the command used.
- `transient_results.npz` / `.mat` gain `svd`, `svd_rank`, `svd_rank_auto`, `svd_dirs`, `svd_s` and `svd_noise`. The time-history CSV keeps the samples of both event sets.
- New figure `docs/images/transient-svd.svg`, generated by `testdata/generate/make_doc_figures.py` and checked by a test. The `parity-shock` case also checks the SVD; the transient demo is rebuilt.

## 0.4.0

Adds PNG and GIF export to both HTML viewers, and a time-domain demo.

- **PNG** buttons save the 3D view, and the plots (spectral viewer: spectrum and coherence together in one image; transient viewer: the time histories), each with a caption.
- **Save page PNG** saves the 3D view and all plots in one image. Images are at the screen's pixel density.
- **GIF** saves an animated, looping GIF of the 3D shape: one cycle (36 frames) in the spectral viewer; in the transient viewer, the range set in **from** / **to** (one frame per displayed sample, at most 240). The encoder is part of the page: nothing is loaded and the Content-Security-Policy is unchanged.
- MATLAB builds the same viewers, so `ods.process` and `ods.processTransient` pages have the buttons too.
- New demo `docs/demo/ods_transient_viewer.html`: the box under the `ods synth --shock` half-sine.
- SQA requirement R19; JS tests run in Node in CI (`python/tests/test_viewer_js.py`).

## 0.3.0

Adds a time-domain ODS for shock and other transients.

- `ods transient <test_dir>` (MATLAB: `ods.processTransient`) reads the same test folder and shows the deflection at each instant. It gives filtered acceleration, and displacement integrated in the frequency domain with a zero-phase high-pass (`--hp`, default 5 Hz; about ¼ of the lowest mode of interest). The Absolute, Relative and Elastic views are kept (field data: Absolute only), and it reports the instants of largest deflection (`--n-events`). Options: `--t0/--t1` window, `--lp`, `--baseline`, `--min-spacing`, `--max-points`.
- Outputs: `transient_results.npz` / `.mat`, `transient_events.csv`, `transient_time_histories.csv`, and a new standalone viewer `ods_transient_viewer.html` with a time slider and playback.
- A warning when the window is shorter than 2/hp: the high-pass cannot act there, and the displacement would depend on the window length.
- `ods synth --shock` (Python) writes a synthetic half-sine shock test with the true relative displacement in `truth.npz`; `ods transient` compares against it.
- Validated against an independent SDOF half-sine solution and the synthetic box's modal truth (`docs/method.md` §8). New shared case `parity-shock`; `pipeline` field in case specs; SQA requirement R18.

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
