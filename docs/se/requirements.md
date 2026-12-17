# System requirements

What `ods` shall do and how well, each requirement traced up to a stakeholder need in
[needs.md](needs.md) or a decision in [decisions.md](decisions.md), and across to how it is
verified. Rigor is Light plus a verification matrix ([README.md](README.md#tailoring-note)).
The maintainer accepted this content as the baseline (D-16, clarified by D-18 and D-22; Baseline 1, D-21).
This file is the **verification matrix of record**: where it and `docs/sqa.md` differ, this file
wins (D-20). Requirements with no R1–R19 parent are marked *(new)*.

## 1. Conventions

**Two levels.**

| Level | Section | IDs | What it is | Who approves |
|---|---|---|---|---|
| System | [2](#2-system-requirements) | `SYS-nn` | About 40 solution-free statements, each tracing to one or more needs; reviewable in one sitting | The maintainer, as the requirements baseline |
| Detailed | [3](#3-detailed-requirements) | `DSR-<area>-<nn>` (Derived or Detailed System Requirement) | The verifiable statements that make up a system requirement, each with exactly one SYS parent, its tests and its status | Derived; reviewed as part of the change that touches them |

**Change rule (D-20).** Each of these needs the maintainer's approval and an entry in
[decisions.md](decisions.md), always:

- adding, removing or changing a system requirement;
- loosening a verified limit (a tolerance, threshold or bound a test checks);
- deleting a detailed requirement;
- changing the input format ([data-format.md](../data-format.md)) or the output names
  ([how-to-use.md](../how-to-use.md) §5, §7).

Any other change to DSR rows is reviewed with the code or test change it belongs to, in the same
pull request. A reviewer's finding never counts as the maintainer's approval.

**Scope.** The system of interest is `ods` as bounded in
[README.md](README.md#system-of-interest-and-boundary): both implementations, the HTML viewers
they write, the shared cases and the user documentation. Each requirement applies to **both** the
Python and the MATLAB implementation unless it starts with *(Python)*. That marks the command line
and NPZ input, which are Python-only by design, and the shock generator, which MATLAB lacks as a
known gap (`docs/sqa.md` §6).

**Writing rules.** Each requirement reads "`ods` shall ..." (or names the part of `ods` it binds),
states one thing, and says what, not how. SYS statements keep a number only where the user relies
on it (such as mm per g). Where a DSR row's source text gave a formula or an algorithm, it is kept
only when the number it produces is what the user relies on, and the rationale says so; otherwise
the method is left to [method.md](../method.md). Numbers are those the tests and docs already use;
none are new. An unknown value is **TBD**, a proposed value is **TBR**; both are listed in
[section 6](#6-tbd-and-tbr).

**IDs.** System requirements are `SYS-nn`; detailed requirements are `DSR-<area>-<nn>`. Both levels
use the areas below. IDs are not reused when a requirement is deleted (DSR-PROV-04 was removed by
D-10). A split keeps the old ID for one part and appends a new ID (DSR-PEAK-08). The mapping from
the old R1–R19 is in [section 5](#5-mapping-from-r1r19).

| Area | Topic | Area | Topic |
|---|---|---|---|
| SPEC | Spectral estimation | TRN | Time-domain (transient) ODS |
| VIEW | Views, displacement and shapes | OUT | Output files and viewers |
| PEAK | Peaks and quality indicators | IF | Input and output interfaces |
| ACC | Accuracy against known answers | SAFE | Untrusted input |
| FLD | Field data and the reference channel | CHK | Input checks and error reporting |
| MC | Several control channels | CLI | Command line (Python) |
| SYN | Synthetic test data | PLAT | Platforms and parity |
| PROV | Provenance of results | EVID | Verification evidence |
| MNT | Maintainability (N-18, issue #35) | DOC | Documentation and demos |

**Glossary.**

| Term | Meaning here |
|---|---|
| Input | The motion that drives the structure: the shaker table's acceleration in a shaker test. Field data has no measured input |
| Shaker test | A test folder with one or more `role=control` channels: the structure is driven by a shaker whose table motion is measured |
| Control, control reference | A `role=control` channel is one the vibration controller used. With several, `control_reference` names the one that sets the phase |
| Field data | A test folder with exactly one `role=reference` channel and no control: the input is not measured |
| MIMO test | A test with several measured inputs at once (several shakers or axes). `ods` has no multi-input method; such a test is set up as field data (D-08) |
| Phase reference | The one channel every other channel's amplitude and phase are taken against: the control (or the control reference), or the `role=reference` channel |
| Reference channel | The `role=reference` channel of a field-data folder |
| Candidate reference | A channel a viewer offers as an alternative phase reference (DSR-FLD-07 to DSR-FLD-07c) |

**Verification methods.** T = test (automated, in CI), A = analysis, I = inspection (of code,
documents or CI configuration), D = demonstration. A SYS requirement lists the methods of its
children.

**Status.** From best to worst; a SYS requirement takes the worst status among its children.

| Status | Meaning |
|---|---|
| Verified | Implemented, and the named tests check it in every implementation it applies to |
| Verified (Py) | Implemented in both, but only the Python suite checks it (or checks all of it; the row says what MATLAB lacks) |
| Verified (Py), MATLAB gap | Verified in Python; MATLAB lacks it or has it only in part (the row says which) |
| Partly verified | The tests named cover part of the statement; the rest is unverified |
| Implemented, unverified | Believed implemented; no test or recorded inspection yet |
| In progress | Being implemented in an open pull request |
| Not implemented | Required by a decision or need, not yet built |

Rules for these statuses:

- **Notes.** A status cell may add a note in parentheses, e.g. "In progress (PR #nn)". A cell
  written "Verified (Py); MATLAB <what is missing>" belongs to the category "Verified (Py),
  MATLAB gap": the note says what MATLAB lacks.
- **MATLAB** counts as verified when the MATLAB suite passes on real MATLAB: the required CI job
  `MATLAB tests (MATLAB, ubuntu-latest)`, which is the record (D-17, D-39); a manual `run_all_tests`
  run counts only while that job cannot run, with its log attached to the pull request (D-39). A
  pass on GNU Octave alone does not count.
- **Viewer script.** A requirement on the viewers' page script counts as Verified for both
  languages when its Node tests pass on the Python-built page, because DSR-PLAT-06 keeps the MATLAB
  templates identical.
- **Inspection** (method I) counts as recorded when the pull request that performs it says so; the
  "Verified by" cell names that pull request. Inspections made while writing this baseline cite
  the Baseline 1 pull request (D-21).
- **Per change.** A row marked *(Per change)* is a rule checked in every pull request that touches
  the code it covers (DSR-MNT-01 to DSR-MNT-05, DSR-PLAT-07). It has no once-and-for-all
  verification; its status says whether the existing code complies, and a pull request that applies
  it says so.

**Trace chain.** Need (N-xx) or decision (D-xx) → system requirement (SYS-nn) → detailed
requirement (DSR-xxx) → tests and CI evidence (`docs/sqa.md` §2). The R1–R19 table in
`docs/sqa.md` §4 is frozen as a historical mapping (D-20); the "Old ID" column links it to the DSR
rows. MATLAB test names refer to the functions listed in `matlab/tests/run_tests.m`; Python names
are pytest functions in `python/tests/`.

## 2. System requirements

The level the maintainer approves (D-16, clarified by D-18 and D-22). Each statement says what `ods`
shall do for a need; the detailed requirements that make it verifiable are listed as its
children. Status is the worst status among the children (order in [section 1](#1-conventions)).
SYS-05, SYS-30 and SYS-37 each join two closely linked clauses; they are kept as one statement
so that the baseline IDs stay stable, and their children separate the clauses.

### 2.1 Spectral estimation (SPEC)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-01 | `ods` shall give, for every measured channel, the amplitude and phase of its response relative to the input or phase reference across the test band, with the coherence between them | N-01, N-05 | T | Verified (Py) | DSR-SPEC-01, DSR-SPEC-02 |

### 2.2 Views, displacement and shapes (VIEW)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-02 | For a shaker test, `ods` shall state results per unit of table acceleration along the excitation axis, whatever the mounting of the control sensor | N-02 | T | Verified | DSR-VIEW-01 |
| SYS-03 | For a shaker test, `ods` shall show, besides the absolute motion, the motion relative to the table and the elastic deformation with rigid-body motion removed | N-03 | T | Verified | DSR-VIEW-04, DSR-VIEW-05 |
| SYS-04 | `ods` shall show each spectral shape as the displacement of the measured nodes in 3D, in mm per unit of input or reference acceleration (mm per g) | N-01, N-02 | T | Verified | DSR-VIEW-06, DSR-VIEW-07 |

### 2.3 Peaks and quality indicators (PEAK)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-05 | `ods` shall find the resonance peaks in the user's frequency band, with thresholds the user can adjust, and on cases with a known answer shall report no spurious or missing peak (MOE-2) | N-04 | T | Implemented, unverified | DSR-PEAK-01, DSR-PEAK-02, DSR-PEAK-03, DSR-PEAK-04, DSR-PEAK-05 |
| SYS-06 | `ods` shall give with each peak indicators of how far its shape can be trusted (coherence and modal phase collinearity) | N-05 | T | Verified (Py) | DSR-PEAK-06, DSR-PEAK-07 |

### 2.4 Accuracy against known answers (ACC)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-07 | `ods` shall reproduce independently known answers within the accuracy stated in the documentation | N-11, N-01, N-03 | T | Verified (Py) | DSR-PEAK-08, DSR-ACC-01, DSR-ACC-02, DSR-ACC-03, DSR-ACC-04 |

### 2.5 Field data and the reference channel (FLD)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-08 | `ods` shall compute operating deflection shapes from field data, with one measured channel on the structure as phase reference and no measured input | N-06 | T | Verified (Py) | DSR-FLD-01, DSR-FLD-02, DSR-FLD-03, DSR-FLD-04 |
| SYS-09 | Every spectral viewer shall let the user choose the phase reference from a set of candidate channels and see shapes, coherence and peaks against it without reprocessing: for field data (N-19) and, by D-11, for shaker tests. The transient viewer is excluded, because its absolute view does not depend on the reference | N-19 (D-07, D-11, D-13) | T, A | Not implemented | DSR-FLD-07, DSR-FLD-07a, DSR-FLD-07b, DSR-FLD-07c, DSR-FLD-08, DSR-FLD-09, DSR-FLD-10 |
| SYS-10 | Until a method for several measured inputs exists, `ods` shall process a MIMO test as field data | N-06, N-19 (D-08) | I, D | Not implemented | DSR-FLD-11, DSR-DOC-07 |

### 2.6 Several control channels (MC)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-11 | With several control channels, `ods` shall state results per unit of the combined control level the vibration controller held | N-07 | T | Verified (Py) | DSR-MC-01, DSR-MC-03, DSR-MC-04, DSR-MC-05, DSR-MC-06, DSR-MC-07, DSR-MC-09 |

### 2.7 Time-domain (transient) ODS (TRN)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-12 | `ods` shall give the acceleration and displacement of the structure at every instant of a transient record: in the absolute, relative and elastic views for a shaker test, and in the absolute view only for field data | N-08 | T | Verified (Py) | DSR-TRN-01, DSR-TRN-02, DSR-TRN-03, DSR-TRN-07, DSR-TRN-08, DSR-TRN-09, DSR-TRN-10, DSR-TRN-11 |
| SYS-13 | `ods` shall identify the instants of a transient at which the deflection is largest | N-08 | T | Verified | DSR-TRN-12 |
| SYS-14 | `ods` shall reproduce independently known transient answers within the accuracy stated in the documentation | N-08, N-11 | T | Verified (Py) | DSR-TRN-04, DSR-TRN-05, DSR-TRN-06 |
| SYS-15 | `ods` shall reduce uncorrelated sensor noise in transient shapes without removing real motion, on by default and with a way to turn it off or set its strength | N-09 | T | Verified (Py) | DSR-TRN-16, DSR-TRN-17, DSR-TRN-18, DSR-TRN-19, DSR-TRN-20, DSR-TRN-21 |
| SYS-16 | `ods` shall warn when a transient result rests on a window shorter than 2/hp or on an automatic noise-removal rank from fewer than 10 independent channel directions | N-05, N-08 | T | Verified | DSR-TRN-13, DSR-TRN-22 |

### 2.8 Output files and viewers (OUT)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-17 | `ods` shall write its results as tables and arrays with documented names, columns, keys and units | N-16 | T, I | Partly verified | DSR-OUT-01, DSR-OUT-02, DSR-IF-07 |
| SYS-18 | `ods` shall write each result as one interactive viewer file that a reader can open and explore offline in a desktop browser without installing anything | N-15 | T, D | Partly verified | DSR-OUT-03, DSR-OUT-08, DSR-OUT-12, DSR-OUT-13, DSR-OUT-14, DSR-OUT-15, DSR-OUT-16, DSR-OUT-17 |
| SYS-19 | The viewers shall export images and animations of the shapes for reports | N-16 | T | Verified | DSR-OUT-05, DSR-OUT-06, DSR-OUT-07, DSR-OUT-09, DSR-OUT-10, DSR-OUT-11 |

### 2.9 Input and output interfaces (IF)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-20 | `ods` shall read test folders in the format defined in `docs/data-format.md` | N-01, N-06, N-14 | T | Verified (Py) | DSR-IF-01, DSR-IF-02, DSR-IF-03, DSR-IF-04 |

### 2.10 Untrusted input (SAFE)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-21 | A test folder from someone else shall not be able to make `ods` read files outside it or load anything but the expected data | N-13 | T | Verified | DSR-SAFE-01, DSR-SAFE-02, DSR-SAFE-04, DSR-SAFE-05 |
| SYS-22 | `ods` shall refuse, before allocating memory for it, input whose declared size exceeds the memory limit (known escapes: [section 4.2](#42-requirements-with-no-verification-yet)) | N-13 | T | Verified (Py) | DSR-TRN-15, DSR-SAFE-03 |
| SYS-23 | Text from a test folder shall not act as a formula, shift columns, or run as script in any output | N-13 | T | Verified | DSR-OUT-04, DSR-SAFE-06, DSR-SAFE-07, DSR-SAFE-08 |

### 2.11 Input checks and error reporting (CHK)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-24 | `ods` shall stop with an error on time data or settings that would give a meaningless result: the cases its detailed requirements list (non-finite samples, mismatched columns, bad sample rate or resolution, constant reference, a record too short, invalid transient options) | N-14 (D-05) | T | Verified (Py), MATLAB gap | DSR-SPEC-03, DSR-TRN-14, DSR-CHK-01, DSR-CHK-02, DSR-CHK-03, DSR-CHK-04, DSR-CHK-05, DSR-CHK-06, DSR-CHK-07 |
| SYS-25 | `ods` shall stop with an error on a test setup (channel roles, directions, control settings, channel and node tables) that is ambiguous or inconsistent | N-14 | T | Implemented, unverified | DSR-VIEW-02, DSR-VIEW-03, DSR-VIEW-08, DSR-FLD-05, DSR-FLD-06, DSR-MC-02, DSR-MC-08, DSR-IF-05, DSR-IF-06 |
| SYS-26 | `ods` shall report each error and warning as a message that names what is wrong and the offending value, file, channel or setting; the command line prints each on one line | N-14 | T, I | Partly verified | DSR-CHK-08, DSR-CLI-02, DSR-CLI-03, DSR-CLI-04 |

### 2.12 Command line (CLI)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-27 | *(Python)* `ods` shall run every analysis and the synthetic-data generator from the command line | N-16, N-17 | T | Verified | DSR-CLI-01 |

### 2.13 Synthetic test data (SYN)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-28 | `ods` shall generate synthetic test folders with a known answer, so that users can see it work and check results | N-17, N-11 | T | Verified | DSR-SYN-01, DSR-SYN-02, DSR-SYN-03, DSR-SYN-04, DSR-SYN-05 |

### 2.14 Platforms and parity (PLAT)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-29 | `ods` shall be provided for Python and MATLAB, and each shall be tested on its target platform by checks required before a change reaches `main` | N-10 (D-06, D-17) | T, I | Verified | DSR-PLAT-01, DSR-PLAT-02, DSR-PLAT-03, DSR-PLAT-04 |
| SYS-30 | The Python and MATLAB implementations shall give the same results within stated tolerances and offer the same behaviour, except where a difference is documented | N-10 | T, I | Implemented, unverified | DSR-PLAT-05, DSR-PLAT-06, DSR-PLAT-07, DSR-PLAT-08, DSR-DOC-06 |

### 2.15 Provenance of results (PROV)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-31 | Every result file other than a CSV table, and every viewer, shall record the `ods` version and all processing settings that produced it | N-12 (D-04, D-10) | T | Not implemented | DSR-PROV-01, DSR-PROV-02, DSR-PROV-03 |

### 2.16 Verification evidence (EVID)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-32 | Every CI run and every release shall keep evidence that the computed numbers are right | N-11 | I | Verified | DSR-EVID-01, DSR-EVID-02 |

### 2.17 Maintainability (MNT)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-33 | Internal and public names shall say what a quantity is and, where it has one, its unit, following the project's coding standards | N-18 (D-14) | A, I | Partly verified | DSR-MNT-01, DSR-MNT-02, DSR-MNT-03, DSR-MNT-09 |
| SYS-34 | Code headers, comments and documentation shall describe the code as it is, including units, shapes and errors | N-18 | A, I | Not implemented | DSR-MNT-04, DSR-MNT-05 |
| SYS-35 | A change to a public name shall be announced and give users one minor version to adapt | N-18, N-16 (D-14, D-15) | T, I | Partly verified | DSR-MNT-06, DSR-MNT-10 |
| SYS-36 | A change made for readability shall not change numerical results | N-18, N-11 | T | Verified | DSR-MNT-07 |
| SYS-37 | The code shall pass the project's automated quality gates and keep logic shared by the viewers in one form | N-18 | T | Verified | DSR-EVID-03, DSR-EVID-04, DSR-MNT-08, DSR-MNT-11 |

### 2.18 Documentation and demos (DOC)

| ID | Requirement | Parent need(s) | Method | Status | Detailed requirements |
|---|---|---|---|---|---|
| SYS-38 | The documentation, demos and figures shall match the current tool | N-17 | T | Verified | DSR-DOC-01, DSR-DOC-02 |
| SYS-39 | The documentation shall state the verified accuracy and the assumptions and limits of each method | N-11, N-05 | I | Verified | DSR-DOC-03 |
| SYS-40 | The documentation alone shall take a new user, in Python or MATLAB, from installation to a viewer of example data | N-17, N-10 | D | Implemented, unverified | DSR-DOC-04 |
| SYS-41 | The documentation shall explain every error the loader reports, with its cause and fix | N-14 | I | Implemented, unverified | DSR-DOC-05 |

## 3. Detailed requirements

Derived from the system requirements; each row has exactly one SYS parent, which carries the
trace to the needs. Rows are reviewed as part of the change that touches them, under the change
rule in [section 1](#1-conventions). IDs are kept from the first draft and are not renumbered.

### 3.1 Spectral estimation (SPEC)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-SPEC-01 | SYS-01 | `ods` shall estimate, for every channel, the complex transmissibility to it from the phase reference with the H1 estimator, and the ordinary coherence between the two | H1 is named because its noise behaviour (unbiased by response noise) is what users rely on when reading results ([method.md](../method.md) §1) | T | `test_h1_recovers_sdof_transmissibility`, `test_csd_broadcasting_matches_per_channel_loop`; `testSdofH1` | Verified | R1 |
| DSR-SPEC-02 | SYS-01 | `ods` shall use a frequency resolution equal to or finer than the resolution the user requests (default 0.625 Hz) | Resolution sets peak amplitude bias ([method.md](../method.md), "Resolution") | T | `test_nfft_for_resolution` | Verified (Py) | R1 |
| DSR-SPEC-03 | SYS-24 | `ods` shall stop with an error when the record is shorter than one averaging segment at the requested resolution | A too-short record gives no estimate at all | T | `test_record_shorter_than_nfft_raises`; `testSpectraErrors` | Verified | R1 |

### 3.2 Views, displacement and shapes (VIEW)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-VIEW-01 | SYS-02 | For a shaker test, `ods` shall state every transmissibility per unit of table acceleration along the excitation axis, whether the control sensor is mounted along it, inverted, or tilted | Shapes must not depend on how the control was mounted. Independence of the test profile is verified under SYS-01 and SYS-07 (D-18) | T | `test_inverted_control_gives_same_views`, `test_skewed_control_gives_same_views`, `test_negative_excitation_axis_end_to_end`, `test_viewer_reports_table_rms_for_skewed_control`; `testSkewedControl` | Verified | R2 |
| DSR-VIEW-02 | SYS-25 | `ods` shall accept an excitation axis of X, Y or Z, optionally signed, and reject any other value | Defined in [data-format.md](../data-format.md) `test.json` | T | `test_excitation_axis_accepted`, `test_excitation_axis_invalid_raises`; `testExcitationAxis` | Verified | R2 |
| DSR-VIEW-03 | SYS-25 | `ods` shall reject a control channel whose direction is more than 60° from the excitation axis, naming the channel | Such a control is a probable setup error ([method.md](../method.md) §2) | T | `test_control_perpendicular_to_excitation_raises`, `test_a_skewed_control_is_named`; `testMultiControl` | Verified | R2 |
| DSR-VIEW-04 | SYS-03 | For a shaker test, `ods` shall provide each channel's motion relative to the table, removing only the component of table motion along that channel's direction | Keeps the "project, don't subtract 1" rule because the relative numbers depend on it; cross-axis sensors must not lose 1 | T | `test_relative_transmissibility_subtracts_projection_only`; `testRelativeTransmissibility` | Verified | R2 |
| DSR-VIEW-05 | SYS-03 | For a shaker test, `ods` shall provide the elastic deformation: the relative motion with the least-squares rigid-body motion of the measured channels removed | Separates isolator modes from structural deformation | T | `test_rigid_body_projector_removes_rigid_motion_only`; `testRigidBodyProjector` | Verified | R4 |
| DSR-VIEW-06 | SYS-04 | `ods` shall report spectral displacement in mm per unit of input acceleration (mm per g when units are g, with g₀ = 9.80665 m/s²; otherwise mm per m/s²), with the sign of −1/ω² and zero at 0 Hz | Users read amplitudes in these units (1 g at 10 Hz = 2.484 mm, [method.md](../method.md)) | T | `test_accel_to_displacement_units_and_sign`, `test_exported_peak_table_in_mm_per_g`; `testDisplacementUnits` | Verified | R3 |
| DSR-VIEW-07 | SYS-04 | `ods` shall resolve the motion of each node from the channels on it, giving zero in directions no channel measures | Display assumption stated in [method.md](../method.md), "Partly instrumented nodes" | T | `test_node_projectors_triax_and_partial`; `testNodeProjectors` | Verified | R4 |
| DSR-VIEW-08 | SYS-25 | `ods` shall accept a sensor direction given as ±X, ±Y, ±Z or three numbers, and reject anything else | Interface rule of `channels.csv` | T | `test_parse_direction`; `testParseDirection` | Verified | R4 |

### 3.3 Peaks and quality indicators (PEAK)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-PEAK-01 | SYS-05 | `ods` shall report as peaks only frequencies inside the user's band (default 20–2000 Hz) that are local maxima of the absolute response, never a band edge on a slope | Spurious edge peaks were a real failure ([method.md](../method.md) §4) | T | `test_no_spurious_peak_at_band_edge`; `testFindPeaksBandEdge`, `testFindPeaksPlateau` | Verified | R5 |
| DSR-PEAK-02 | SYS-05 | `ods` shall report only peaks whose prominence is at least the user's threshold (default 3 dB) | User control over minor peaks | T | `test_peaks_are_the_cantilever_modes` (end to end only) | Partly verified | R5 |
| DSR-PEAK-03 | SYS-05 | `ods` shall report only peaks whose response-weighted coherence is at least the user's threshold (default 0.5) | Keeps untrustworthy peaks out of the list | T | `test_peaks_are_the_cantilever_modes` (end to end only) | Partly verified | R5 |
| DSR-PEAK-04 | SYS-05 | `ods` shall report at most one peak within 3 Hz, the highest | Avoids duplicate entries for one resonance | T | None found that isolates it | Implemented, unverified | R5 |
| DSR-PEAK-05 | SYS-05 | On the cantilever benchmark `ods` shall find exactly its three modes in 20–1500 Hz | MOE-2 on a case with a known answer | T | `test_peaks_are_the_cantilever_modes` | Verified (Py) | R5 |
| DSR-PEAK-06 | SYS-06 | `ods` shall give, with each peak, its frequency, its MPC and the coherence of each channel | The trust indicators of N-05 travel with the result | T | `test_export_and_viewer` | Verified (Py) | R7 |
| DSR-PEAK-07 | SYS-06 | `ods` shall compute MPC so that a standing wave gives 1 and a travelling wave gives 0 | The published definition (Pappa 1993) is what users interpret | T | `test_mpc_and_mac`; `testMpcMac` | Verified | R4 |
| DSR-PEAK-08 | SYS-07 | `ods` shall provide MAC so that proportional shapes give 1 and orthogonal shapes give 0 | A verification and comparison utility (Allemang 1982), used to check shapes against known answers; not an indicator shown with each peak. Split from DSR-PEAK-07 | T | `test_mpc_and_mac`; `testMpcMac` | Verified | R4 |

### 3.4 Accuracy against known answers (ACC)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-ACC-01 | SYS-07 | On the analytic cantilever benchmark, `ods` shall reproduce the exact transmissibility, phase, peak frequencies, shapes (1 − MAC ≤ 1e-5) and tip amplitudes within the limits in the table of [method.md](../method.md#analytical-benchmark-base-driven-cantilever) | Stated accuracy (N-11); limits set over 82 seeds | T | `test_transmissibility_matches_exact_away_from_resonance`, `test_ods_at_each_peak_matches_exact_shape`, `test_exported_peak_table_in_mm_per_g`, `test_exported_transmissibility_csv_matches_exact` | Verified (Py) | R8 |
| DSR-ACC-02 | SYS-07 | On the same benchmark, the H1 error normalised by the theoretical random error shall lie in the bands of that table (p95 1.65–1.95, p99 2.05–2.50) | Catches wrong scaling, window or averaging conventions | T | `test_random_error_matches_theory` | Verified (Py) | R8 |
| DSR-ACC-03 | SYS-07 | The benchmark's reference solution shall itself agree with Blevins' frequency-equation roots, a direct boundary-value solve (1e-8) and a 64-mode modal sum (2e-5) | An error in the oracle must not hide behind the pipeline | T | `test_reference_frequency_equation_matches_blevins`, `test_reference_matches_direct_boundary_value_solve`, `test_reference_static_limit_and_modal_sum` | Verified (Py) | R8 |
| DSR-ACC-04 | SYS-07 | On the synthetic box, `ods` shall find each well-separated mode within 1.5 bins and match its shape above the MAC limits set in the tests | End-to-end check including the relative and elastic views | T | `test_ods_matches_true_modes`; `testEndToEndSynthetic` | Verified | R4 |

### 3.5 Field data and the reference channel (FLD)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-FLD-01 | SYS-08 | When exactly one channel has `role=reference` and none has `role=control`, `ods` shall compute every result against that channel and keep it in the shape | Field data has no measured input ([method.md](../method.md) §6) | T | `test_reference_only_loads_without_control_or_excitation`, `test_reference_mode_displacement_is_absolute_per_unit_reference`, `test_field_reference_on_a_base_node_is_used`, `test_control_mode_is_unchanged`; `testReferenceRole`; shared case `parity-box-field` | Verified | R16 |
| DSR-FLD-02 | SYS-08 | For field data `ods` shall offer the absolute view only, with no relative or elastic arrays, CSV columns or viewer modes | There is no table to be relative to | T | `test_reference_mode_has_no_relative_or_elastic_view`, `test_field_export_leaves_out_relative_and_elastic`, `test_field_viewer_offers_the_absolute_view_only`, `test_shaker_export_keeps_every_view`, `test_shaker_viewer_data_has_every_view`; `testReferenceRole` | Verified | R16 |
| DSR-FLD-03 | SYS-08 | For field data `ods` shall pick peaks from the response auto-spectra | Transmissibility to an arbitrary reference has its own peaks and zeros | T | `test_field_peaks_are_picked_from_the_response_asd` | Verified (Py) | R16 |
| DSR-FLD-04 | SYS-08 | Field-data shapes shall equal, up to a complex scale, the shaker-test shapes of the same motion | The reference changes scale and phase, not shape | T | `test_field_shape_equals_the_shaker_shape_up_to_scale` | Verified (Py) | R16 |
| DSR-FLD-05 | SYS-25 | `ods` shall reject a test folder with no control and no reference, more than one reference, both controls and a reference, or a reference and no other channel | Ambiguous setups | T | `test_reference_count_must_be_one`, `test_control_and_reference_together_are_rejected`, `test_a_reference_with_no_other_channel_is_rejected`, `test_two_controls_need_a_control_scheme`; `testReferenceRole` (not the case of a reference and no other channel) | Verified (Py) | R16 |
| DSR-FLD-06 | SYS-25 | `ods` shall reject `excitation_axis`, `control_scheme` and `control_reference` for field data | Settings that have no meaning without a table | T | `test_excitation_axis_with_a_reference_is_rejected`, `test_control_settings_without_a_control_are_rejected`; `testReferenceRole`, `testMultiControl` | Verified | R16, R17 |
| DSR-FLD-07 *(new)* | SYS-09 | The spectral viewer shall let the user choose the phase reference from a set of candidate reference channels | D-07, D-11 | T | None | Not implemented | — |
| DSR-FLD-07a *(new)* | SYS-09 | The user shall be able to list the candidate reference channels; the listed set replaces the default set | D-11: a user-listed subset keeps the page small | T | None | Not implemented | — |
| DSR-FLD-07b *(new)* | SYS-09 | For a test with a control channel and no list, the candidate set shall default to the control channel(s) defined in the channel table | D-11 | T | None | Not implemented | — |
| DSR-FLD-07c *(new)* | SYS-09 | For field data, including a MIMO test set up as field data (one `role=reference` channel and no control, DSR-DOC-07), and no list, the candidate set shall default to the channels marked in the channel table as on the table or fixture, if any; otherwise to the channels at the extreme corners and the centre of the measured geometry (selection rule and channel-table marking: TBD) | D-11: points that see most modes and the input path | T | None | Not implemented | — |
| DSR-FLD-08 *(new)* | SYS-09 | After the user chooses a reference in the viewer, the viewer shall show shapes, coherence and the peak list against that reference without reprocessing, with the peak list re-picked for that reference by the rules used at processing (DSR-PEAK-01 to DSR-PEAK-04; from the response auto-spectra for field data, DSR-FLD-03; from the unscaled transmissibility with several controls, DSR-MC-06), with coherence taken against the chosen reference | D-07, D-13; the point is to see a mode weak at one reference | T | None | Not implemented | — |
| DSR-FLD-09 *(new)* | SYS-09 | The viewer shall open with the reference used for processing selected (the control, or the `role=reference` channel) | Same first view as today | T | None | Not implemented | — |
| DSR-FLD-10 *(new)* | SYS-09 | A viewer with reference choice shall not exceed a page size for a number of channels and candidate references that are all to be set (TBR-3) | Page size grows with the number of candidate references ([needs.md](needs.md#findings)) | T, A | None | Not implemented | — |
| DSR-FLD-11 *(new)* | SYS-10 | `ods` shall process a test folder marked with one `role=reference` channel and no control as field data also when the recording comes from a test with several measured inputs (MIMO), using no channel as an input | D-08: interim path until a multi-input method exists; N-C1 gets no requirement | D | None (needs a MIMO example) | Implemented, unverified | — |

### 3.6 Several control channels (MC)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-MC-01 | SYS-11 | `ods` shall accept any number of `role=control` channels, combined by `control_scheme` `average` or `max` | Matches the controller setups in use | T | `test_loads_every_control_and_the_named_phase_reference`, `test_average_scheme`; `testMultiControl`; shared case `parity-box-multi` | Verified | R17 |
| DSR-MC-02 | SYS-25 | `ods` shall require `control_scheme` when there is more than one control and reject any value other than `average` or `max`, naming the setting | An unstated scheme would change every number | T | `test_bad_control_settings_are_rejected`, `test_two_controls_need_a_control_scheme`; `testMultiControl` | Verified | R17 |
| DSR-MC-03 | SYS-11 | `ods` shall use as phase reference the control named in `control_reference`, or the first control column if none is named, and reject a name that is not a control | One phase reference per run | T | `test_phase_reference_defaults_to_the_first_control`, `test_loads_every_control_and_the_named_phase_reference`, `test_bad_control_settings_are_rejected`, `test_inverted_control_as_phase_reference_gives_the_same_shapes`; `testMultiControl` | Verified | R17 |
| DSR-MC-04 | SYS-11 | With several controls, `ods` shall state each transmissibility per unit of the combined control level the controller held, line by line | The test as run. The per-bin scale s = √((G_pp/g_p²)/G_control) is a method detail kept in [method.md](../method.md) §7 | T | `test_combine_controls_averages_or_maxes_gain_corrected_asds`, `test_scale_is_the_controlled_level`, `test_t_is_scaled_and_relative_view_subtracts_the_scaled_table`; `testMultiControl` | Verified | R17 |
| DSR-MC-05 | SYS-11 | With several controls, the relative view shall remove the table motion at the combined control level | Consistent with DSR-MC-04 | T | `test_t_is_scaled_and_relative_view_subtracts_the_scaled_table` | Verified (Py) | R17 |
| DSR-MC-06 | SYS-11 | With several controls, `ods` shall pick peaks from the unscaled transmissibility | Scaling must not move or create peaks | T | `test_peaks_ignore_the_scaling`, `test_peaks_come_from_the_unscaled_t_at_finer_resolution`; `testMultiControl` (peaks from the unscaled T at 2 Hz resolution) | Verified | R17 |
| DSR-MC-07 | SYS-11 | Identical controls shall reproduce the single-control result, and one control with a scheme set shall give results identical to one control without | Backward compatibility and a consistency check | T | `test_identical_controls_reproduce_the_single_control_run`, `test_a_scheme_with_one_control_changes_nothing`; `testMultiControl` (identical controls: s = 1, same peaks and elastic view; one control: s = 1; it does not set a scheme with one control) | Verified (Py) | R17 |
| DSR-MC-08 | SYS-25 | `ods` shall reject, naming the channel, a constant control, a control missing from the time data, and a folder where every channel is a control | Setup errors that change the combined level. A constant control is also covered by DSR-CHK-04 | T | `test_a_constant_control_is_named`, `test_a_control_missing_from_the_time_data_is_rejected`, `test_all_channels_controls_is_rejected`; `testMultiControl` (not the case where every channel is a control) | Verified (Py) | R17 |
| DSR-MC-09 | SYS-11 | With several controls, the outputs shall include the combined control spectrum, the scheme and the scale; with one control or field data they shall not | Lets a reader see what the results are normalised to | T | `test_export_writes_the_control_spectrum`, `test_single_control_export_has_no_combined_column`, `test_viewer_gets_controls_scheme_and_scale`, `test_single_control_viewer_has_no_scale`, `test_field_viewer_scheme_is_none` | Verified (Py) | R17 |

### 3.7 Time-domain (transient) ODS (TRN)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-TRN-01 | SYS-12 | `ods` shall give, for a transient record, the acceleration and displacement of every channel at every sample of the chosen window, in the absolute, relative and elastic views | N-08 | T | `test_export_writes_every_view_and_safe_csv`; `testTransientViews`; shared case `parity-shock` | Verified | R18 |
| DSR-TRN-02 | SYS-12 | `ods` shall band-limit transient data with zero phase, zero gain at 0 Hz and −3 dB at each corner the user sets | Kept because event times and the meaning of `--highpass-hz` depend on it | T | `test_transient_filter_is_a_zero_phase_band_pass`; `testTransientFilter` | Verified | R18 |
| DSR-TRN-03 | SYS-12 | `ods` shall integrate acceleration to displacement so that 1 g at 50 Hz gives 99.36 µm, in antiphase | Units and sign users rely on | T | `test_sine_displacement_amplitude_and_sign`; `testTransientFilter` | Verified | R18 |
| DSR-TRN-04 | SYS-14 | For an SDOF under a half-sine base pulse, the peak relative displacement shall agree with an independent ODE solve within 1 % (high-pass corner 0.1 Hz) and 1.5 % (1 Hz) (D-12) | Independent oracle; the ODE solve is itself checked against the undamped closed form | T | `test_sdof_half_sine_relative_displacement_matches_ode`, `test_sdof_reference_matches_the_undamped_closed_form` | Verified (Py) | R18 |
| DSR-TRN-05 | SYS-14 | On the noise-free synthetic box shock, relative and elastic displacement shall agree with the modal truth within 0.5 % of full scale | Stated accuracy | T | `test_box_shock_matches_the_noise_free_truth` | Verified (Py) | R18 |
| DSR-TRN-06 | SYS-14 | With sensor noise, the elastic shapes at the events of the box shock shall match the truth with MAC ≥ 0.99 | Stated accuracy | T | `test_box_shock_event_shapes_with_sensor_noise` | Verified (Py) | R18 |
| DSR-TRN-07 | SYS-12 | Pure rigid-body motion shall give zero elastic displacement | Definition of the elastic view | T | `test_rigid_motion_has_no_elastic_part`; `testTransientViews` | Verified | R18 |
| DSR-TRN-08 | SYS-12 | Inverted, tilted and several controls shall give the same transient views as one aligned control | As DSR-VIEW-01 and DSR-MC-04 | T | `test_inverted_or_skewed_control_gives_the_same_views`, `test_several_controls_use_their_gain_corrected_average`; `testTransientViews` | Verified | R18 |
| DSR-TRN-09 | SYS-12 | For field data the transient result shall have the absolute view only | As DSR-FLD-02 | T | `test_field_data_gives_the_absolute_view_only`; `testTransientField` | Verified | R18 |
| DSR-TRN-10 | SYS-12 | `ods` shall remove the offset measured over the pre-event baseline (default 5 % of the window) before integrating, unless the baseline is set to 0 | Offsets integrate to drift | T | `test_baseline_removes_an_offset_before_integration` | Verified (Py) | R18 |
| DSR-TRN-11 | SYS-12 | `ods` shall restrict a transient result to the user's time window and taper only its ends (2 % at each end) | Keep the event, suppress edge effects | T | `test_window_sets_the_time_axis_and_keeps_the_events`, `test_taper_rises_over_two_percent_at_each_end` | Verified (Py) | R18 |
| DSR-TRN-12 | SYS-13 | `ods` shall list the instants of largest deflection, largest first, at least the minimum spacing apart (defaults 5 events, 10 ms) | N-08 "at which instants" | T | `test_find_events_largest_first_and_spaced`; `testTransientFilter` | Verified | R18 |
| DSR-TRN-13 | SYS-16 | `ods` shall warn when the window is shorter than 2/hp | Integration of a short window with a low corner is unreliable | T | `test_window_shorter_than_two_high_pass_periods_warns`, `test_cli_prints_the_short_window_warning_in_one_line`; `testTransientViews` (short-window warning) | Verified | R18 |
| DSR-TRN-14 | SYS-24 | `ods` shall reject invalid high-pass, low-pass, window, baseline, event-count and point-count options, and a constant or perpendicular control, naming the setting or channel | N-14 | T | `test_bad_options_are_rejected`, `test_cli_prints_the_short_window_warning_in_one_line` (point count), `test_constant_control_and_perpendicular_control_are_rejected`; `testTransientViews` (high-pass, low-pass, window and baseline only) | Verified (Py) | R18 |
| DSR-TRN-15 | SYS-22 | `ods` shall refuse a transient window whose arrays would exceed the memory limit before allocating them | Same protection as DSR-SAFE-03. The estimate is one formula in both languages (`transient_memory_bytes`, `ods.transientMemoryBytes`), so both accept the same windows (#41) | T | `test_too_large_a_window_is_refused_before_allocating`, `test_run_transient_uses_the_memory_estimate`, `test_run_transient_peak_memory_is_within_the_estimate` (measured peak, tracemalloc), `test_window_memory_estimate_matches_matlab_at_the_limit` and `testTransientMemoryEstimate` (the same values at the 8 GiB limit) | Verified (Py) (MATLAB: the estimate is tested; the refusal and the peak are not, as the limit is fixed there; the peak was measured on GNU Octave in #56) | R18 |
| DSR-TRN-16 | SYS-15 | By default `ods` shall remove from every transient view the elastic motion outside the dominant spatial directions of the record (SVD noise removal), leaving the controls, table and rigid-body motion unchanged | N-09. The SVD is named because users switch it on and off by that name | T | `test_one_noise_matrix_cleans_every_view`; `testTransientSvd`; shared case `parity-shock` | Verified | R18 |
| DSR-TRN-17 | SYS-15 | With sensor noise and a 2 Hz high-pass corner on the synthetic box, noise removal shall raise the worst elastic event MAC from below 0.9 to at least 0.99 and at least halve the rms displacement error | Stated benefit | T | `test_svd_restores_the_event_shapes_at_a_low_high_pass` | Verified (Py) | R18 |
| DSR-TRN-18 | SYS-15 | On noise-free data, noise removal shall change the result by no more than 0.2 %, and on data with no structure above the noise it shall leave the data unchanged with a warning | It must not remove real motion | T | `test_svd_leaves_noise_free_data_unchanged`, `test_svd_leaves_data_with_no_structure_unchanged`, `test_cli_reports_when_the_svd_finds_nothing` | Verified (Py) | R18 |
| DSR-TRN-19 | SYS-15 | The automatic rank shall recover the rank of a known low-rank signal in white noise | Projector properties (symmetric, idempotent, sign-independent) and the Gavish–Donoho threshold are how this is met | T | `test_svd_projector_finds_the_signal_subspace`, `test_svd_projector_ignores_null_directions_and_zero_data`, `test_gavish_donoho_omega_matches_the_paper`; `testTransientSvd` | Verified | R18 |
| DSR-TRN-20 | SYS-15 | With noise removal off, `ods` shall return the unprocessed arrays and still record the noise matrix that would have been applied | Lets the user check what was removed | T | `test_svd_off_keeps_the_raw_arrays_and_the_same_noise_matrix`; `testTransientSvd` | Verified | R18 |
| DSR-TRN-21 | SYS-15 | `ods` shall use a user-set rank instead of the automatic one, and reject a rank that is not an integer from 1 to the number of response channels | User override when the automatic rank is doubtful | T | `test_svd_rank_override`, `test_bad_svd_options_are_rejected`, `test_svd_projector_rejects_bad_ranks`, `test_svd_projector_rejects_bad_shapes`; `testTransientSvd` | Verified | R18 |
| DSR-TRN-22 | SYS-16 | `ods` shall warn when the automatic rank is used with fewer than 10 independent channel directions | Automatic rank not validated there ([sqa.md](../sqa.md) §6) | T | `test_few_channel_directions_warn_unless_the_rank_is_set`; `testTransientSvd` | Verified | R18 |

### 3.8 Output files and viewers (OUT)

Viewer tests run in Node against the Python-built pages, with a DOM stub. The MATLAB-built
viewers use the same page templates, kept identical by DSR-PLAT-06, so a viewer-script row counts
as Verified for both languages ([section 1](#1-conventions)). DSR-OUT-02 (export) and DSR-OUT-03
(real browsers) are not viewer-script rows.

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-OUT-01 | SYS-17 | A spectral run shall write the files listed in [how-to-use.md](../how-to-use.md#5-read-the-outputs) §5, also when no peak is found | Report-ready outputs | T | `test_export_and_viewer`, `test_export_with_no_peaks`; `testReferenceRole` | Verified | R7 |
| DSR-OUT-02 | SYS-17 | A transient run shall write the files listed in [how-to-use.md](../how-to-use.md#7-shock-and-other-transients-ods-transient) §7, including the noise-removal fields | Report-ready outputs | T | `test_export_writes_every_view_and_safe_csv`, `test_export_records_the_svd`, `test_hand_built_results_without_svd_fields_export_and_view`, `test_viewer_embeds_decimated_data_with_the_events` | Verified (Py) | R18 |
| DSR-OUT-03 | SYS-18 | Each viewer shall be one HTML file that loads nothing from outside the page and works offline in a current desktop browser (browser list TBD) | Readers without the tool or a network | T, D | `test_viewer_csp_allows_only_its_own_script`, `test_transient_viewer_csp_allows_only_its_own_script` (no external loads); browsers checked by hand before a release | Partly verified | R12, R19 |
| DSR-OUT-04 | SYS-23 | Each viewer shall carry a Content-Security-Policy that allows only the page's own script | Defence in depth for DSR-SAFE-08 | T | `test_viewer_csp_allows_only_its_own_script`, `test_transient_viewer_csp_allows_only_its_own_script` | Verified | R12 |
| DSR-OUT-05 | SYS-19 | Both viewers shall save PNG images of the 3D view, of the plots and of the whole page | N-16 | T | `test_spectral_viewer_buttons_save_png_and_a_one_cycle_gif`, `test_transient_viewer_png_buttons` | Verified | R19 |
| DSR-OUT-06 | SYS-19 | The spectral viewer shall save an animated GIF of one cycle of the shape in 36 frames | N-16 | T | `test_spectral_viewer_buttons_save_png_and_a_one_cycle_gif` | Verified | R19 |
| DSR-OUT-07 | SYS-19 | The transient viewer shall save an animated GIF of the chosen time range, in either order, clipped to the window, in at most 240 frames | N-16 | T | `test_transient_viewer_gif_covers_the_time_range`, `test_transient_gif_default_range_keeps_both_ends_of_any_window` | Verified | R19 |
| DSR-OUT-08 | SYS-18 | The viewer shall restore the page as it was after recording a GIF | No side effect on the view being reviewed | T | `test_spectral_viewer_buttons_save_png_and_a_one_cycle_gif`, `test_transient_viewer_gif_covers_the_time_range` (assert only that the GIF button's label and enabled state come back after recording; nothing else about the page is asserted) | Partly verified | R19 |
| DSR-OUT-09 | SYS-19 | A GIF with up to 256 colours shall decode, with an independent decoder, to its input exactly | N-16 | T | `test_gif_with_up_to_256_colours_round_trips_exactly`, `test_gif_of_one_colour_and_degenerate_sizes` | Verified | R19 |
| DSR-OUT-10 | SYS-19 | A GIF with more than 256 colours shall keep every pixel within 7 levels per channel of its colour when the colours fall in at most 256 5-bit bins, also when the 257th colour first appears in a later frame | Bound users can rely on; the binning is the method | T | `test_gif_quantizes_more_than_256_colours_to_within_7_levels`, `test_gif_switches_to_bins_when_a_later_frame_crosses_256_colours` | Verified | R19 |
| DSR-OUT-11 | SYS-19 | File names the viewer makes from the title shall use only `A-Z a-z 0-9 . _ -`, have at most 80 characters, and never be empty or a Windows device name | Safe on every OS | T | `test_file_names_are_safe` | Verified | R19 |
| DSR-OUT-12 | SYS-18 | The transient viewer's SVD switch shall show exactly view − view·N in every view and switch the event list with it | Same numbers as the command would give | T | `test_transient_viewer_svd_switch_cleans_every_view` | Verified | R19 |
| DSR-OUT-13 | SYS-18 | The transient viewer shall open in the SVD state the page was built with, and keep the switch off when the page has no noise matrix | N-15 | T | `test_transient_viewer_opens_in_the_state_it_was_built_with`, `test_transient_viewer_without_svd_data_keeps_the_switch_off` | Verified | R19 |
| DSR-OUT-14 | SYS-18 | Both viewers shall set the camera from typed azimuth and elevation (wrapped to (−180°, 180°]) and zoom (clamped to 30–500 %), and ignore an invalid entry | Exact, repeatable views for reports | T | `test_typed_view_angles_and_their_sync_with_presets_drag_and_wheel` | Verified | R19 |
| DSR-OUT-15 | SYS-18 | Elevation shall go all the way round by typing or dragging, with horizontal drag reversed when upside down | N-15 | T | `test_elevation_goes_all_the_way_round` | Verified | R19 |
| DSR-OUT-16 | SYS-18 | The angle fields shall follow presets, dragging, the wheel and double-click; the matching preset shall be lit; image captions shall record the angles | Views are reproducible from the caption | T | `test_typed_view_angles_and_their_sync_with_presets_drag_and_wheel` | Verified | R19 |
| DSR-OUT-17 *(new)* | SYS-18 | A viewer page shall read no data key that its writer does not emit, other than the keys the writer leaves out on purpose for that kind of test (`tableScale` with one control or field data, `tableAcc` and `tableDisp` with field data), and no view-state member that the state does not hold when it is read, on the paths the test drives; after the export buttons, every view, peak or event, a channel picked in the table and a plot tooltip, its header, readouts, peak or event list and tooltip shall not show `undefined` or `NaN` | The writers (Python and MATLAB) and the page script name the same keys; a key or state member renamed in one place only reads as undefined without an error (#35 step 5) | T | `test_viewer_reads_only_data_keys_the_writer_emits` | Verified (Py) | — |

### 3.9 Input and output interfaces (IF)

[data-format.md](../data-format.md) is the input interface definition;
[how-to-use.md](../how-to-use.md) §5 and §7 define the output files.

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-IF-01 | SYS-20 | `ods` shall read a test folder as defined in [data-format.md](../data-format.md): `test.json`, a CSV or MAT time file, `geometry.csv`, `channels.csv` and optional `lines.csv` | External interface | T | `test_the_unedited_folder_loads`, `test_csv_input_matches_npz`; `testSkewedControl`, `testSharedCases` | Verified | R6 |
| DSR-IF-02 | SYS-20 | *(Python)* `ods` shall also read an NPZ time file | Interface; MATLAB has no NPZ reader | T | `test_csv_input_matches_npz` | Verified | R6 |
| DSR-IF-03 | SYS-20 | `ods` shall read CSV headers case-insensitively, trim surrounding spaces, and accept a UTF-8 byte-order mark and short rows | Exports from other tools vary | T | `test_csv_with_bom_short_rows_and_case`; `testSplitCsvLine` | Verified (Py) | R6 |
| DSR-IF-04 | SYS-20 | `ods` shall take the sample rate from `test.json` if given, else from the time file, else from the CSV `time` column as (N − 1)/time span | Precedence defined in [data-format.md](../data-format.md) | T | `test_test_json_fs_wins_over_time_file`, `test_fs_from_rounded_time_column` | Verified (Py) | R6 |
| DSR-IF-05 | SYS-25 | `ods` shall reject duplicate rows for one channel in `channels.csv` | Ambiguous mapping | T | `test_duplicate_channel_rows_raise` | Verified (Py) | R6 |
| DSR-IF-06 | SYS-25 | `ods` shall reject time-data channels missing from `channels.csv` and channels on nodes missing from `geometry.csv` | Listed in [data-format.md](../data-format.md) "Validation the loader performs" | T | None found (no test matches either message) | Implemented, unverified | R6 |
| DSR-IF-07 | SYS-17 | `ods` shall write output files with the names, columns, keys and units given in [how-to-use.md](../how-to-use.md) §5 and §7 | Downstream tools depend on them; changes go through DSR-MNT-06 and DSR-MNT-10 | T, I | `test_export_and_viewer`, `test_export_writes_every_view_and_safe_csv`, `test_spectral_npz_keys`, `test_transient_npz_keys`, `test_peaks_csv_header`, `test_spectral_csv_headers`, `test_transient_csv_headers`, `test_output_file_names`; `testReferenceRole`, `testPublicNames` | Partly verified | R7 |

### 3.10 Untrusted input (SAFE)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-SAFE-01 | SYS-21 | `ods` shall refuse a `time_file` that is absolute, a network path, contains `..`, or names a Windows device, and accept one in a subfolder | A folder from someone else must not read outside itself | T | `test_time_file_outside_the_test_folder_is_rejected`, `test_time_file_in_a_subfolder_is_accepted`; `testUntrustedInput` | Verified | R12 |
| DSR-SAFE-02 | SYS-21 | `ods` shall refuse any input file that is a link leading outside the test folder, unless the user allows such links (`allow_outside_links`, `--allow-outside-links`, `opts.allowOutsideLinks`); links inside the folder are accepted | Same; a user's own folder may link to a large time file kept elsewhere (D-40) | T | `test_link_to_a_file_outside_the_test_folder_is_rejected`, `test_outside_link_is_accepted_only_when_the_user_allows_it`; `testInputChecks` (not on Windows, where making a link needs developer mode) | Verified | R12 |
| DSR-SAFE-03 | SYS-22 | `ods` shall refuse, before loading, time data whose declared size exceeds 8 GiB | Memory exhaustion. Known limits (crafted compressed MAT, a `.mat` `channels` cell, `truth.mat`, Octave reading first) are in [sqa.md](../sqa.md) R12 | T | `test_time_data_above_the_size_limit_is_refused_before_loading`, `test_npz_member_named_data_counts_against_the_limit`, `test_csv_size_estimate_is_close_to_the_real_size` | Verified (Py) | R12 |
| DSR-SAFE-04 | SYS-21 | From a MAT or NPZ time file `ods` shall load only `data`, `channels` and `fs`, and refuse them if they are not numeric (`data`, `fs`) or text (`channels`) or if `data` is duplicated | Nothing else from the file is used or evaluated. MATLAB checks classes and loads only these variables (`loadTest.m` `loadMat`); it finds a repeated name by counting the file's top-level elements, because GNU Octave lists a repeated name once | T | `test_mat_loads_only_the_variables_it_uses`, `test_mat_with_a_second_data_variable_is_refused`, `test_mat_data_in_a_cell_is_refused_before_loading`; `testUntrustedInput`, `testInputChecks` | Verified | R12 |
| DSR-SAFE-05 | SYS-21 | `ods` shall reject non-finite node coordinates | Would propagate into every shape | T | `test_non_finite_coordinates_are_rejected`; `testUntrustedInput` | Verified | R12 |
| DSR-SAFE-06 | SYS-23 | `ods` shall write text taken from the input into CSV files so that a spreadsheet shows it as text, not a formula | CSV formula injection | T | `test_csv_cell`; `testSafeOutput` | Verified | R12 |
| DSR-SAFE-07 | SYS-23 | Text taken from the input shall stay in its own CSV cell | Column shifting | T | `test_export_keeps_hostile_channel_names_in_their_own_cell`, `test_export_writes_every_view_and_safe_csv`; `testSafeOutput`, `testTransientSafeOutput` | Verified | R12 |
| DSR-SAFE-08 | SYS-23 | Text and non-finite numbers from the input shall be embedded in the viewers so that they cannot act as markup or script | Script injection into a shared page | T | `test_viewer_embeds_hostile_text_and_non_finite_numbers_safely`, `test_viewer_embeds_decimated_data_with_the_events`; `testSafeOutput`, `testTransientSafeOutput` | Verified | R12 |

### 3.11 Input checks and error reporting (CHK)

Both languages have these checks: D-05 required them in MATLAB, added with DSR-CHK-07 and its test
`testInputChecks`, which passes on real MATLAB in the required CI job (D-39). One gap remains: in a CSV
time file MATLAB checks the number of values in the first and last data rows only.

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-CHK-01 | SYS-24 | `ods` shall reject time data containing NaN or infinite samples, naming the channels | Otherwise a silent, meaningless result | T | `test_non_finite_samples_are_rejected_and_the_channel_is_named`; `testInputChecks` | Verified | R13 |
| DSR-CHK-02 | SYS-24 | `ods` shall reject a time file whose number of columns differs from the number of channel names, or that has no samples | Same | T | `test_fewer_channel_names_than_data_columns_is_rejected`, `test_record_with_no_samples_is_rejected`; `testInputChecks` | Verified (Py); MATLAB checks the first and last CSV data rows only: a short row or empty field between them is read as 0 | R13 |
| DSR-CHK-03 | SYS-24 | `ods` shall reject a missing, zero, negative, non-finite or non-numeric sample rate | Same | T | `test_bad_sample_rate_is_rejected`; `testInputChecks` | Verified | R13 |
| DSR-CHK-04 | SYS-24 | `ods` shall reject a constant control or reference channel, naming it | No reference signal. A constant control is also covered by DSR-MC-08 | T | `test_constant_control_channel_is_rejected`, `test_constant_reference_channel_is_rejected`, `test_a_constant_control_is_named`; `testMultiControl`, `testInputChecks` | Verified | R13, R16 |
| DSR-CHK-05 | SYS-24 | `ods` shall reject a zero, negative or NaN frequency resolution | Same | T | `test_bad_resolution_is_rejected`; `testInputChecks` | Verified | R13 |
| DSR-CHK-06 | SYS-24 | `ods` shall report a missing test folder as such | Clear first error | T | `test_missing_test_folder_is_a_file_not_found_error`; `testInputChecks` | Verified | R13 |
| DSR-CHK-07 *(new)* | SYS-24 | The MATLAB toolbox shall reject every input that DSR-CHK-01 to DSR-CHK-06 make Python reject, with an error naming the same condition | D-05 | T | `testInputChecks` (each condition of DSR-CHK-01 to DSR-CHK-06, with the message words Python uses), passing on real MATLAB in the required CI job (D-39) | Verified (Py); MATLAB checks the first and last CSV data rows only: a short row or empty field between them is read as 0 | — |
| DSR-CHK-08 | SYS-26 | Error messages shall state what is wrong and the offending value, file, channel or setting | [CODING_STANDARDS.md](../../CODING_STANDARDS.md) §6; MOE-4 | T, I | Message text matched by the tests above | Partly verified | R13 |

### 3.12 Command line (CLI)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-CLI-01 | SYS-27 | *(Python)* `ods run`, `ods transient`, `ods synth`, `ods synth --shock` and `python -m ods` shall run end to end on a valid folder | Main user entry point | T | `test_run_writes_outputs_and_compares_with_the_truth`, `test_synth_writes_a_test_folder_and_lists_the_true_modes`, `test_cli_synth_shock_and_transient`, `test_python_dash_m_ods_runs_and_reports_errors`, `test_cli_runs_a_multi_control_test`, `test_cli_runs_field_data_and_compares_with_the_truth`, `test_cli_svd_options` | Verified | R14 |
| DSR-CLI-02 | SYS-26 | *(Python)* The command line shall report invalid input or options as a one-line message and exit code 1, without a traceback | N-14 | T | `test_missing_test_folder_exits_with_a_message`, `test_invalid_data_exits_with_a_message`, `test_cli_transient_reports_bad_options_in_one_line`, `test_python_dash_m_ods_runs_and_reports_errors` | Verified | R14 |
| DSR-CLI-03 | SYS-26 | *(Python)* `ods` without a subcommand shall print usage and fail | N-14 | T | `test_no_subcommand_is_a_usage_error` | Verified | R14 |
| DSR-CLI-04 | SYS-26 | *(Python)* Warnings shall be printed as one line each | Readable in a terminal | T | `test_cli_prints_the_short_window_warning_in_one_line` | Verified | R18 |

### 3.13 Synthetic test data (SYN)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-SYN-01 | SYS-28 | `ods` shall generate a complete synthetic random-vibration test folder with its true modes | Lets users see it work without their own data | T | `test_synth_writes_a_test_folder_and_lists_the_true_modes`; `testEndToEndSynthetic` | Verified | R10, R14 |
| DSR-SYN-02 | SYS-28 | *(Python)* `ods` shall generate a synthetic shock test folder | Same, for transients; MATLAB has no shock generator: a known gap ([sqa.md](../sqa.md) §6), not a design choice | T | `test_cli_synth_shock_and_transient` | Verified | R14 |
| DSR-SYN-03 | SYS-28 | The synthetic model shall be well posed (symmetric stiffness, every rigid-body motion grounded), and its modal transmissibility shall match an SDOF reference | Oracle quality | T | `test_box_model_is_well_posed`, `test_modal_transmissibility_matches_sdof`; `testSynthModel`, `testModalTransmissibility` | Verified | R10 |
| DSR-SYN-04 | SYS-28 | The synthetic input shall match the stated profile (6.06 g rms) | Oracle quality | T | `test_input_level_matches_profile`; `testEndToEndSynthetic` | Verified | R10 |
| DSR-SYN-05 | SYS-28 | *(Python)* When a truth file is present, the command line shall compare the results with it, and skip the comparison when the truth does not fit the analysis | Immediate check for the user | T | `test_run_writes_outputs_and_compares_with_the_truth`, `test_cli_transient_on_a_random_vibration_test_skips_the_truth_comparison` | Verified | R14 |

### 3.14 Platforms and parity (PLAT)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-PLAT-01 *(new)* | SYS-29 | `ods` shall be provided for two target platforms: Python 3.11 or newer with numpy and scipy, and MATLAB (base product, no toolboxes) | D-06 | I | `python/pyproject.toml` (`requires-python >=3.11`, numpy, scipy); README "Dependencies" (MATLAB base product only); inspected in the Baseline 1 pull request (D-21) | Verified | — |
| DSR-PLAT-02 *(new)* | SYS-29 | The Python suite shall pass on Python 3.11 and 3.14 on Linux and 3.14 on Windows, as required checks on `main` | D-06; ruleset ([sqa.md](../sqa.md) §3) | T, I | `.github/workflows/tests.yml`; ruleset, inspected in the Baseline 1 pull request (D-21) | Verified | — |
| DSR-PLAT-03 *(new)* | SYS-29 | The MATLAB suite shall pass on real MATLAB as the required check `MATLAB tests (MATLAB, ubuntu-latest)` on `main` | D-17 (supersedes D-06 in part): required by the ruleset; PR #38 removed `continue-on-error` | T, I | `.github/workflows/matlab.yml`; ruleset `Protect main`; job passed as a required check on PR #38 and PR #39 | Verified | — |
| DSR-PLAT-04 | SYS-29 | The MATLAB code shall run on GNU Octave 7+ in CI as a rough check; no requirement shall depend on Octave behaving as MATLAB does | D-06, D-17; constraint of the check, not a target | I | `.github/workflows/matlab.yml` job `MATLAB tests (Octave, ubuntu-latest)`; inspected in the Baseline 1 pull request (D-21) | Verified | R9 |
| DSR-PLAT-05 | SYS-30 | Python and MATLAB shall give the same results on every shared case in `testdata/cases/`, within each case's stated tolerance | MOE-3; detects drift between the two | T | `test_shared_case`, `test_cases_are_present`, `test_case_specs_are_well_formed`; `testSharedCases` | Verified | R9 |
| DSR-PLAT-06 | SYS-30 | Files that must exist twice (the MATLAB copies of the two viewer templates, the Python copy of the licence) shall stay identical to their source | Toolbox self-contained; Python build cannot reach the repo root | T | `test_matlab_viewer_template_matches_python`, `test_matlab_transient_viewer_template_matches_python`, `test_python_license_copy_matches_root` | Verified | R11 |
| DSR-PLAT-07 *(new)* | SYS-30 | *(Per change)* A behaviour change made in one implementation shall be made in the other in the same release, or the gap recorded in `CHANGELOG.md` | `CLAUDE.md` cross-language rule | I | Review against `CLAUDE.md` | Implemented, unverified | — |
| DSR-PLAT-08 *(new)* | SYS-30 | The synthetic-run generator shall take the same positional arguments in the same order in Python (`synth.simulate`) and MATLAB (`ods.synthSimulate`): model, axis, sample rate, duration, seed, noise level | A call ported positionally from one language to the other would otherwise use the seed as the noise level, or the reverse, with no error (#42) | T | `test_simulate_takes_its_arguments_in_matlab_order` | Verified | — |

### 3.15 Provenance of results (PROV)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-PROV-01 *(new)* | SYS-31 | Every NPZ and MAT result file and every HTML viewer `ods` writes shall record the `ods` version that produced it; the viewer shows it in an information block. CSV tables are exempt | D-04, D-10; today no output records it. CSVs stay plain tables so tools that read them are not broken | T | None | Not implemented | — |
| DSR-PROV-02 *(new)* | SYS-31 | Every NPZ and MAT result file and every HTML viewer shall record the names of the input test folder and files it was computed from, and at least the following processing settings, including defaults that were not set explicitly. Spectral: resolution, segment length, averages, sample rate, band, prominence, coherence threshold, units, excitation axis, control scheme, control reference, phase-reference channel. Transient: window, high-pass and low-pass corners, baseline, event count and spacing, SVD on/off and rank, point count, excitation axis, control scheme, control reference, phase-reference channel, units | D-04, D-10, D-18 (folder and file names, no hash); today the spectral NPZ lacks the band, prominence and coherence threshold | T | None (transient NPZ records `highpass_hz`, `lowpass_hz`, `baseline_s`, `start_s`, `end_s`, SVD fields) | Not implemented | — |
| DSR-PROV-03 *(new)* | SYS-31 | The provenance fields shall have the same names and meaning in the Python and MATLAB outputs | N-10 parity; a shared case can then check them | T | None | Not implemented | — |

### 3.16 Verification evidence (EVID)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-EVID-01 *(new)* | SYS-32 | Each Python CI run shall keep the test results, coverage, benchmark metrics against their limits, and run provenance for 90 days | Evidence that the numbers are right (N-11) | I | `.github/workflows/tests.yml` ([sqa.md](../sqa.md) §2); inspected in the Baseline 1 pull request (D-21) | Verified | — |
| DSR-EVID-02 *(new)* | SYS-32 | Each release shall carry that evidence, zipped with a SHA-256 file | Permanent record per version | I | `.github/workflows/release-evidence.yml`; inspected in the Baseline 1 pull request (D-21) | Verified | — |
| DSR-EVID-03 *(new)* | SYS-37 | Python line coverage shall not fall below 90 % | CI gate (`fail_under`) | T | Coverage gate in `python/pyproject.toml` | Verified | — |
| DSR-EVID-04 *(new)* | SYS-37 | Every CI run shall check that this requirements document is internally consistent: unique IDs, each detailed requirement listed by an existing system parent, every need in `needs.md` covered and every cited need existing, each system status equal to its worst child status, the status count table and totals correct, every cited test existing, and every test cited | The links and counts are kept by hand and drift otherwise (D-20) | T | `test_ids_are_unique`, `test_every_detailed_requirement_has_an_existing_parent_that_lists_it`, `test_every_need_has_a_system_requirement_and_every_cited_need_exists`, `test_system_status_is_the_worst_child_status`, `test_status_count_table_matches_the_rows`, `test_every_cited_test_exists`, `test_every_test_traces_to_a_detailed_requirement` (`python/tests/test_requirements_doc.py`) | Verified | — |

### 3.17 Maintainability (MNT)

These cover issue #35: readable, reviewable code with commonly adopted naming, and annotations,
descriptions and instructions kept in step. They cover internal and public names (D-14) and apply
to code a change touches ([CODING_STANDARDS.md](../../CODING_STANDARDS.md) §9). Rows marked
*(Per change)* are checked in every pull request ([section 1](#1-conventions)); their status says
whether the existing code complies.

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-MNT-01 *(new)* | SYS-33 | *(Per change)* Function, variable, class and constant names shall follow [CODING_STANDARDS.md](../../CODING_STANDARDS.md) §3 "Names" and the naming row of the language binding in `CLAUDE.md` | #35 "popular and commonly adopted syntax" | I | Public-name inventory [rename-inventory.md](rename-inventory.md) (old → new, each row approved by the maintainer, D-35) and the DSR-MNT-05 search returning no stale names; review against the binding for internal names. Recorded in #35 step 9: every row of the inventory is in the code, and the name pins (`test_public_names.py`, `testPublicNames`) hold the new names; each step's internal renames were reviewed against the binding (#46 to #53) | Verified | — |
| DSR-MNT-02 *(new)* | SYS-33 | *(Per change)* A name holding a physical quantity whose unit is not otherwise clear shall end in the binding's unit suffix (Python `_hz`, `_ms`, `_mm`, `_s`; MATLAB `Hz`, `Mm`, ...) | §3 and §5; units are the commonest review question | I | Public-name inventory [rename-inventory.md](rename-inventory.md) (old → new, each row approved by the maintainer, D-35) and the DSR-MNT-05 search returning no stale names; review for internal names. Recorded in #35 step 9: every row of the inventory is in the code, and the name pins (`test_public_names.py`, `testPublicNames`) hold the new names; each step's internal renames were reviewed against the binding (#46 to #53) | Verified | — |
| DSR-MNT-03 *(new)* | SYS-33 | *(Per change)* Names shall not reuse built-in or standard-library function names | §3 | I, A | Review; linter where it reports it. Recorded in #35 step 4: `uv run ruff check --select A src tests` (flake8-builtins rules) is clean, and an Octave `exist` scan of every assigned name and argument in `matlab/toolbox/+ods` finds only the loop indices `i`, `j` (kept, D-33) and the Octave-only functions `rows`, `test` and `columns`. Octave does not know MATLAB-only functions, so these were checked by hand: `pad`, `head` and `distance` were renamed; `order` (Control System Toolbox; also the Python argument name) is kept. MATLAB's own `exist` has not been run. Neither check runs in CI | Partly verified | — |
| DSR-MNT-04 *(new)* | SYS-34 | *(Per change)* The header of every public function a change touches shall state units, array shapes and orientation, and the errors it raises | §4.1, §5, §9 | I | Review | Not implemented (#35 open) | — |
| DSR-MNT-05 *(new)* | SYS-34 | *(Per change)* Comments, docstrings, `docs/`, `README` files and examples shall refer only to identifiers that exist (except `CHANGELOG.md`, the deprecation shims kept under DSR-MNT-10 and their warning text), in the same change that renames them | #35 "update annotations, descriptions, instructions" | I, A | Search of the repository for each old name. Recorded in #35 step 9, for every old name in the inventory: besides `CHANGELOG.md`, the shims and their warning text, old names remain only in notes that say they still work through 0.7.x (`docs/how-to-use.md`, `matlab/README.md`, help text), in the rename records (`rename-inventory.md`, `decisions.md`, `PLAN.md`), in the frozen `docs/sqa.md` R1–R19 table, in the shared-case and golden test-data names kept by D-30, their generators and runner mappings, in internal local variables and viewer page-data keys, and as notation: the symbol `2/hp` of the short-window warning and the `u_rel` column heading that `ods transient` prints for a synthetic shock (kept so the printed output does not change) | Verified | — |
| DSR-MNT-06 *(new)* | SYS-35 | A public name (command-line option, Python function or argument, MATLAB function or name-value pair, output file, column or key, input-file column or key) shall change only with a `CHANGELOG.md` entry that maps each old name to the new one and a version bump (0.x: a breaking change bumps the minor version) | Downstream users and scripts break silently otherwise | I, T | `CHANGELOG.md`, `python/pyproject.toml`; the name pins `test_cli_options`, `test_result_fields`, `test_documented_function_signatures`, `test_truth_npz_keys`; `testPublicNames` (fail when an output key, CSV header, command-line option, result field or documented signature changes without the test being updated; MATLAB options and input-file names are not pinned). Recorded in #35 step 9: the 0.7.0 entry of `CHANGELOG.md` maps every renamed name, and the version is 0.7.0 | Verified | — |
| DSR-MNT-07 *(new)* | SYS-36 | A change made for readability shall not change numerical results: every existing test and shared case shall pass with unchanged tolerances and values; tests and cases may change only to follow a renamed name | [CODING_STANDARDS.md](../../CODING_STANDARDS.md) §8, §9 (structure separate from behaviour) | T | Full Python and MATLAB suites. Recorded for #35: #44 to #53 each passed both suites, MATLAB on real MATLAB in CI, with unchanged values and tolerances, and their outputs were compared with `main`; step 9 changes no behaviour (one internal output-variable rename) and passes the same required checks (#54); `testdata/data` and `testdata/cases` are byte-identical to v0.6.0 | Verified | — |
| DSR-MNT-08 *(new)* | SYS-37 | Python code shall pass `ruff check` with no new warnings | Language binding; CI gate | T | `tests.yml` lint step | Verified | — |
| DSR-MNT-09 *(new)* | SYS-33 | Public names shall say what the quantity is and, where it has one, its unit, in the same way in Python and MATLAB (each in its binding's style), so that a user can tell from the name what an input, option or output holds | D-14: #35 covers public as well as internal names | I | Public-name inventory [rename-inventory.md](rename-inventory.md) (old → new, each row approved by the maintainer, D-35) and the DSR-MNT-05 search returning no stale names. Recorded in #35 step 9: every row of the inventory is in the code, and the name pins (`test_public_names.py`, `testPublicNames`) hold the new names; each step's internal renames were reviewed against the binding (#46 to #53) | Verified | — |
| DSR-MNT-10 *(new)* | SYS-35 | After a public name is renamed, `ods` shall still accept the old name for one minor version, with a deprecation warning that names the new one, and shall stop accepting it in the next minor version. For an output name (result-file key, CSV column, output file name), the outputs shall carry both the old and the new name for that minor version, and `CHANGELOG.md` shall announce the removal in the next one | D-15, D-19: users get one release to update scripts and test folders | T | Python keywords, result fields, `Results` and `export` (#35 step 6): `test_old_spectral_result_fields_warn_and_alias_the_new_ones`, `test_old_transient_result_fields_warn_and_alias_the_new_ones`, `test_old_peak_fields_warn_and_alias_the_new_ones`, `test_old_event_fields_warn_and_alias_the_new_ones`, `test_old_names_are_not_dataclass_fields`, `test_old_field_names_work_as_constructor_keywords`, `test_old_module_names_warn_and_are_the_new_objects`, `test_old_export_still_writes_the_same_files`, `test_old_band_keyword_warns_and_gives_the_same_result`, `test_old_run_transient_keywords_warn_and_give_the_same_result`, `test_old_and_new_keyword_together_is_an_error` (`python/tests/test_deprecated_names.py`: each old name warns, names the new one and gives the same result). MATLAB options, result-struct fields and `ods.integrateAccel` (#35 step 7): `testDeprecatedNames` (each old option warns with `ods:deprecated:<old>` and gives the same result, old and new together is an error, every old field equals its new one, the old function forwards; MATLAB's old result fields are copies, read-only in effect, per D-29). Command-line options and NPZ/MAT keys (#35 step 8): `test_old_cli_option_warns_and_sets_the_new_option`, `test_old_and_new_cli_option_together_is_an_error`, `test_old_cli_options_give_the_same_outputs`, `test_old_npz_keys_hold_the_new_keys_values`, `test_shock_truth_keeps_u_rel_and_a_truth_file_with_only_u_rel_still_compares` (an old option warns on stderr and sets the new one; old and new key hold the same values), and `testDeprecatedNames` for the MAT keys. Removal in 0.8.0: not yet | Partly verified | — |
| DSR-MNT-11 | SYS-37 | The export code and the camera code shall be the same in both viewers | One implementation to review (DRY) | T | `test_the_export_code_is_the_same_in_both_viewers`, `test_camera_code_is_the_same_in_both_viewers` | Verified | R19 |

### 3.18 Documentation and demos (DOC)

| ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID |
|---|---|---|---|---|---|---|---|
| DSR-DOC-01 | SYS-38 | The demo viewers in `docs/demo/` shall carry the current script of the viewer they were built with and a matching Content-Security-Policy | Demos must not lag the tool | T | `test_the_demo_viewers_are_present`, `test_demo_viewer_carries_the_current_template_script` | Verified | R15 |
| DSR-DOC-02 | SYS-38 | Generated documentation figures shall match what their generator produces now, be static (no script, no links) and be referenced from the docs | Same | T | `test_transient_svd_figure_is_current`, `test_transient_svd_figure_is_referenced_and_safe` | Verified | R15 |
| DSR-DOC-03 *(new)* | SYS-39 | The documentation shall state the verified accuracy and the assumptions and limits of each method | N-11 "with their stated accuracy and limits" | I | [method.md](../method.md) "Validation", "Assumptions and limits"; inspected in the Baseline 1 pull request (D-21) | Verified | — |
| DSR-DOC-04 *(new)* | SYS-40 | The documentation shall take a new user from installation to a viewer of example data without other help | MOE-4 (time TBD) | D | [how-to-use.md](../how-to-use.md) §1–2; not yet tried by a new user | Implemented, unverified | — |
| DSR-DOC-05 *(new)* | SYS-41 | Every loader error shall be listed in the documentation with its cause and fix | Users fix their own setup | I | [data-format.md](../data-format.md) "Validation the loader performs"; [how-to-use.md](../how-to-use.md) §8 | Implemented, unverified | — |
| DSR-DOC-06 *(new)* | SYS-30 | The documentation shall list what one implementation offers and the other does not | Users choose their environment (N-10) | I | Spread over README, data-format, sqa §6 | Implemented, unverified | — |
| DSR-DOC-07 *(new)* | SYS-10 | The documentation shall tell users to set up a MIMO test as field data: one `role=reference` channel and no control | D-08; without it a user cannot know how to use the interim path | I | None | Not implemented | — |

## 4. Gap report

Counts: 41 system requirements, 150 detailed requirements.

| Status | SYS | DSR |
|---|---:|---:|
| Verified | 16 | 93 |
| Verified (Py) | 10 | 28 |
| Verified (Py), MATLAB gap | 1 | 2 |
| Partly verified | 5 | 8 |
| Implemented, unverified | 5 | 7 |
| In progress | 0 | 0 |
| Not implemented | 4 | 12 |

### 4.1 Needs with no requirement

None: N-01 to N-19 each have at least one system requirement. N-C1 is a candidate and has none by
decision (D-03, D-08). Weakly covered:

| Need | Gap |
|---|---|
| N-19 | SYS-09 is not implemented (DSR-FLD-07 to DSR-FLD-10) |
| N-12 | SYS-31 is not implemented; MATLAB has no version number to record (TBD-3) |
| N-18 | Only lint, coverage and the single-source viewer checks are in force (SYS-37); #35: SYS-36 is verified, SYS-33 and SYS-35 partly (DSR-MNT-03, DSR-MNT-10), SYS-34 is not implemented (DSR-MNT-04) |
| N-14 | SYS-24 is verified in both languages except DSR-TRN-14, which MATLAB tests in part, and MATLAB's CSV rows between the first and last (DSR-CHK-02, DSR-CHK-07) |
| N-15 | No test runs a viewer in a real browser (DSR-OUT-03 partly verified); DSR-OUT-08 asserts only the GIF button's state |
| N-06, N-19 | SYS-10 (MIMO as field data) has no documentation yet (DSR-DOC-07) |

### 4.2 Requirements with no verification yet

| Detailed requirement | Why |
|---|---|
| DSR-FLD-07, DSR-FLD-07a to DSR-FLD-07c, DSR-FLD-08 to DSR-FLD-10, DSR-PROV-01 to DSR-PROV-03, DSR-MNT-04, DSR-DOC-07 | Not implemented (12) |
| DSR-PEAK-04 | 3 Hz rule has no isolating test |
| DSR-IF-06 | No test for "Channels in time data but not in channels.csv" or "nodes missing from geometry.csv" (grep of both suites) |
| DSR-FLD-11, DSR-DOC-04 | Need a demonstration (a MIMO example; a new user) |
| DSR-PLAT-07, DSR-DOC-05, DSR-DOC-06 | Inspection not yet recorded in a pull request |
| DSR-PEAK-02, DSR-PEAK-03, DSR-OUT-03, DSR-OUT-08, DSR-IF-07, DSR-CHK-08, DSR-MNT-03, DSR-MNT-10 | Partly verified |

**Known escapes from SYS-22 (D-18).** The memory limit applies to the size the input declares.
These are outside it and accepted as known gaps (`docs/sqa.md` R12, §6):

- a crafted compressed MAT file can use more memory than it declares;
- a `.mat` `channels` cell is not size-bounded;
- `truth.mat` is not size-bounded;
- GNU Octave reads a MAT file in full to list it, so there the check comes after reading.

### 4.3 Tests that trace to no requirement

Every test function in `python/tests/test_*.py` (214 functions) and every test in
`matlab/tests/run_tests.m` (30) is named in section 3. In the R1–R19 table of `docs/sqa.md` §4 all
Python tests were traced (some through their file name only), but **16 of the 26 MATLAB tests that
existed then were not named**: `testSdofH1`, `testSpectraErrors`, `testRelativeTransmissibility`,
`testDisplacementUnits`, `testMpcMac`, `testRigidBodyProjector`, `testNodeProjectors`,
`testParseDirection`, `testFindPeaksPlateau`, `testFindPeaksBandEdge`, `testSplitCsvLine`,
`testSkewedControl`, `testExcitationAxis`, `testSynthModel`, `testModalTransmissibility`,
`testEndToEndSynthetic`. They are traced here.

### 4.4 Requirements verified in Python only

Status "Verified (Py)" (28) or "Verified (Py), MATLAB gap" (2).

| Group | Detailed requirements | Reason |
|---|---|---|
| Accuracy oracles | DSR-PEAK-05, DSR-ACC-01 to DSR-ACC-03, DSR-TRN-04 to DSR-TRN-06, DSR-TRN-17 | Benchmarks are Python-only; MATLAB parity rests on the shared cases (DSR-PLAT-05) |
| Input checks, MATLAB gap | DSR-CHK-02, DSR-CHK-07 | MATLAB checks the first and last CSV data rows for the right number of values; `dlmread` reads a short row or an empty field between them as 0 |
| Input checks, untested in MATLAB | DSR-SAFE-03 | MATLAB has the size limit; no MATLAB test |
| Setup checks tested in part in MATLAB | DSR-FLD-05, DSR-MC-08, DSR-TRN-14 | The MATLAB tests leave out one or more listed cases (the rows say which) |
| Loader details | DSR-SPEC-02, DSR-IF-03 to DSR-IF-05 | No MATLAB test |
| Feature details | DSR-PEAK-06, DSR-FLD-03, DSR-FLD-04, DSR-MC-05, DSR-MC-07, DSR-MC-09, DSR-TRN-10, DSR-TRN-11, DSR-TRN-15, DSR-TRN-18, DSR-OUT-02 | Covered in MATLAB only through the shared cases, if at all; DSR-MC-07 in part |

### 4.5 Other findings

| Item | Issue | Suggested action |
|---|---|---|
| MATLAB version | The toolbox has no version number (no `Contents.m` version line or equivalent) | Needed before DSR-PROV-01 can be met in MATLAB (TBD-3) |
| D-14 "Affects" | Names DSR-MNT-01 to 09 and a "Phase 3 inventory"; the public-name rows are DSR-MNT-01, -02, -09 and -06, -10, and the inventory is the verification artefact of SYS-33 | None here; decisions are not edited. A later entry can correct it if needed |

The `docs/sqa.md` R18 limit (D-12) and the re-keying of `docs/sqa.md` §4 (frozen, D-20) are done.

## 5. Mapping from R1–R19

| Old | System | Detailed |
|---|---|---|
| R1 | SYS-01, SYS-24 | DSR-SPEC-01, DSR-SPEC-02 (SYS-01); DSR-SPEC-03 (SYS-24) |
| R2 | SYS-02, SYS-03, SYS-25 | DSR-VIEW-01 (SYS-02); DSR-VIEW-04 (SYS-03); DSR-VIEW-02, DSR-VIEW-03 (SYS-25) |
| R3 | SYS-04 | DSR-VIEW-06 |
| R4 | SYS-03, SYS-04, SYS-06, SYS-07, SYS-25 | DSR-VIEW-05 (SYS-03); DSR-VIEW-07 (SYS-04); DSR-PEAK-07 (SYS-06); DSR-ACC-04, DSR-PEAK-08 (SYS-07); DSR-VIEW-08 (SYS-25) |
| R5 | SYS-05 | DSR-PEAK-01 to DSR-PEAK-05 |
| R6 | SYS-20, SYS-25 | DSR-IF-01 to DSR-IF-04 (SYS-20); DSR-IF-05, DSR-IF-06 (SYS-25) |
| R7 | SYS-06, SYS-17 | DSR-OUT-01, DSR-IF-07 (SYS-17); DSR-PEAK-06 (SYS-06); two of its tests also verify DSR-VIEW-01 and DSR-ACC-01 |
| R8 | SYS-07 | DSR-ACC-01 to DSR-ACC-03 |
| R9 | SYS-29, SYS-30 | DSR-PLAT-04 (SYS-29); DSR-PLAT-05 (SYS-30) |
| R10 | SYS-28 | DSR-SYN-01, DSR-SYN-03, DSR-SYN-04 |
| R11 | SYS-30 | DSR-PLAT-06 |
| R12 | SYS-18, SYS-21, SYS-22, SYS-23 | DSR-SAFE-01, -02, -04, -05 (SYS-21); DSR-SAFE-03 (SYS-22); DSR-SAFE-06 to -08, DSR-OUT-04 (SYS-23); DSR-OUT-03 (SYS-18) |
| R13 | SYS-24, SYS-26 | DSR-CHK-01 to DSR-CHK-06 (SYS-24); DSR-CHK-08 (SYS-26); DSR-CHK-07 added by D-05 |
| R14 | SYS-26, SYS-27, SYS-28 | DSR-CLI-01 (SYS-27); DSR-CLI-02, DSR-CLI-03 (SYS-26); DSR-SYN-01, -02, -05 (SYS-28) |
| R15 | SYS-38 | DSR-DOC-01, DSR-DOC-02 |
| R16 | SYS-08, SYS-24, SYS-25 | DSR-FLD-01 to DSR-FLD-04 (SYS-08); DSR-FLD-05, DSR-FLD-06 (SYS-25); DSR-CHK-04 (SYS-24) |
| R17 | SYS-11, SYS-25 | DSR-MC-01, DSR-MC-03 to -07, DSR-MC-09 (SYS-11); DSR-MC-02, DSR-MC-08, DSR-FLD-06 (SYS-25) |
| R18 | SYS-12 to SYS-17, SYS-22, SYS-24, SYS-26 | DSR-TRN-01 to -03, -07 to -11 (SYS-12); DSR-TRN-12 (SYS-13); DSR-TRN-04 to -06 (SYS-14); DSR-TRN-16 to -21 (SYS-15); DSR-TRN-13, -22 (SYS-16); DSR-OUT-02 (SYS-17); DSR-TRN-15 (SYS-22); DSR-TRN-14 (SYS-24); DSR-CLI-04 (SYS-26) |
| R19 | SYS-18, SYS-19, SYS-37 | DSR-OUT-03, -08, -12 to -16 (SYS-18); DSR-OUT-05 to -07, -09 to -11 (SYS-19); DSR-MNT-11 (SYS-37) |

New, with no R parent (each marked *(new)* in section 3): system requirements SYS-09, SYS-10,
SYS-31 to SYS-36 and SYS-39 to SYS-41 (SYS-24, SYS-29, SYS-30 and SYS-37 mix new and old
children); detailed requirements DSR-FLD-07, DSR-FLD-07a to DSR-FLD-07c, DSR-FLD-08 to DSR-FLD-11,
DSR-CHK-07, DSR-PLAT-01 to DSR-PLAT-03, DSR-PLAT-07, DSR-PROV-01 to DSR-PROV-03, DSR-EVID-01 to
DSR-EVID-04, DSR-MNT-01 to DSR-MNT-10, DSR-DOC-03 to DSR-DOC-07.

## 6. TBD and TBR

The single open-items table for `docs/se/` (it also holds the needs and MOE items formerly in
[needs.md](needs.md)).

| ID | Item | Open point | Owner | Due |
|---|---|---|---|---|
| TBD-1 | DSR-OUT-03; MOE-7 | Browsers a viewer must work in | Maintainer | Before the next release |
| TBD-2 | DSR-DOC-04; MOE-4 | Time target for a new user to reach a viewer | Maintainer | At the first colleague onboarding, or the next release, whichever is first |
| TBD-3 | DSR-PROV-01 | Where the MATLAB toolbox's version number lives | Maintainer | Before the D-04 pull request |
| TBD-4 | DSR-FLD-07c | How the channel table marks table or fixture channels, and the rule that picks the extreme-corner and centre channels | Maintainer | Before the D-07 pull request |
| TBD-6 | MOE-1, MOE-2, MOE-9 | Targets for real measured data | Maintainer | When a real data set is available |
| TBD-7 | MOE-8 | Measure and target for reviewability | Maintainer | Before the first #35 pull request |
| TBD-8 | N-C1 | Accept or reject the MIMO candidate need | Maintainer | When the literature survey on issue #33 is complete |
| TBR-3 | DSR-FLD-10 | Page-size limit (MB), and the number of channels and of candidate references it applies to | Maintainer | Before the D-07 pull request |

Resolved, IDs not reused: TBD-5 (the CI job is the record, D-39), TBR-8 (MATLAB refuses, with a user opt-in, D-40), TBR-9 (PR #38 merged, D-17), TBR-1 (candidate set, D-11), TBR-2 (peaks re-picked, D-13), TBR-4 (how
CSV and HTML record provenance, D-10), TBR-5 (input hash, D-10), TBR-6 (SDOF limit, D-12), TBR-7
(scope of #35, D-14); MOE-5 (closed by SYS-31, D-04).
