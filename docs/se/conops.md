# Concept of operations

How `ods` is meant to be used, by whom and where. Reconstructed from the project's documents
and accepted by the maintainer (D-21; part of Baseline 1, see [README.md](README.md)). Needs (N-xx)
are in [needs.md](needs.md).

## 1. Purpose and scope

`ods` turns recorded vibration time histories (accelerometers) and a description of where the
sensors are into operating deflection shapes: how the structure actually moved at each resonance
(spectral ODS) or at each instant of a transient (time-domain ODS). It serves vibration test
engineers judging a test, and the people who read their results.

In scope:

- Shaker random-vibration tests with one control channel or several (average or max scheme).
- Field (operating) data with one reference sensor on the structure instead of a measured input.
- Shocks and other transients, with optional SVD noise removal.
- Absolute, relative-to-table and elastic views (field data: absolute only).
- Peak finding with coherence and MPC as trust indicators.
- CSV, NPZ / MAT and standalone HTML viewer outputs; PNG and GIF export from the viewer.
- Two implementations at parity: Python (command line and package) and MATLAB (toolbox). GNU
  Octave runs the MATLAB code in CI as a rough check only; it is not a target platform (D-06).

## 2. Non-goals

Each is grounded in the documents and accepted with the ConOps (D-21; the MIMO row as edited by
D-08). A feature request that falls under a non-goal needs a decision before requirements.

| Non-goal | Basis |
|---|---|
| Modal parameter extraction (natural frequency, damping, mode shapes by curve fitting) and FE model correlation beyond a MAC utility | `docs/method.md`: "ODS, not modes" |
| Multi-reference or MIMO processing (several measured inputs at once, in various directions), and combining shapes from separate runs without a common reference | `docs/method.md`, "Assumptions and limits"; `docs/method.md` §7 "Limits". Until a method exists, a MIMO test is processed as field data with a reference chosen in the viewer (D-08); issue #33 may change this (N-C1) |
| Data acquisition, real-time or on-line processing, and controlling a shaker | Input is exported, recorded time histories (`docs/how-to-use.md` §4 step 1). Not stated as a non-goal anywhere; inferred |
| Sensor calibration, unit conversion beyond g and m/s², and data cleaning (drop-outs, clipping) | `docs/data-format.md` `units`; inferred, not stated |
| Absolute response amplitudes in the spectral ODS: results are per unit of input (mm per g) | `docs/how-to-use.md` §5 |
| Nonlinear or non-stationary response in the spectral ODS (shown only as low coherence) | `docs/method.md`, "Assumptions and limits" |
| Safety-critical use or decisions made on `ods` results alone | `docs/sqa.md` intro; maintainer's consequence decision (results are always checked against other evidence) |

## 3. Users and operating environment

| User | Typical use | Environment |
|---|---|---|
| Maintainer | Develops, tests and uses the tool | Dev container with Python and Octave; GitHub CI |
| Colleague users | Process their own shaker or field data | Windows or Linux desktop; Python 3.11+ with `uv`, or MATLAB (base product); data exported from their acquisition system |
| Public GitHub users | Install, run the demo, try their data | As colleagues; no contact with the maintainer assumed |
| Readers of results | Open a viewer or read CSV tables and report figures | Any current desktop browser, possibly offline; a spreadsheet |

Data sets are one synchronized recording per test axis, up to the 8 GiB in-memory limit
(`docs/data-format.md`). Test folders may come from other people and are treated as untrusted.

## 4. Current method without `ods` and its shortfalls

Without `ods` a test engineer would (assumed, typical practice):

| Alternative | Shortfall |
|---|---|
| Read controller transmissibility plots, one channel at a time | Magnitude only, no phase between channels, so no shape; the controller's combined-control scaling is not documented per channel |
| Hand-written scripts per test | Not verified, not repeatable between people, usually no relative or elastic view, rarely safe against others' files |
| Commercial modal or ODS software | Licence cost and availability; results not shareable with readers who do not have it |
| For shocks: look at peak acceleration per channel | No spatial picture; displacement integration and noise handling left to the engineer |

## 5. Operational scenarios

| ID | Scenario | Flow | Needs |
|---|---|---|---|
| S-1 | Shaker random test, one control (nominal) | Engineer exports one axis run, writes the test folder from the template, runs `ods run`, checks coherence and averages, opens the viewer, steps through peaks in Absolute, Relative and Elastic views, exports peak tables and PNGs for the report | N-01–N-05, N-15, N-16 |
| S-2 | Field data with a reference sensor | Engineer marks one structure sensor `role=reference`, runs the same command, gets peaks from the response ASDs and absolute shapes only; checks a suspicious peak against coherence and MPC, and, if a mode is weak at that reference, picks another measured channel as the reference in the viewer (N-19; today this needs a second run) | N-05, N-06, N-19 |
| S-3 | Shock on a shaker or drop | Engineer runs `ods transient` with a time window and a high-pass of about a quarter of the lowest mode of interest, reviews the largest-deflection instants with SVD on, switches SVD off to check nothing real was removed, saves a GIF | N-08, N-09, N-16 |
| S-4 | Results shared with a reader | Engineer sends the single HTML viewer and the CSVs; the reader opens the viewer offline, rotates and animates shapes, reads coherence and MPC, and asks which version and settings produced it | N-05, N-12, N-15 |
| S-5 | Same test processed by a MATLAB user (several controls) | A colleague runs `ods.process` on the folder a Python user processed, with `control_scheme` set as in the controller; both get the same shapes within the shared-case tolerances | N-07, N-10 |
| S-6 | Off-nominal: hostile or malformed input | A test folder from someone else names a time file outside the folder, declares a huge array, has channel names starting with `=` or containing markup, NaN samples or a mismatched channel list. `ods` refuses with a one-line message, or writes safe CSV and viewer output; nothing outside the folder is read and no script runs in the viewer. (MATLAB lacks some checks: known gap, `docs/sqa.md` §6) | N-13, N-14 |
| S-7 | Off-nominal: a test `ods` cannot process | A record too short for the requested resolution, or too few sensors for the elastic view. `ods` stops with a message (record too short) or the docs state the limit (elastic view needs at least 6 spread sensors); the engineer changes the setup. A two-shaker MIMO test is processed as field data with a reference chosen in the viewer (D-08); its measured inputs are not used as inputs | N-14; N-19; N-C1 |

## 6. Inputs and outputs

| Direction | Item | Definition |
|---|---|---|
| In | `test.json`, time file (CSV, MAT, NPZ (Python only)), `geometry.csv`, `channels.csv`, `lines.csv` (optional) | `docs/data-format.md` |
| In | Command options (`--df`, `--fmin-hz`/`--fmax-hz`, `--prominence-db`, `--min-coh`, transient `--start-s`/`--end-s`, `--highpass-hz`, `--lowpass-hz`, `--svd-rank`, ...) or MATLAB name-value pairs | `docs/how-to-use.md` §6, §7 |
| Out | Spectral: `ods_viewer.html`, `ods_peaks.csv`, `transmissibility.csv`, `coherence.csv`, `asd.csv`, `ods_results.npz` / `.mat` | `docs/how-to-use.md` §5 |
| Out | Transient: `ods_transient_viewer.html`, `transient_events.csv`, `transient_time_histories.csv`, `transient_results.npz` / `.mat` | `docs/how-to-use.md` §7 |
| Out | From the viewer: PNG images and animated GIFs | `docs/sqa.md` R19 |
| Out | Errors: one-line message, exit code 1 (Python CLI); warnings for doubtful settings | `docs/sqa.md` R13, R14 |

## 7. Constraints

| Constraint | Source |
|---|---|
| Python 3.11 or newer; runtime dependencies numpy and scipy only; `uv` with a locked environment | README "Dependencies"; `CLAUDE.md` |
| MATLAB base product only (no toolboxes). The code also keeps to syntax GNU Octave 7+ runs (char/cellstr, no `arguments` blocks) so that CI can check it on Octave; this is a constraint of the check, not a target platform (D-06) | README; `CLAUDE.md` language binding |
| Both implementations read the same test folders and give the same results on the shared cases | `docs/sqa.md` R9; `CLAUDE.md` cross-language rule |
| Viewers are single HTML files that load nothing from outside the page (no CDN), with a Content-Security-Policy that allows only their own script | `PLAN.md` phase 3; `docs/sqa.md` R12, R19 |
| Input folders are untrusted; outputs must be safe to open in a spreadsheet or browser | `docs/data-format.md`; `docs/sqa.md` R12 |
| Changes reach `main` only by pull request with four required checks: the three Python jobs and `MATLAB tests (MATLAB, ubuntu-latest)` (D-17; blocking since PR #38) | `docs/sqa.md` §3; D-17 |
| MIT licence; public repository | `LICENSE`; `CITATION.cff` |
