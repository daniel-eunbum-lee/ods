# Stakeholder needs

Needs say what a stakeholder must be able to do and why, not how `ods` does it. They were
reconstructed from what the project already does and documents, not from interviews, and then
reviewed and accepted by the maintainer (D-09). A need is added, changed or removed only by a
decision the maintainer accepts in [decisions.md](decisions.md), as for these. The source column names the document,
pull request (PR) or issue that shows the need.

Stakeholders are defined in [README.md](README.md#stakeholders). "Test engineer" below means the
maintainer or a colleague user processing their own data.

## Needs

| ID | Stakeholder | Need | Source | Status |
|---|---|---|---|---|
| N-01 | Test engineer | needs to see how each measured point of the unit moved, in amplitude and phase, at each resonance of a shaker random-vibration test, so that they can judge whether the unit and fixture behaved as expected | README; `docs/method.md` §1 | Accepted (D-09) |
| N-02 | Test engineer | needs shapes expressed per unit of the input motion, independent of the shape of the test profile, so that runs at different profiles or levels can be compared | `docs/method.md` intro and §1 | Accepted (D-09) |
| N-03 | Test engineer | needs to see the unit's motion relative to the shaker table and its elastic deformation with rigid-body motion removed, so that isolator modes and structural deformation can be judged separately, also on isolated units | `docs/method.md` §2; `PLAN.md` "Change after the trial run" | Accepted (D-09) |
| N-04 | Test engineer | needs the frequencies at which the unit responds most strongly to be found for them, without spurious or missing entries, so that they do not have to search the spectra by hand | `docs/method.md` §4; `docs/sqa.md` R5 | Accepted (D-09) |
| N-05 | Test engineer, reader of results | needs an indication with each result of how far it can be trusted (noise, nonlinearity, mixed shapes), so that weak results are not over-interpreted | `docs/method.md` §5; `docs/how-to-use.md` §4 step 5 | Accepted (D-09) |
| N-06 | Test engineer | needs operating deflection shapes from field data where the input motion is not measured, so that structures in service can be assessed as well as on a shaker | PR #22; `docs/method.md` §6 | Accepted (D-09) |
| N-19 | Test engineer, reader of results | needs to choose, while viewing the results, which measured channel serves as the reference for field data (no known or measured input), so that a mode that is weak at one reference can be seen against another without reprocessing | Maintainer, D-07; extends S-2, where today a second reference means a second run | Accepted (D-07) |
| N-07 | Test engineer | needs results from a test controlled from several accelerometers to be stated per unit of the level the controller actually held, so that they correspond to the test as it was run | PR #23; `docs/method.md` §7 | Accepted (D-09) |
| N-08 | Test engineer | needs to see how the unit deflected at each instant of a shock or other transient, and at which instants the deflection was largest, so that transient events can be assessed, not only steady vibration | PR #25; `docs/method.md` §8 | Accepted (D-09) |
| N-09 | Test engineer | needs transient deflection shapes that are not dominated by uncorrelated sensor noise, so that the elastic shapes of a shock can be read at low high-pass settings | PR #29; `docs/method.md` §8 | Accepted (D-09) |
| N-10 | Colleague users | need to run the same analysis in either Python or MATLAB on the same test folder and get the same results, so that they can use whichever environment they have | README "MATLAB"; `docs/sqa.md` R9; target platforms decided in D-06 (GNU Octave is a rough CI check of the MATLAB code, not a target platform) | Accepted (D-09) |
| N-11 | Reader of results, test engineer | needs evidence that the computed numbers are correct, with their stated accuracy and limits, so that the results can be weighed against other evidence | `docs/sqa.md` §1; `docs/method.md` "Validation" | Accepted (D-09) |
| N-12 | Reader of results, maintainer | needs to know which tool version, input data and settings produced a given result, so that it can be reproduced or questioned later | `docs/sqa.md` §2 (provenance for CI runs); transient NPZ stores its settings | Accepted (D-09) |
| N-13 | Colleague users, public users | need to process a test folder received from someone else without that folder being able to read files outside it, exhaust memory, or plant formulas or script in the outputs, so that sharing test data is safe | `docs/sqa.md` R12; `docs/data-format.md` | Accepted (D-09) |
| N-14 | Colleague users, public users | need invalid input or settings to be reported with a clear message instead of producing a silent or meaningless result, so that they can fix their setup themselves | `docs/sqa.md` R13, R14; `docs/how-to-use.md` §8 | Accepted (D-09) |
| N-15 | Reader of results | needs to view and explore the shapes interactively without installing software or a network connection, so that results can be reviewed by people who do not run the tool | README; `docs/sqa.md` R7, R19; PR #27 | Accepted (D-09) |
| N-16 | Test engineer | needs results in forms that go directly into reports and further analysis (tables, images, animations, arrays), so that no manual re-entry is needed | README "Report-ready outputs"; `docs/how-to-use.md` §5; PR #27 | Accepted (D-09) |
| N-17 | Public users | need to install the tool and see it work on example data from the documentation alone, so that they can evaluate it before preparing their own data | README "Quick start"; `ods synth`; `docs/demo/` | Accepted (D-09) |
| N-18 | Maintainer | needs the code and its documentation to be readable and reviewable by a person, so that changes can be checked and the tool can be maintained and handed on | Issue #35; `CODING_STANDARDS.md` | Accepted (D-09) |

### Candidate needs (not accepted)

| ID | Stakeholder | Need | Source | Status |
|---|---|---|---|---|
| N-C1 | Test engineer | needs one combined, axis-independent operating deflection shape from a test in which several shakers or axes are driven at the same time (MIMO), instead of separate results per axis, so that the unit's motion can be seen as a whole | Issue #33; scope clarified by the maintainer as true multi-shaker MIMO (D-03) | **Candidate: not accepted.** Literature survey pending; needs multi-reference processing, which `ods` does not have (one phase reference per run, `docs/method.md`, "Assumptions and limits"). Until a method for several measured inputs in various directions exists, a MIMO test is treated as field data (N-06, N-19), D-08 |
| N-C2 | Test engineer, reader of results | needs displacement shown in the units their organization works in (for example inches, mils, or velocity in ips) in the viewer and CSV tables, so that results can be compared with their specifications without hand conversion | Maintainer, during the #35 inventory review | **Candidate: not accepted.** Under D-34 code, results and NPZ/MAT files keep fixed units (displacement in mm); only the viewer and CSV tables would convert. Velocity is not computed today, so ips would be a new output |

Candidate needs are listed so they are not lost. They get no requirements until they are accepted.

## Measures of effectiveness

MOEs say, from the stakeholder's side, whether a need is met. All are **proposed**; targets
marked TBD or TBR need the maintainer's confirmation.

| ID | Measure | Target | Needs | Status |
|---|---|---|---|---|
| MOE-1 | Agreement of shapes with an independently known answer, at well-separated resonances (MAC) | MAC ≥ 0.99 on the analytic benchmark (current: > 0.99999, `docs/method.md`); real-data target TBD | N-01, N-03, N-11 | Proposed (TBR) |
| MOE-2 | Resonances found versus resonances known to be present in the band, on cases with a known answer | All found, none spurious (current behaviour, R5); real-data target TBD | N-04 | Proposed (TBR) |
| MOE-3 | Python and MATLAB results agree on every shared case within its stated tolerance | 100 % of shared cases | N-10 | Proposed |
| MOE-4 | A new colleague goes from an exported recording to a viewer of the shapes using the documentation only | Without help from the maintainer; time TBD | N-14, N-17 | Proposed (TBD) |
| MOE-5 | A reported result can be reproduced from what is recorded with it | Any released result; no current measure (see gap below) | N-12 | Proposed (TBD) |
| MOE-6 | Untrusted test folders that cause a read outside the folder, script execution in a viewer, or a formula in a CSV | Zero known cases | N-13 | Proposed |
| MOE-7 | A reader opens a shared viewer and finds the shape of interest without installing anything | On a current desktop browser, offline; browser list TBD | N-15 | Proposed (TBD) |
| MOE-8 | A reviewer who did not write a change can follow it from the code and its headers alone | Reviewer findings about unclear names or missing units trend to zero; measure TBD | N-18 | Proposed (TBD) |
| MOE-9 | Shapes from a real measured test agree with independent evidence (another tool, a model, or engineering expectation) | TBD; no real data set yet (`docs/sqa.md` §6) | N-01, N-06, N-08, N-11 | Proposed (TBD) |

## Findings

| Item | Issue | Why it matters |
|---|---|---|
| N-12 | `ods_results.npz` records `nfft`, `n_avg` and `fs` but not the tool version, `fmin`/`fmax`, `prominence` or `min_coh` (from `python/src/ods/pipeline.py`); no output of either implementation records the tool version (text search of the sources) | A shared result cannot be tied to the version and settings that produced it |
| N-02, N-03, N-08, N-09, N-11 | No real measured data set (`docs/sqa.md` §6) | These needs are verified on simulations only; MOE-9 cannot be measured yet |
| N-14 | The MATLAB loader lacks the Python input checks (`docs/sqa.md` §6) | N-14 is met in Python only; MATLAB users can get a meaningless result. Required (D-05) |
| N-10 | Real MATLAB runs in CI through MathWorks' action, only while the repository is public; the maintainer also runs `run_all_tests` by hand (D-06). Since D-17 the ruleset requires `MATLAB tests (MATLAB, ubuntu-latest)`, and PR #38 made the job blocking | Resolved for CI; where a manual run is recorded is open (TBD-5 in [requirements.md](requirements.md#6-tbd-and-tbr)) |
| N-19 | Today the viewers show results against the one reference chosen at processing time | Choosing the reference in the viewer needs the cross-spectra against every candidate reference in the page; page size grows with the number of channels (TBR) |
| N-C1 | Issue #33 says MIMO output "is separated into X, Y, and Z-axis", but `ods` does not process MIMO tests | Clarified (D-03): the issue means true multi-shaker MIMO, which needs multi-reference processing first. Interim (D-08): MIMO data is processed as field data with a reference chosen in the viewer |

## TBD / TBR

The open MOE and N-C1 items are tracked in the single TBD/TBR table in
[requirements.md §6](requirements.md#6-tbd-and-tbr) (MOE-5 is closed by SYS-31).
