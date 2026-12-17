# Software quality assurance

`ods` is engineering / R&D software: its results inform engineering judgement but it is not
safety-critical. The approach is therefore *graded*: the practices of IEEE 730, IEEE 1012,
ASME V&V 10, NASA-STD-8739.8 and *Good Enough Practices in Scientific Computing*
([references](references.md), items 10-14) that give the most assurance per unit of effort.
**This is not a claim of compliance with any of them.**

## 1. Verification and validation approach

| Level | What | Where |
|---|---|---|
| Code verification, exact reference | The pipeline is run on a simulated test whose exact answer is known in closed form (uniform Euler-Bernoulli cantilever on a shaker). The reference formula is itself checked three ways first, so an error in it cannot hide behind the pipeline. | `python/tests/test_benchmark_cantilever.py` |
| Code verification, estimation theory | The measured H1 error is compared with the random error that Bendat & Piersol predict, which catches wrong scaling, window or averaging conventions. | same file, `test_random_error_matches_theory` |
| Unit tests | Spectral estimation, projections, unit conversions, MAC/MPC, parsing, input validation, export. | `python/tests/test_ods.py` |
| Cross-implementation check | The Python and MATLAB versions run the **same language-neutral cases** (`testdata/cases/*.json`: input, options, golden outputs, per-quantity tolerances) through one thin runner each. The current golden file comes from the Python pipeline, so this detects drift between the two implementations, not which one is wrong. | `python/tests/test_shared_cases.py`, `testSharedCases` in `matlab/tests/run_tests.m` |
| Validation against measurements | **Not yet done.** The benchmark and the synthetic box model are simulations. No real shaker data set is used. | gap, see section 6 |

Where a tolerance is derived, the derivation is stated beside the assertion (for most benchmark
limits: the worst of 82 independent noise seeds, plus margin; one cites 20 seeds, and some
checks have no derivation). By convention, a tolerance is changed only with a stated reason in
the pull request; this is a working agreement, not an enforced gate.

## 2. Evidence kept from every CI run

Each run of the `tests` workflow (Linux Python 3.11 and 3.14, Windows Python 3.14) uploads an
`evidence-<os>-py<version>` artifact, kept 90 days:

| File | Content |
|---|---|
| `junit.xml` | Result of every test |
| `coverage.xml`, `htmlcov/` | Line and branch coverage |
| `verification_metrics.json` | The main benchmark errors (transmissibility, random-error statistics, peak frequency and coherence, ODS shape and amplitude) next to their limits (value, limit, comparison), so accuracy can be compared between runs and versions, not only pass/fail. Not every assertion is recorded. |
| `provenance.json` | Commit, run URL, OS, Python, numpy/scipy/pytest versions, SHA-256 of `uv.lock`, UTC time. On pull-request runs the commit is GitHub's temporary merge commit, not the branch head; on pushes to `main` and on releases it is the exact commit. |

When a release is published, `release-evidence.yml` re-runs the tests and attaches all of this,
zipped with a SHA-256 file, to the release. That is the permanent record of a released version.

To reproduce a run locally:

```
cd python
uv sync --locked
ODS_EVIDENCE_DIR=evidence uv run pytest -ra --junitxml=evidence/junit.xml --cov
```

## 3. Change control

- Changes reach `main` only through a pull request. The repository ruleset also requires the three
  `Python ...` checks and `MATLAB tests (MATLAB, ubuntu-latest)` to pass, and forbids force-push
  and deletion of `main`.
  **The CI job names are part of that rule: renaming them breaks it.**
- Dependencies are pinned in `uv.lock`; CI runs `uv sync --locked` with a pinned uv version, and
  GitHub Actions are pinned to commit SHAs.
- `.gitattributes` fixes text files to LF so results and hashes do not depend on the checkout OS.
- Code follows `CODING_STANDARDS.md`, with the Python and MATLAB binding in `CLAUDE.md`. CI
  enforces only passing tests (Python, and MATLAB on real MATLAB; the Octave run is advisory) and the gates below; the rest of the
  standards is checked in review.
- Quality gates in CI: `ruff check` (bug-finding rules, `pyproject.toml`) and a coverage floor
  (`fail_under`, currently 90 % against a measured 96.5 %).
- The ruleset requires no approving review (single maintainer): there is **no independent review**.
  Changes are also gone over by a separate AI reviewer agent (see `CLAUDE.md`). That is a useful
  check, but it is a practice, not independent review in the SQA sense.

## 4. Requirements and traceability

Needs are in [`docs/se/needs.md`](se/needs.md); system requirements (`SYS-nn`) and detailed
requirements (`DSR-<area>-<nn>`) are in [`docs/se/requirements.md`](se/requirements.md). For every detailed requirement it names the tests
that verify it, or says that none exist yet, including requirements added after this table
(provenance, MATLAB input checks, reference choice in the viewer, maintainability). It is the
verification matrix of record and wins on any conflict (D-20). The table below is the original
R1–R19 record, **frozen as a historical mapping** (D-20); its System column gives the system
requirements each item now sits under (full mapping: `docs/se/requirements.md` §5).

| ID | System | Requirement | Verified by |
|---|---|---|---|
| R1 | SYS-01, SYS-24 | H1 transmissibility and coherence are estimated correctly, with the requested resolution; records too short are rejected | `test_nfft_for_resolution`, `test_h1_recovers_sdof_transmissibility`, `test_csd_broadcasting_matches_per_channel_loop`, `test_record_shorter_than_nfft_raises` |
| R2 | SYS-02, SYS-03, SYS-25 | Motion relative to the table is correct for any sensor direction and control sensor (inverted, skewed, negative axis); invalid setups are rejected | `test_relative_transmissibility_subtracts_projection_only`, `test_inverted_control_gives_same_views`, `test_skewed_control_gives_same_views`, `test_control_perpendicular_to_excitation_raises`, `test_excitation_axis_accepted`, `test_excitation_axis_invalid_raises`, `test_negative_excitation_axis_end_to_end` |
| R3 | SYS-04 | Acceleration converts to displacement with correct units and sign (mm per g) | `test_accel_to_displacement_units_and_sign`, `test_exported_peak_table_in_mm_per_g` |
| R4 | SYS-03, SYS-04, SYS-06, SYS-07, SYS-25 | Shapes, projections and indicators (MAC, MPC) are correct | `test_mpc_and_mac`, `test_rigid_body_projector_removes_rigid_motion_only`, `test_node_projectors_triax_and_partial`, `test_parse_direction`, `test_ods_matches_true_modes` |
| R5 | SYS-05 | Resonance peaks are found at the right frequencies, with no spurious or missing peaks | `test_peaks_are_the_cantilever_modes`, `test_no_spurious_peak_at_band_edge` |
| R6 | SYS-20, SYS-25 | Input files (NPZ, CSV, `test.json`) are read correctly and malformed input is rejected | `test_csv_input_matches_npz`, `test_csv_with_bom_short_rows_and_case`, `test_duplicate_channel_rows_raise`, `test_fs_from_rounded_time_column`, `test_test_json_fs_wins_over_time_file` |
| R7 | SYS-06, SYS-17 | Exported tables and the HTML viewer carry the right numbers | `test_export_and_viewer`, `test_export_with_no_peaks` (export and viewer survive an empty peak list), `test_viewer_reports_table_rms_for_skewed_control`, `test_exported_transmissibility_csv_matches_exact` |
| R8 | SYS-07 | The full pipeline reproduces an exact analytical solution within stated tolerances | `test_reference_frequency_equation_matches_blevins`, `test_reference_matches_direct_boundary_value_solve`, `test_reference_static_limit_and_modal_sum`, `test_transmissibility_matches_exact_away_from_resonance`, `test_random_error_matches_theory`, `test_ods_at_each_peak_matches_exact_shape` |
| R9 | SYS-29, SYS-30 | The Python and MATLAB versions give the same results on the shared cases, within each stated tolerance (Python: pytest; MATLAB: Octave in CI, and MATLAB where available) | `test_shared_case` (one per check; `test_cases_are_present`, `test_case_specs_are_well_formed` guard the spec), `testSharedCases` (MATLAB) |
| R10 | SYS-28 | The synthetic test generator is well posed, its modal formula matches an SDOF reference, and it matches its stated input level | `test_box_model_is_well_posed`, `test_modal_transmissibility_matches_sdof`, `test_input_level_matches_profile` |
| R11 | SYS-30 | Files that must exist twice (the MATLAB toolbox must be self-contained; a Python build cannot reach the repo root) stay identical | `test_matlab_viewer_template_matches_python`, `test_python_license_copy_matches_root`, `test_matlab_transient_viewer_template_matches_python` |
| R12 | SYS-18, SYS-21, SYS-22, SYS-23 | A test folder from someone else cannot make the tool read outside it (Python also refuses links that lead out; MATLAB has no link check), is refused when the size it declares is above the limit (a crafted compressed MAT file can still exceed what it declares; a `.mat` `channels` cell and `truth.mat` are not size-bounded; on GNU Octave the MAT-file checks run after the file is read), cannot make the tool load anything but the expected arrays, and text from it cannot act as a spreadsheet formula, shift CSV columns, or inject markup or script into the viewer | `python/tests/test_input_safety.py` (`test_time_file_outside_the_test_folder_is_rejected`, `test_time_file_in_a_subfolder_is_accepted`, `test_link_to_a_file_outside_the_test_folder_is_rejected`, `test_time_data_above_the_size_limit_is_refused_before_loading`, `test_npz_member_named_data_counts_against_the_limit`, `test_mat_with_a_second_data_variable_is_refused`, `test_mat_data_in_a_cell_is_refused_before_loading`, `test_csv_size_estimate_is_close_to_the_real_size`, `test_mat_loads_only_the_variables_it_uses`, `test_non_finite_coordinates_are_rejected`, `test_csv_cell`, `test_export_keeps_hostile_channel_names_in_their_own_cell`, `test_viewer_embeds_hostile_text_and_non_finite_numbers_safely`, `test_viewer_csp_allows_only_its_own_script`); `testUntrustedInput`, `testSafeOutput` (MATLAB); for the transient outputs `test_export_writes_every_view_and_safe_csv`, `test_viewer_embeds_decimated_data_with_the_events`, `test_transient_viewer_csp_allows_only_its_own_script`, `testTransientSafeOutput` (MATLAB) |
| R13 | SYS-24, SYS-26 | (Python; MATLAB checks the constant control only) Bad time data or settings stop with a clear message instead of a silent or cryptic result: NaN or infinite samples, channel names that do not match the data columns, a missing or non-positive sample rate, a constant control channel, a non-positive resolution, a missing test folder | `python/tests/test_input_validation.py` |
| R14 | SYS-26, SYS-27, SYS-28 | The command line (`ods synth`, `ods synth --shock`, `ods run`, `ods transient`, `python -m ods`) works end to end and reports bad input as a one-line error with exit code 1, not a traceback | `python/tests/test_cli.py`, `test_cli_synth_shock_and_transient`, `test_cli_transient_reports_bad_options_in_one_line`, `test_cli_transient_on_a_random_vibration_test_skips_the_truth_comparison` |
| R15 | SYS-38 | The demo viewers in `docs/demo/` (spectral and transient) carry the current script of the viewer they were built with and a matching Content-Security-Policy, so they cannot lag behind the tool; the generated documentation figure `docs/images/transient-svd.svg` matches what its generator produces now, is static (no script, no links) and is shown in the docs | `python/tests/test_demo_viewers.py` (rebuild with `testdata/generate/make_demo_viewers.py`), `python/tests/test_doc_figures.py` (rebuild with `testdata/generate/make_doc_figures.py`) |
| R16 | SYS-08, SYS-24, SYS-25 | Field data: one `role=reference` channel instead of a control gives H1 against that sensor, keeps it in the shape, offers the Absolute view only (no relative / elastic arrays, columns or viewer modes), picks peaks from the response ASDs, and its shapes match the shaker-test ODS of the same motion; zero, two, or mixed control/reference rows and an `excitation_axis` without a control are rejected; Python and MATLAB agree on it | `python/tests/test_reference_role.py`, shared case `parity-box-field` (`test_shared_case`, `testSharedCases`), `testReferenceRole` (MATLAB) |
| R17 | SYS-11, SYS-25 | Several controls: any number of `role=control` channels with `control_scheme` `average` or `max` (required with more than one) and an optional `control_reference`; H1 against that control, T scaled per bin by s = √((G_pp/g_p²)/G_ctrl), the relative view subtracts s·(d·e), base nodes move s × table, peaks from the unscaled T; identical controls reproduce the single-control result, one control is bit-identical to before; missing / unknown scheme, a reference that is not a control, control settings on field data and a skewed control are rejected by name; Python and MATLAB agree | `python/tests/test_multi_control.py`, shared case `parity-box-multi` (`test_shared_case`, `testSharedCases`), `testMultiControl` (MATLAB) |
| R18 | SYS-12 to SYS-17, SYS-22, SYS-24, SYS-26 | Time-domain ODS for transients (`ods transient`, `ods.runTransient`): a zero-phase frequency-domain filter (H(0) = 0, −3 dB at each corner) and integration to displacement with correct units and sign (1 g at 50 Hz = 99.36 µm, in antiphase); the peak relative displacement of an SDOF under a half-sine base pulse within 1 % (hp = 0.1 Hz) and 1.5 % (hp = 1 Hz) of an independent ODE solve (itself checked against the closed-form undamped response) and the box model within 0.5 % of its modal truth without noise; elastic shapes at the events with MAC ≥ 0.99 with sensor noise; rigid motion has no elastic part; inverted, skewed and several controls give the same views; field data gives the Absolute view only; offset removal, windowing, event picking, the warning for a window shorter than 2/hp, and invalid options (hp, lp, window, baseline, events, size limit) behave as documented; SVD noise removal (on by default): the projector is symmetric, idempotent and sign-independent, the automatic rank finds a known low-rank signal, with sensor noise at hp = 2 Hz the elastic event shapes reach MAC ≥ 0.99 (< 0.9 without) and the rms error is at least halved, without noise the result is within 0.2 % of the unprocessed one, one noise matrix cleans every view and leaves the controls, the table and rigid motion untouched, `svd=False` reproduces the unprocessed arrays, the rank option, its errors and the few-directions warning behave as documented; Python and MATLAB agree (including the SVD rank, singular values and noise matrix) | `python/tests/test_transient.py`, shared case `parity-shock` (`test_shared_case`, `testSharedCases`), `testTransientFilter`, `testTransientViews`, `testTransientField`, `testTransientSafeOutput`, `testTransientSvd` (MATLAB) |
| R19 | SYS-18, SYS-19, SYS-37 | Both viewers save PNGs (the 3D view; the plots — spectral: spectrum and coherence together; and the whole page) and an animated GIF of the 3D shape (spectral: one cycle, 36 frames; transient: the chosen time range, at most 240 frames, either order, clipped to the window) with nothing loaded from outside the page; file names made from the title are safe (only `A-Z a-z 0-9 . _ -`, at most 80 characters, never empty or a Windows device name); the GIF encoder's output decodes, with an independent decoder, to the input exactly for up to 256 colours; beyond that, colours are binned to 5 bits per channel and each pixel is within 7 levels of its colour when the colours fall in at most 256 bins (otherwise rarer bins take the nearest of the 256 most frequent), including when the 257th colour first appears in a later frame; recording restores the page; the export code is the same in both viewers; the transient viewer's SVD switch shows exactly view − view·N in the absolute, relative and elastic views, swaps the event list, opens in the state the page was built with, and stays off when the page has no noise matrix; in both viewers, typed Az / El / Zoom set the camera (azimuth and elevation wrapped to (−180°, 180°], elevation all the way round by typing or dragging with the horizontal drag reversed upside down, zoom clamped to 30–500 %, an invalid entry changes nothing), the fields follow the presets, dragging, the wheel and double-click, the matching preset is lit, captions record the angles, and the camera code is the same in both viewers. Run in Node against built pages, which is required in CI | `python/tests/test_viewer_js.py` (harness `python/tests/js/harness.js`; camera: `test_typed_view_angles_and_their_sync_with_presets_drag_and_wheel`, `test_camera_code_is_the_same_in_both_viewers`, `test_elevation_goes_all_the_way_round`) |

This table is not updated any more. When behaviour is added or changed, update
`docs/se/requirements.md` in the same pull request. A change to a system requirement, loosening a
verified limit, deleting a detailed requirement, or changing the input format
(`docs/data-format.md`) or the output names (`docs/how-to-use.md` §5, §7) also needs a decision
accepted by the maintainer in `docs/se/decisions.md` (D-20).

## 5. Problems found

A bug is fixed together with a test that fails without the fix, and the pull request says what
was wrong and what results it could have affected (for example PR #13, a control-gain error).

## 6. Known gaps

- No validation against real measured data (section 1).
- The MATLAB suite runs in CI on GNU Octave (a different implementation of the language) and on real MATLAB (the latest release; R2026b at first run, including `buildtool test`) in a required job. That job depends on MathWorks' action and on free licensing for public repositories: it adds about 2 minutes to every pull request (about 1.5 min measured on `main`), an outage blocks merging until a re-run passes, and making the repository private would need a MATLAB licence token. If an outage lasts long enough to hold up a needed change (for example a security update), the maintainer may take the check out of the ruleset for that time, say so in the pull request, and put it back afterwards. The Octave job is a rough check of the MATLAB code (Octave is not a target platform) and is not a required check. The analytic cantilever benchmark is Python-only: it needs a 60 s noise record (~22 MB) that is generated, not stored.
- MATLAB results (JUnit, coverage; for Octave only the log) are uploaded as separate CI artifacts (`matlab-report`, `matlab-octave-report`, 90 days) but are not part of the release evidence bundle, because `release-evidence.yml` reuses only `tests.yml`. The same reports can be produced on any machine with `run_all_tests` (see `matlab/README.md`).
- `ruff format` is not enforced (it would reformat 5 files), and `zip()` without `strict=` is
  allowed (8 places): both are left for separate changes.
- The MATLAB loader has had the R13 checks since D-05 (DSR-CHK-07): NaN or infinite samples, a bad `fs`, a channel-count mismatch or no samples, a bad `df`, a constant reference, a missing folder; and it refuses links leading outside the folder (DSR-SAFE-02, D-40) and repeated MAT variables (DSR-SAFE-04), as Python does. Making a link needs developer mode on Windows, so the link tests run on Linux only. In a CSV time file MATLAB checks the first and last data rows for the right number of values; a short row or an empty field elsewhere is read as 0 by MATLAB's `dlmread`, where Python refuses the file.
- No independent code review (single maintainer).
- Time-domain ODS: no validation against measured shock data, and the MATLAB toolbox has no shock
  generator (`ods synth --shock` is Python-only; the MATLAB suite uses the `parity-shock` data).
  The SVD noise removal is validated on the synthetic box with white, channel-independent sensor
  noise only; noise common to several channels is not removed, and its automatic rank is not
  validated on fewer than 10 independent channel directions (it warns there).
- Viewer export (R19) runs in Node with a DOM stub, not in a browser: what the PNGs and GIFs look like, and that the browser downloads them, is checked by hand on the demo pages before a release. Known limits: resizing the window while a GIF records stretches the later frames; a recording in a background tab is slowed by browser timer throttling; long captions are clipped; CI uses the Node version the runner image ships (at least 18 is checked).
- No security or dependency-vulnerability scan.
