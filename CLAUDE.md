# Project instructions for Claude Code

## Mandatory independent review (every non-trivial change, no prompt needed)

**If you were spawned as a reviewer or other subagent, skip this section: spawn no further agents
and just report your findings.**

Before reporting any non-trivial work in this repo as done, and before committing, pushing, or
merging it, have a **separate reviewer agent** go over it. This applies to code, tests, CI
workflows, configuration and behaviour-changing docs alike. Skip it for typo or formatting fixes,
or when the user says to skip it. Your own lint/test runs are necessary but are not the review.

1. Spawn a fresh, read-only reviewer with the Agent tool (general-purpose). It starts with no
   context, so the prompt must be self-contained: what the change is for, the files changed
   (`git status` / `git diff`), constraints it cannot see (see below), what to check, and the
   output format. What to check includes compliance with `CODING_STANDARDS.md` and the language
   binding below (its end-of-file checklist). Tell it not to edit, commit or push.
2. Ask for a prioritized list (blocker / should-fix / nit) with file:line, a concrete failure
   scenario and a suggested fix, plus what it verified versus assumed.
3. Check each finding against the files yourself, fix the real ones, and re-run lint and tests.
   If the fixes are more than trivial, have the reviewer look at them too.
4. In the final report, say what the reviewer found and what you changed. Do not merge with an
   unreviewed change.

A reviewer finding is the agent's report, not the user's approval of anything.

## Coding standards

All code follows [`CODING_STANDARDS.md`](CODING_STANDARDS.md) (must / should / may, section 10 for
deviations, checklist at the end). Section 9 governs existing code: new code complies fully;
changed code meets the substantive rules (headers, units and numerics, checking, tests); untouched
code is not reformatted or renamed; bringing a file up to standard is its own change.

### Language binding

The standards leave these choices to the project:

| Topic | Python (`python/src/ods/`) | MATLAB (`matlab/toolbox/+ods/`) |
| --- | --- | --- |
| Layout (standards §2) | Source `src/ods/`, tests `tests/` | Source `toolbox/+ods/`, tests `tests/` |
| Runtime | Python 3.11+ (CI: 3.11, 3.14) | MATLAB and GNU Octave 7+: plain syntax only (char/cellstr, no `arguments` blocks), as Octave runs the suite in CI |
| Naming | `snake_case` functions and variables, `PascalCase` classes, `UPPER_CASE` constants; private helpers start with `_` | `lowerCamelCase` functions (constants such as `G0` and established acronyms such as `mac` excepted), one public function per file in `+ods`; local functions for private helpers |
| Unit suffix (§3) | Lower-case `_<unit>`, as the code already does: `min_spacing_hz`, `pulse_ms`, `disp_mm`, `t_s` | Camel-case suffix, as the code already does: `minSpacingHz`, `normMm`, `rigidCutoffHz` |
| Headers (§4.1) | Docstring with a one-line summary; new public functions use NumPy-style sections (`Parameters`, `Returns`, `Raises`, `Examples`, `References`, `Notes` for assumptions and side effects). Type hints on every public signature | H1 line `%NAME Summary.` then a `%` help block; new public functions list the §4.1 fields (`Inputs:`, `Outputs:`, ...) |
| Line length | 150 (`ruff format` setting) | Aim for 150 on new or changed lines; existing longer lines are left alone |
| Header for a changed function (§4.1, §9) | Existing headers are short prose. When changing a public function, make its header cover the §4.1 content that matters (units, shapes, errors) in the file's existing style; the full section format is required only for new functions | Same, using the file's existing `%` block style |
| Linter (§10) | `uv run ruff check .` from `python/` (CI gate); no new warnings | MATLAB Code Analyzer (`checkcode` / `codeIssues`, not gated in CI) when MATLAB is available (the dev container has only Octave, which lacks it); otherwise say in the PR that it was not run. New suppressions use `%#ok<ID>` with a reason |
| Tests (§7) | pytest in `python/tests/`, from `python/`: `uv run pytest` | Plain-assert test function added to the list in `matlab/tests/run_tests.m` (exposed to `matlab.unittest` by `OdsSuite`): `addpath('matlab/tests'); run_tests` for a quick run, `run_all_tests` for what CI runs |
| Cross-language (§4 DRY) | A behaviour change made in one language is made in the other, or the gap is recorded in `CHANGELOG.md`. Numerical behaviour shared by both is pinned by a case in `testdata/cases/` with a stated tolerance | Same |
| Changelog (§8) | `CHANGELOG.md`, newest version first | Same file |

## Specialist agents

Project agents live in `.claude/agents/` (committed, so every contributor gets them). They advise
and draft; they do not replace the mandatory independent review above. Use them when the task
matches:

| Agent | Use it for |
| --- | --- |
| `numerical-verification` | Designing or reviewing tests that the numbers are right: oracles, tolerances and their basis, shared cases in `testdata/`, verification evidence for `docs/sqa.md`. For a change to numerical results, also run it as a second reviewer (read-only, prompted as in step 1 above) |
| `legacy-code-expert` | Changing or refactoring code that has no tests around it: characterization tests first, structure separate from behaviour |
| `modernization-planner` | Package-level restructuring or porting, e.g. keeping the Python and MATLAB versions at parity, retiring or replacing components |
| `systems-engineer` | Requirements, interfaces and verification planning, e.g. `docs/se/` (needs, requirements, decisions), the traceability table in `docs/sqa.md`, data-format interfaces |

A specialist spawned as a subagent follows the subagent rule at the top of this file (no further
agents). Its output is advice: check it against the files before acting on it. The
agents have no `tools:` restriction, so tell them explicitly when they must not edit. If the same
agents are also installed as personal plugins, the copies in `.claude/agents/` are the project's
reference version.

## Facts a reviewer or contributor needs

- The `main` ruleset requires a PR and the checks named exactly `Python 3.11 (ubuntu-latest)`,
  `Python 3.14 (ubuntu-latest)`, `Python 3.14 (windows-latest)` and
  `MATLAB tests (MATLAB, ubuntu-latest)`. Do not rename the jobs or matrix in
  `.github/workflows/tests.yml` and `.github/workflows/matlab.yml`.
- Layout: `python/` (package, `pyproject.toml`, `uv.lock`, tests), `matlab/` (`toolbox/` is what users install, `tests/`), and `testdata/` shared by both. Run `uv` commands from `python/`.
- Shared language-neutral test cases live in `testdata/cases/` (see `testdata/README.md`).
- Package manager is `uv` (pinned in CI); keep `python/uv.lock` changes minimal. Its `revision` line is whatever the
  pinned uv writes (`version:` in `.github/workflows/tests.yml`, mirrored in `badges.yml`): do not edit it by hand, and
  expect the first rewrite by the pinned uv to change it (3 to 5). Regenerate the lock with that uv version. A Dependabot
  lock is accepted as written; CI's `uv sync --locked` checks the packages, not the `revision` line.
- Quality gates and the SQA approach are described in `docs/sqa.md`. Needs, ConOps, decisions and
  requirements (system `SYS-nn`, detailed `DSR-<area>-<nn>`) are in `docs/se/`. When behaviour
  changes, update `docs/se/requirements.md` (the verification matrix of record; the R1–R19 table in
  `docs/sqa.md` §4 is frozen) in the same PR. A new need, a change to a system requirement,
  loosening a verified limit, deleting a detailed requirement, or changing the input format
  (`docs/data-format.md`) or the output names (`docs/how-to-use.md` §5, §7) needs a decision
  accepted by the maintainer in `docs/se/decisions.md` (D-20); a reviewer's finding is not that.
- Text files use LF (`.gitattributes`). Commit messages follow conventional commits.
