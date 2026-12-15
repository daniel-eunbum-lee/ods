# Rename inventory (issue #35)

The approved list of renames for issue #35, "refactor to use readable variables". It is the
verification artifact that DSR-MNT-01, DSR-MNT-02 and DSR-MNT-09 cite: each row was approved by
the maintainer (D-35, D-37), and the rules behind the rows are decisions D-23 to D-34 in
[decisions.md](decisions.md). A rename not listed here, or listed differently, needs the
maintainer's approval and an update to this file in the same pull request.

Baseline: `main` at 2910a9d, version 0.6.0. The renames ship together in **0.7.0**; the old public
names are removed in **0.8.0** (D-15, D-19, D-26, D-29).

## 1. Rules

| Rule | Decision |
|---|---|
| Which names are public, and so keep working under the old name through 0.7.x | Command-line options; output file names, NPZ/MAT keys and CSV columns; input-file keys and columns; the Python functions the user documentation names (`run`, `export`, `run_transient`, `export_transient`) and the objects and fields they return; every MATLAB toolbox function listed in `matlab/README.md`, its name-value options and the fields of the structs it returns (the toolbox files not listed there, such as `combineControls`, `parseDirection` and `readText`, are internal). Every other name is internal and is renamed with no grace period (D-23) |
| Unit suffix | Conventional symbols keep no suffix: `f`, `t`, `fs`, `df`, `fn`, `T`, `Gxx`, `Gbb`. A setting or quantity whose unit is not otherwise clear takes the binding's suffix (`_hz`, `_s`, `_mm`, `_g`, `_db`; MATLAB `Hz`, `S`, `Mm`, `G`, `Db`) (D-24) |
| One name per setting | A command-line option is its Python keyword with dashes (`--highpass-hz` ↔ `highpass_hz`), and its MATLAB option is the same words in lowerCamelCase (`highpassHz`) (D-25) |
| Units that can vary | Code, results and NPZ/MAT files use fixed units named by the suffix (displacement in mm). Acceleration stays in the test's own units (`units` in `test.json`) and its names carry no suffix; the unit is recorded with the data. Showing other units (inches, mils, ips) is a candidate need, N-C2, for the viewer and CSV tables only (D-34) |
| No hidden built-ins | A MATLAB name never hides a built-in function, even where a cited paper uses that symbol; the paper's symbol is given in a comment (D-32) |
| Golden test data | The quantity names stored in `testdata/` golden files are kept; only the test runners' mapping changes, so the golden files stay byte-identical (D-30) |

How an old public name keeps working through 0.7.x:

| Kind of name | Mechanism |
|---|---|
| Command-line option | Old spelling still accepted, hidden from `--help`, prints a deprecation warning naming the new one |
| Python keyword argument | Old keyword accepted with a `DeprecationWarning` naming the new one |
| Python result field or class | Old name kept as an alias that warns when used |
| MATLAB name-value option | Old field of `opts` accepted with `warning('ods:deprecated:<old>', ...)` naming the new one |
| MATLAB result-struct field | Struct carries both the old and the new field; `CHANGELOG.md` announces the removal (D-29) |
| MATLAB function | A file with the old name warns and calls the new function |
| NPZ/MAT key | File carries both keys with the same values (D-19 as narrowed by D-26) |
| CSV column, output file name | Not renamed in #35 (D-26) |
| Positional argument (MATLAB, or Python not documented) | No mechanism needed: callers do not use the name |
| Viewer page data (the JSON the writers embed) | Internal: writers and viewer change together; demo pages in `docs/demo/` are regenerated (D-31) |

## 2. Settings

Each row renames the setting everywhere it appears: command-line option, Python keyword, MATLAB
option or argument, result field and NPZ/MAT key (both old and new key written in 0.7.x).

| # | Setting | Old | New: CLI / Python / MATLAB / NPZ-MAT key |
|---|---|---|---|
| S-01 | High-pass corner, Hz (`ods transient`) | `--hp`, `hp` | `--highpass-hz` / `highpass_hz` / `highpassHz` / `highpass_hz` |
| S-02 | Low-pass corner, Hz | `--lp`, `lp` | `--lowpass-hz` / `lowpass_hz` / `lowpassHz` / `lowpass_hz` |
| S-03 | Offset-removal span at the window start, s | `--baseline`, `baseline` | `--baseline-s` / `baseline_s` / `baselineS` / `baseline_s` |
| S-04 | Minimum time between events, s | `--min-spacing`, `min_spacing` (MATLAB `minSpacing`) | `--min-spacing-s` / `min_spacing_s` / `minSpacingS` / `min_spacing_s` |
| S-05 | Window start and end, s | `--t0`, `--t1`, `t0`, `t1` | `--start-s`, `--end-s` / `start_s`, `end_s` / `startS`, `endS` / `start_s`, `end_s` |
| S-06 | Peak prominence, dB (`ods run`) | `--prominence` | `--prominence-db` (Python `prominence_db` and MATLAB `prominenceDb` unchanged) |
| S-07 | Analysis band, Hz | `--fmin`, `--fmax`, `band` | `--fmin-hz`, `--fmax-hz` / `band_hz` / `bandHz` (the API takes one (min, max) pair, so the CLI and API cannot match word for word); also the result field `Results.band` / `res.band` |
| S-08 | Synthetic record duration, s | `--duration`, `duration` | `--duration-s` / `duration_s` / `durationS` (a positional argument of `synthSimulate`) |
| S-09 | Shock peak acceleration, g | `--peak`, `peak` | `--peak-g` / `peak_g` |
| S-10 | Shock start time, s (Python only) | `start` | `start_s` |
| S-11 | Kept | `--df`, `--fs`, `--min-coh`, `--n-events`, `--svd-rank`, `--max-points`, `--title`, `--out`, `--seed`, `--format`, `--shock`, `--pulse-ms`, `--axis`, `--no-svd` (input `svd`), `noise_asd` (unit g²/Hz stated in the help) | — |

Help text is added, with units, to the options that lack it: `--fs`, `--fmin`, `--fmax`,
`--min-coh`, `--out`, `--axis`, `--seed`, `--title`.

## 3. Result fields

Python field / MATLAB field; where the same quantity is an NPZ/MAT key, the key is renamed with it.

| # | Old | New | Note |
|---|---|---|---|
| R-01 | `Results.T_el` / `res.Tel` | `T_elastic` / `Telastic` | NPZ key is already `T_elastic` |
| R-02 | `Results.disp` / `res.disp` (spectral) | `disp_mm_per_unit` / `dispMmPerUnit` | Unit only; still relative with a control, absolute without (D-28). NPZ key unchanged |
| R-03 | `Results.disp_el` / `res.dispEl` | `disp_elastic_mm_per_unit` / `dispElasticMmPerUnit` | NPZ key unchanged |
| R-04 | `rigid_R` / `rigidR` (spectral and transient; NPZ key `rigid_R`) | `rigid_projector` / `rigidProjector`; NPZ both keys | Golden files keep `rigid_R` |
| R-05 | `Results.G_ctrl` / `res.Gctrl` (NPZ `Gctrl`) | `control_asd` / `controlAsd`; NPZ both keys | |
| R-06 | `Results.ctrl_scale` / `res.ctrlScale` (NPZ `ctrl_scale`) | `control_scale` / `controlScale`; NPZ both keys | |
| R-07 | `Peak.coh` / `peaks.coh` | `coh_weighted` / `cohWeighted` | NPZ key is already `peak_coh_weighted` |
| R-08 | `Peak.index` / `peaks.index`; `Event.index` / `events.index` | `bin_index` / `binIndex`; `sample_index` / `sampleIndex` | NPZ/MAT keys `peak_index` and `event_index` are kept: the prefix already says what they index (D-37) |
| R-09 | MATLAB `res.sp` | `res.spectra` | Matches Python |
| R-10 | MATLAB `test.excitation` | `test.excitationAxis` | Matches Python `excitation_axis` |
| R-11 | `TransientResults.disp`, `disp_rel`, `disp_el`, `table_disp`, `disp_raw` (MATLAB `disp`, `dispRel`, `dispEl`, `tableDisp`, `dispRaw`) | `disp_mm`, `disp_rel_mm`, `disp_elastic_mm`, `table_disp_mm`, `disp_raw_mm` (`dispMm`, `dispRelMm`, `dispElasticMm`, `tableDispMm`, `dispRawMm`) | NPZ keys already carry the unit |
| R-12 | `TransientResults.acc_el` / `res.accEl` | `acc_elastic` / `accElastic` | |
| R-13 | `TransientResults.window` / `res.window` | `window_s` / `windowS` | |
| R-14 | `TransientResults.hp`, `lp`, `baseline`, `min_spacing` (MATLAB `hp`, `lp`, `baseline`, `minSpacing`); NPZ/MAT keys `hp`, `lp`, `baseline`, `min_spacing`, `t0`, `t1` | as S-01 to S-05 | |
| R-15 | `TransientResults.svd` / `res.svd` (NPZ `svd`) | `svd_applied` / `svdApplied`; NPZ both keys | A flag, not a matrix |
| R-16 | `svd_dirs`, `svd_s` / `svdDirs`, `svdS` (NPZ too) | `svd_n_directions`, `svd_singular_values` / `svdNDirections`, `svdSingularValues`; NPZ both keys | |
| R-17 | `synth.Model.coords` / `model.coords` | `node_xyz_m` / `nodeXyzM` | |
| R-18 | Shock truth `u_rel` (also in `truth.npz`) | `disp_rel_mm`; `truth.npz` both keys | |
| R-19 | Kept: `control`, `controls`, `reference`, `responses`, `others` (column indices; their docstrings and help say so, 0-based in Python and 1-based in MATLAB, D-27); `f`, `t`, `fs`, `T`, `T_rel`, `Gxx`, `Gbb`, `coh`, `nfft`, `n_avg`, `peak_f`, `event_t`, `Event.t`, `channels`, `channel_dirs`, `units`, `data`, `grms_input`; `compareTruth` table columns | — | |

## 4. Functions and arguments

| # | Old | New | Note |
|---|---|---|---|
| F-01 | `pipeline.export` | `export_results` | Old name kept through 0.7.x; matches MATLAB `exportResults` |
| F-02 | `pipeline.Results` | `SpectralResults` | Old name kept through 0.7.x |
| F-03 | Python `integrate_and_filter`, MATLAB `integrateAccel` | `filter_and_integrate` / `filterAndIntegrate` | MATLAB keeps an `integrateAccel` file that warns and forwards |
| F-04 | Python `freq_filter` | `transient_filter` | Matches MATLAB |
| F-05 | Python `display_indices` | `transient_display_indices` | Matches MATLAB |
| F-06 | Python `synth.Model` | `BoxModel` | Matches MATLAB `synthBoxModel` |
| F-07 | `compute_spectra(control)` / `computeSpectra(control)` | `reference` | Field data passes the reference channel |
| F-08 | `relative_transmissibility(dirs, excitation, scale)` (MATLAB same) | `channel_dirs`, `excitation_axis`, `table_scale` (`channelDirs`, `excitationAxis`, `tableScale`) | |
| F-09 | `rigid_body_projector(dirs)` (MATLAB same) | `channel_dirs` (`channelDirs`) | |
| F-10 | `accel_to_displacement(A)`; filter-and-integrate `x` | `accel` | |
| F-11 | Filter functions' `hp`, `lp` | `highpass_hz`, `lowpass_hz` (`highpassHz`, `lowpassHz`) | As S-01, S-02 |
| F-12 | MATLAB `integrateAccel` output `dsp` | `dispMm` | `disp` is a MATLAB built-in |
| F-13 | `find_peaks(power)` / `findPeaks(power)` | `channel_power` / `channelPower` | `power` is a MATLAB built-in |
| F-14 | `find_events(norm, min_sep)` / `findEvents(v, minSep)` | `norm_mm`, `min_spacing_samples` / `normMm`, `minSpacingSamples` | |
| F-15 | `svd_projector` outputs `s`, `dirs`, and `rank` (argument and output; MATLAB same) | `singular_values`, `n_directions`, `svd_rank` (`singularValues`, `nDirections`, `svdRank`) | `rank` is a MATLAB built-in |
| F-16 | `half_sine(start, width, peak)` | `start_s`, `width_s`, `peak_g` | |
| F-17 | MATLAB `animateShape`, `animateTransient`, `nodeShapes` argument `mode` | `viewMode` | `mode` and `view` are MATLAB built-ins |
| F-18 | `animateShape(freq)`; `animateTransient(qty, rate)`; `nodeShapes(k)` | `freqHz`; `quantity`, `playbackRate`; `binIndex` | |
| F-19 | MATLAB variables `title`, `path`, `text`, `line`, `events`, `beta` | `viewerTitle`, `filePath`, `dirText`, `csvLine`, `eventIdx`, `aspectRatio` (comment: the paper's β). *Proposed amendment (step 4, awaiting the maintainer): `eventList` instead of `eventIdx`, as every such variable holds event structs, not indices* | Built-ins. The option `opts.title` is unchanged |
| F-20 | `nodeProjectors` struct field `idx` | `channelIdx` | Both fields in 0.7.x |
| F-21 | Kept: `run`, `ods.process`, `ods.runPipeline`, `simulate`, `npz_bytes`, `write_test(fmt)` (`format` is a Python built-in), `combine_controls(Gxx, controls, gains, scheme)`, `n_baseline`, `positions` | — | |

## 5. Internal names

Names that are internal under §1 (local variables, private helpers, viewer JavaScript) are renamed
under the rules of §1 without a row each here. Each pull request lists the internal names it
renames, and the independent review checks them against `CODING_STANDARDS.md` §3 and the naming
row of the language binding in `CLAUDE.md`.

## 6. Pull requests and checks

| PR | Scope |
|---|---|
| 1 | This inventory, decisions D-23 to D-37, and characterization tests that pin today's output keys, CSV headers, command-line options and public signatures |
| 2 | Help text for the options in §2 that lack it; no renames |
| 3, 4 | Internal renames, Python then MATLAB (built-in shadowing included) |
| 5 | Viewer page data and JavaScript; demo pages regenerated |
| 6 to 8 | Public renames with their compatibility mechanism: Python (§3, §4), MATLAB (§3, §4), command line (§2) and NPZ/MAT keys |
| 9 | Documentation sweep, `CHANGELOG.md` old → new map, `requirements.md` status, version 0.7.0 |

Documentation, examples and generated files that follow the renames:

| Item | When |
|---|---|
| `README.md`, `matlab/README.md`, `docs/how-to-use.md`, `docs/method.md`, `docs/data-format.md`, `examples/template/README.md`, `testdata/README.md`, function help and docstrings | In the pull request that renames the name they use |
| `matlab/toolbox/examples/run_demo.m` and the generators in `testdata/generate/` | Same |
| Demo viewers `docs/demo/*.html` | Rebuilt with `testdata/generate/make_demo_viewers.py` in PR 5 and again in PR 9 (`test_demo_viewers.py` fails if they are stale) |
| Figure `docs/images/transient-svd.svg` | Rebuilt with `testdata/generate/make_doc_figures.py` when its source names change, and checked in PR 9 (`test_doc_figures.py` compares it with a fresh build) |
| Input files of the demo and test data (`test.json`, `channels.csv`, ...) | Unchanged: no input-file name is renamed |
| Golden results `testdata/data/*/expected.mat` | Unchanged, byte for byte (D-30) |

Every pull request leaves all Python and MATLAB tests and shared cases passing with unchanged
values and tolerances (DSR-MNT-07); a test changes only to follow a renamed name. When the last
one merges, a repository search for each old name finds it only in `CHANGELOG.md`, the
compatibility code and its warning text (DSR-MNT-05).
