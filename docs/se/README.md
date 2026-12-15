# Systems engineering baseline

A lightweight systems-engineering (SE) baseline retrofitted onto `ods`. It says what the tool is
for and who it serves, so that every requirement, and the tests that verify it, can be traced back to a reason
(verification matrix of record: [requirements.md](requirements.md); history: [`docs/sqa.md`](../sqa.md) §4). The maintainer has accepted the needs (D-09), the ConOps (D-21) and the
requirements (D-16, clarified by D-18 and D-22).

**Baseline 1** (D-21) = needs (D-09), ConOps (D-21) and requirements (D-16, as clarified by
D-18 and D-22), at the merge commit of the pull request that adds `docs/se/`. Changes after it follow the
change rule in [requirements.md](requirements.md#1-conventions) (D-20).

| Document | Contents | Status |
|---|---|---|
| [needs.md](needs.md) | Stakeholder needs (N-xx) and measures of effectiveness (MOE-x) | Accepted (D-09); MOE targets partly TBD |
| [conops.md](conops.md) | Concept of operations: scope, non-goals, users, scenarios, inputs and outputs, constraints | Accepted (D-21) |
| [requirements.md](requirements.md) | System requirements (SYS-nn, tracing to needs) and detailed requirements (DSR-xxx, each with one SYS parent and its verification); gap report; mapping from R1–R19. The verification matrix of record (D-20) | Accepted (D-16, D-18) |
| [decisions.md](decisions.md) | Decision log (D-xx) | Maintained |
| [rename-inventory.md](rename-inventory.md) | Approved old → new names for issue #35 and the rules behind them; the verification artifact for DSR-MNT-01, DSR-MNT-02 and DSR-MNT-09 | Accepted (D-35) |

## How the documents relate

```
needs.md (N-xx, MOE-x)                 decisions.md (D-xx)
  -> requirements.md §2: system requirements (SYS-nn, each with parent N-xx; approved by the maintainer)
    -> requirements.md §3: detailed requirements (DSR-xxx, each with one SYS parent, a method and tests)
        (each row names its tests: requirements.md is the verification matrix of record, D-20)
      -> CI evidence (junit.xml, verification_metrics.json, provenance.json; docs/sqa.md §2)
conops.md: the scenarios that validation (not only verification) is judged against
docs/data-format.md: the input interface definition (used as the ICD, see below)
```

The existing R1–R19 in `docs/sqa.md` are verification-side requirements written after the code.
They are re-parented in `requirements.md` (mapping R -> SYS and DSR in its section 5). The R1–R19
table in `docs/sqa.md` §4 is frozen as a historical mapping (D-20); `docs/sqa.md` keeps the CI
evidence and change control and points to `requirements.md` for the matrix.

## Tailoring note

### System of interest and boundary

The system of interest is the `ods` software: both implementations (Python package
`python/src/ods/` with the `ods` command line, and the MATLAB toolbox
`matlab/toolbox/+ods/`), the HTML viewers they generate, the shared test cases in
`testdata/cases/`, and the user documentation in `docs/`.

| Inside the boundary (designed here) | Outside: external interface |
|---|---|
| Loading and checking a test folder | **Input test folder**: `test.json`, time file (CSV, MAT, NPZ), `geometry.csv`, `channels.csv`, `lines.csv`, written by the user or exported from a data-acquisition system or vibration controller ([data-format.md](../data-format.md)). Treated as untrusted |
| Spectral ODS (`ods run`, `ods.process`), time-domain ODS (`ods transient`, `ods.processTransient`), synthetic test generator (`ods synth`) | **Users**: command line, Python or MATLAB function calls |
| Output files: CSV, NPZ / MAT, HTML viewers | **Downstream tools**: spreadsheets, Python/MATLAB scripts, modal-fit tools, report authors |
| Viewer page script (embedded in each HTML file) | **Web browser** that opens the viewer, offline, no network |
| Shared test cases and the two test suites | **Runtimes**: Python 3.11+ with numpy and scipy; MATLAB (base product); GNU Octave 7+ (CI only, a rough check of the MATLAB code, D-06); Node (CI only, for viewer tests) |
| Documentation and demo viewers | **GitHub**: repository ruleset, Actions CI, releases with the evidence bundle |

The data-acquisition system, the vibration controller, the shaker and the test article are
outside the boundary: `ods` starts from recorded, exported time histories.

### Stakeholders

| Role | Relationship to the system | Main concerns |
|---|---|---|
| Maintainer | Sole developer and approver; also a user | Correct numbers, low maintenance effort, parity between Python and MATLAB, readable code (issue #35) |
| Colleague users | Run `ods` on their own shaker or field data, in Python or MATLAB | Easy setup from their exported data, clear errors, trustworthy shapes, outputs that go into reports |
| Public GitHub users | Find, install and evaluate the tool without contact with the maintainer | Quick start, documentation, stated validation and limits, safe handling of input from others |
| Readers of results | Review reports, viewers or decisions based on the output; do not run the tool | How far to trust a shape, what it was computed from, viewing it without installing anything |

### Lifecycle stage

Existing system being formalized, in development at 0.x (0.6.0 released 2026-12-04). The code,
tests, CI evidence and change control already exist (`docs/sqa.md`); the needs side does not.

### Rigor level: Light, plus a verification matrix and a decision log

Chosen by the maintainer. Justification:

| Factor | Situation | Effect on rigor |
|---|---|---|
| Consequence of failure | Exploratory: results inform engineering judgement and are always checked against other evidence; not safety-critical (`docs/sqa.md`) | Light |
| Team and approval | Single maintainer; no external customer, contract or approver | Light; no formal gates |
| Users beyond the author | Colleagues and the public rely on the numbers | Adds a verification matrix (already in `docs/sqa.md` §4) |
| Two implementations, many design choices | Choices (H1 reference, peak picking on unscaled T, SVD on by default) need to stay visible | Adds a decision log |

### Artifacts kept, dropped or deferred

| Artifact | Decision | Reason |
|---|---|---|
| Stakeholder table and needs list | Kept | Gives each requirement a parent |
| Measures of effectiveness (MOEs) | Kept, short | States what "solved" means to users; targets mostly TBD |
| ConOps | Kept, short | Fixes scope and non-goals so features (e.g. issue #33) can be judged against them |
| Requirements table with verification method | Kept (`requirements.md`) | Core of Light rigor |
| Verification matrix (RVTM) | Kept, in `requirements.md` §3 (D-20) | Each detailed requirement names its tests and status; the R1–R19 table in `docs/sqa.md` §4 is frozen as a historical mapping, so there is one matrix |
| Decision log | Kept (`decisions.md`) | Seeded from `PLAN.md`, `SQA-PLAN.md` and PR descriptions |
| Interface control document | Not a separate file | `docs/data-format.md` already defines the input interface; output files are defined in `docs/how-to-use.md` §5 and §7 |
| Validation plan | Deferred | No real measured data yet (`docs/sqa.md` §6); one scenario-based check per ConOps scenario when data exists |
| Risk register | Dropped | Known gaps in `docs/sqa.md` §6 cover it at this scale; revisit if users or consequence grow |
| MOPs and TPMs tracked over time | Dropped | `verification_metrics.json` already records benchmark errors against limits per run |
| Formal trade studies | Dropped | Choices go in the decision log with options and rationale; no weighted scoring |
| Functional decomposition, allocation, N² matrix | Dropped | Small codebase; the module list in the README serves |
| Formal review gates (SRR, PDR, CDR, ...) | Dropped | Pull request, CI gates and reviewer agent serve; one maintainer read-through when `requirements.md` is first baselined |
| Configuration and change control | Kept as is | Already defined in `docs/sqa.md` §3 |
| Glossary | Kept, short | `requirements.md` §1 defines the terms the requirements use; `docs/method.md` notation covers the rest |
