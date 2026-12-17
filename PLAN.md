# ODS tool — plan

Goal: transmissibility-based Operating Deflection Shape (ODS) pipeline for shaker
test data, validated on a synthetic test whose true modes are known, with a
standalone HTML animation viewer.

## Phase 1 — Project setup
- uv project (`pyproject.toml`, `.venv`), deps: numpy, scipy; dev: pytest.
- Layout: `src/ods/` package, `tests/`, `data/synthetic/`, `outputs/`. (Initial layout; the repository was later split into `python/`, `matlab/` and `testdata/`, see README.)

## Phase 2 — Synthetic shaker test (`ods.synth`)
- 9-node lumped-mass model of a small box on 4 corner isolators:
  - 8 box corners joined by axial bar springs (edges + face diagonals → elastic box modes, ~1 kHz+).
  - 4 isolators (bushings, kx/ky/kz) from bottom corners to the shaker table → rigid-body modes (~40–120 Hz).
  - Top-panel centre node on soft-in-Z bushings → "panel drum" mode (~350 Hz).
  - Extra mass on one top corner → bounce/pitch/roll couple under Z excitation.
- Relative-coordinate EOM: `M z'' + C z' + K z = -M r a_b`; modal damping (2–4 %).
- Base accel: band-limited random 20–2000 Hz with a *shaped* (non-flat) ASD so we can
  confirm transmissibility removes the profile.
- Responses computed by FFT filtering (steady-state, periodic), + sensor noise.
- Writes the same files a real test would: `time.npz` (or CSV), `geometry.csv`, `lines.csv`.
- Ground truth: natural frequencies + mode shapes from the eigen-solve (`truth.npz`).

## Phase 3 — Processing pipeline
1. `ods.io` — load time data (CSV/NPZ) + geometry (channel, node, x, y, z, direction).
2. `ods.spectra` — Welch ASDs, H1 transmissibility `T = G_bx/G_bb`, coherence (Hann, 50 % overlap).
3. `ods.shapes`
   - Relative motion: `T_rel = T − d·e` (d = sensor direction, e = excitation axis).
     *Note: "T − 1" is only right for sensors parallel to the excitation; cross-axis
     sensors have no base term to subtract.*
   - Displacement: `T_rel · g0 / (−ω²)` → mm per g of input.
   - Peak picking on the channel-norm of `T_rel` (scipy `find_peaks`, prominence).
   - Complexity check per shape: MPC (modal phase collinearity).
   - MAC utility for comparing shapes.
   - Per-node 3×k pseudo-inverse to turn channel values into node vectors (unmeasured DOFs → 0).
4. `ods.export` — `outputs/ods_results.npz` + CSVs (T, coherence, ASDs, peak shapes).
5. `ods.viewer` — standalone HTML (no CDN): spectrum + coherence plots (click to pick f),
   peak list, 3D canvas animation of `Re{shape·e^{jωt}}`, orbit/zoom, ghost undeformed shape.
6. `ods.cli` — `python -m ods synth` / `python -m ods run <data dir>`.

### Change after the trial run
Peak picking on the norm of `T_rel` found only 2 of ~10 resonances. On the isolated box
`T − 1 ≈ −1` above ~80 Hz (the table moving under a still unit), and that floor buries the
elastic modes. Peak picking now uses absolute `T` with a |T|²-weighted coherence gate. An
"elastic" view (6-DOF rigid-body least-squares removal) was added for showing those modes.

## Phase 5 — MATLAB port (branch `feat/matlab-version`)
Constraints: no MATLAB/Octave on the dev machine, so the port is written to be checked
against Python numerically rather than by hand.
- Base MATLAB only (no Signal Processing Toolbox): own Welch/H1 with periodic Hann,
  constant detrend, density scaling, mean averaging — same as `scipy.signal.csd/welch`.
  Own peak finder replicating `scipy.signal.find_peaks` (distance, then prominence).
- Conservative syntax (char/cellstr, no `arguments` blocks, no string arrays) so it also
  runs in GNU Octave.
- Layout: `matlab/+ods/` package (loadTest, computeSpectra, shapes helpers, findPeaks,
  runPipeline, exportResults, buildViewer → reuses `src/ods/viewer_template.html`,
  animateShape native figure, synth), `matlab/run_demo.m`, `matlab/tests/run_tests.m`.
- Time files: MATLAB can't read NPZ, so both versions accept `time.mat`
  (`data`, `channels`, `fs`); Python `ods synth --format mat` writes it.
- Parity: `matlab/tests/make_parity_fixture.py` writes a short synthetic test + Python's
  T/coherence/peaks; `run_tests.m` asserts MATLAB matches to ~1e-9.

## Phase 4 — Verification
- pytest: SDOF analytic transmissibility vs H1 estimate; units/scaling of shapes;
  synthetic end-to-end: ODS peaks within one bin of true fn, MAC(ODS, true mode) > 0.9
  for well-separated modes.
- Small trial (short record) first, then full 60 s run.
- Open the viewer in the browser pane and check it renders/animates.

## Phase 6 — `role=reference` for field (operating) data (branch `feat/reference-role`)
Shaker tests keep `role=control`: H1 against the table accelerometer, all three views. Field data
has no table, so one response channel can be marked `role=reference` instead: it is the phase
reference only, and only the Absolute view exists.
1. Loader (Python `load_test`, MATLAB `loadTest`): exactly one of {one control, one reference};
   none, both, or several of either is an error. `control` becomes optional (None / []), a new
   `reference` is the H1 column (= control in shaker mode). In reference mode the reference is
   a measured DOF, so it stays in `responses`; `excitation_axis` is an error (there is no table).
2. Pipeline: control mode unchanged. Reference mode: H1 vs the reference (no gain rescale),
   `disp` = absolute displacement per unit reference acceleration, no T_rel / T_el / rigid_R.
3. Peaks in reference mode: summed ASD of the non-reference channels (ASD-weighted coherence
   gate). A peak in a ratio to a response channel is not a resonance (an antiresonance of the
   reference shows up as one), so the T-norm is not used there.
4. Export: reference mode leaves out the relative / elastic arrays and columns. Viewer: Relative
   and Elastic disabled, base nodes at rest, ASD spectrum, "reference" labels. New CSP hash.
5. Tests (pytest + Octave), docs (data-format, method, how-to-use, sqa R16, CHANGELOG).
6. Independent reviewer agent; fix findings; re-run both suites.

## Phase 7 — several control channels (branch `feat/multi-control`)
Controllers combine several control ASDs line by line (average or max). Option 1b, chosen by the
user: one control (`control_reference`, default the first) is the H1 phase reference; |T| is
scaled per bin by s = sqrt((G_pp/g_p²)/G_ctrl) to the combined control level.
1. Loader: any number of controls; `control_scheme` required with more than one; optional
   `control_reference`; both rejected for field data. `TestData.control` = phase reference,
   new `controls`, `control_scheme`; `responses` excludes every control.
2. Pipeline: gain check per control; `combine_controls`; T scaled by s; T_rel = T − s·(d·e);
   peaks from the unscaled T (s hides the real 224 Hz mode on the fixture-resonance flank at df 2). One control: s = 1
   and bit-identical results.
3. Export: `control_channels`, `control_scheme`, `Gctrl`, `ctrl_scale`; combined column in asd.csv.
   Viewer: `controls`, `scheme`, `scale` (rel view and base nodes), labels. New CSP hash.
4. MATLAB mirror; shared case `parity-box-multi` (generator `make_multicontrol_fixture.py`).
5. Tests, docs (data-format, method §7, how-to-use, sqa R17, CHANGELOG), reviewer.

## Phase 8 — Issue #35: readable names (rename plan, release 0.7.0)
What is renamed and how old names keep working: [`docs/se/rename-inventory.md`](docs/se/rename-inventory.md)
(§1 rules, §2 settings, §3 result fields, §4 functions; its §6 is the pull-request plan this
section tracks). Decisions D-23 to D-38 are in [`docs/se/decisions.md`](docs/se/decisions.md).
Every step: the Python and MATLAB suites pass with unchanged values, outputs are compared with
`main`, an independent reviewer checks the change, CI (5 checks) passes, then merge.
Old public names keep working through 0.7.x with a warning and go in 0.8.0.

Step (inventory §6 PR) — scope — status:
1. Step 1 (PR 1) — inventory, decisions D-23 to D-37, tests that pin today's names — merged, #44.
2. Step 2 (PR 2) — help text for command-line options that had none; no renames — merged, #45.
3. Step 3 (PR 3) — Python local variables and private helpers — merged, #46.
4. Step 3b (PR 3) — Python internal functions and arguments (no aliases, D-23) — merged, #47.
5. Step 4 (PR 4) — MATLAB internal names, built-in shadowing (D-32, D-33, D-38) — merged, #48.
6. Step 5a (PR 5) — viewer page-data keys; demo pages rebuilt — merged, #49.
7. Step 5b (PR 5) — viewer JavaScript names — merged, #50.
8. Step 6 (PR 6) — Python public API: keywords, result fields, `SpectralResults`,
   `export_results`; old names warn (`DeprecationWarning`) — merged, #51.
9. Step 7 (PR 7) — MATLAB public names: options, result-struct fields (old copies kept),
   `filterAndIntegrate`; old names warn (`ods:deprecated:<old>`) — merged, #52.
10. Step 8 (PR 8) — command line and NPZ/MAT keys — merged, #53:
    1. CLI options (inventory §2, S-01 to S-09): `--hp` → `--highpass-hz`, `--lp` → `--lowpass-hz`,
       `--baseline` → `--baseline-s`, `--min-spacing` → `--min-spacing-s`, `--t0`/`--t1` →
       `--start-s`/`--end-s`, `--prominence` → `--prominence-db`, `--fmin`/`--fmax` →
       `--fmin-hz`/`--fmax-hz`, `--duration` → `--duration-s`, `--peak` → `--peak-g`. Old spellings
       accepted, hidden from `--help`, with a warning naming the new one.
    2. NPZ/MAT keys written under both names (D-19, D-26), Python and MATLAB: spectral `rigid_R`,
       `Gctrl`, `ctrl_scale`; transient `hp`, `lp`, `baseline`, `min_spacing`, `t0`, `t1`, `svd`,
       `svd_dirs`, `svd_s`, `rigid_R`; shock truth `u_rel` → `disp_rel_mm` (readers take either).
       CSV columns, output file names and golden test data unchanged (D-26, D-30).
    3. Tests: pins in `test_public_names.py` / `testPublicNames`, deprecation tests, CLI error
       messages name the new options; outputs compared with `main` (new keys equal old ones).
    4. Docs that name these options and keys (`README.md`, `docs/how-to-use.md`, `docs/method.md`,
       `matlab/README.md`, examples); DSR-MNT-10 evidence; CHANGELOG entry.
11. Step 9 (PR 9) — documentation sweep (repository search finds old names only in `CHANGELOG.md`
    and the compatibility code, DSR-MNT-05), CHANGELOG old → new map, `requirements.md` status,
    demo pages and figure checked, version 0.7.0 — merged, #54; released as v0.7.0 on 2026-12-16. Shorthand from the step 8 review reworded
    (`method.md` uses f_hp, G_control, T_elastic; DSR-TRN-04, -14, -17, DSR-PROV-02); `2/hp` and the printed `u_rel`
    heading kept as notation. Demo pages and figure were current (`test_demo_viewers.py`, `test_doc_figures.py`).

After #35: issue #33 (MIMO combined output), work on D-04, D-05, D-10, D-34. Issue #41 (one peak-memory
estimate in both languages) merged, #56; released as v0.7.1 on 2026-12-16. Issue #42 (`simulate` takes seed before noise,
as MATLAB does) merged, #58. Issue #43 (unused `shapes.node_shape` removed) merged, #59; both released as v0.7.2 on 2026-12-17.
Removing the old names is a 0.8.0 change.

## Phase 9 — D-05: MATLAB input checks (merged, #61; released as v0.7.3 on 2026-12-17)

Maintainer decisions (2026-12-17): TBD-5 is closed by the real-MATLAB CI job, which is the record (a manual run counts
only during a MathWorks outage, with its log attached to the PR); TBR-8: MATLAB refuses links leading outside the test
folder, and both languages accept them only when the user sets `allow_outside_links` / `--allow-outside-links` /
`'allowOutsideLinks'` (for a large time file kept elsewhere). Recorded as D-39 and D-40.

1. Decisions: D-39, D-40 in `decisions.md`; TBD-5 and TBR-8 closed in `requirements.md` §5.
2. Python: `load_test(test_dir, *, allow_outside_links=False)`, the option on `ods run` and `ods transient` (also for
   the truth file), with tests.
3. MATLAB `loadTest(testDir, opts)`: missing folder (CHK-06), sample rate (CHK-03), column count and empty record
   (CHK-02), NaN/Inf naming the channels (CHK-01), duplicate MAT variables (SAFE-04), links (SAFE-02, Java canonical
   path on MATLAB, `canonicalize_file_name` on Octave); `process` / `processTransient` pass `opts.allowOutsideLinks`.
4. MATLAB `runPipeline`: bad `df` (CHK-05) and a constant field reference (CHK-04).
5. MATLAB tests (`testInputChecks`), same conditions and message words as Python.
6. `requirements.md` statuses (DSR-CHK-01 to 07, DSR-SAFE-02, -04), counts, gap report; `docs/sqa.md` §6 known gaps;
   CHANGELOG; how-to-use and help text for the new option. Review, PR, CI (real MATLAB is the evidence).
