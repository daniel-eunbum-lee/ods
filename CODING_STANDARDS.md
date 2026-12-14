# Coding Standards

These standards apply to all code in this project, in any programming language. They are written for engineers and scientists who write code as part of their work, not for professional software developers. The goal is code that is correct, understandable and reproducible, not perfect software.

They are based mainly on two widely cited papers for researchers who write software, with a few rules from safety-critical practice and from engineering experience. Tags show the source of each rule:

| Tag | Source |
| --- | --- |
| `[GE]` | Wilson et al., "Good Enough Practices in Scientific Computing," *PLOS Computational Biology*, 2017 |
| `[BP]` | Wilson et al., "Best Practices for Scientific Computing," *PLOS Biology*, 2014 |
| `[P10]` | Holzmann, "The Power of 10: Rules for Developing Safety-Critical Code," *IEEE Computer*, 2006 (adapted from C to any language) |
| `[Eng]` | Engineering practice: units, numerics, documentation and legacy code |

Language-specific choices (naming case, line length, documentation format, linter, test framework) are set in the project's language binding, usually in `CLAUDE.md`.

| Word | Meaning |
| --- | --- |
| **must** | Required. A deviation needs a written reason (section 10). |
| **should** | Expected. Deviate only with a good reason. |
| **may** | Optional. Use judgment. |

---

## 1. Principles `[BP]`

1. **Write code for people, not computers.** Someone else, or you in a year, must be able to read it and trust it.
2. **Let the computer do the work.** Automate anything repeated: builds, test runs, figure generation, report tables.
3. **Make small changes.** Work in small steps, checking each one before moving on.
4. **Don't repeat yourself.** Every formula, constant and rule lives in exactly one place.
5. **Plan for mistakes.** Use input checks, assertions and automated tests to catch errors early.
6. **Correct first, fast later.** Optimize only after the code works and is tested, and only where measurement shows it's slow.
7. **Document purpose and design, not mechanics.** Explain what the code is for and why it works this way; the code itself shows how.

## 2. Project organization `[GE]`

- Each project **should** live in its own folder under version control, with a predictable layout:

  ```text
  README       purpose, how to run, dependencies, contacts
  src/         source code
  tests/       automated tests and small test data
  data/raw/    original input data, never modified
  results/     generated outputs, reproducible from code and raw data
  docs/        design notes, references, user guide
  ```

- Raw data **must** be kept unchanged. All processing **must** be done by code, so results can be regenerated.
- The README **must** say what the project does, how to run it, and what it depends on.
- Required tools, libraries and versions **must** be recorded so results can be reproduced.

## 3. Writing code

### Structure

- Every program and file **must** begin with a short comment explaining what it does and how to use it. `[GE]`
- Break programs into functions, each with one clear purpose. `[GE]`
- Functions **should** fit on one printed page (about 60 lines). `[P10]` A function implementing one published algorithm **may** be longer if splitting it would scatter one coherent derivation. `[Eng]`
- Remove duplication: when the same logic appears twice, make it one function. `[GE]`
- Keep computation separate from file input/output, plotting and user interface code, so the computation can be tested on its own. `[Eng]`
- Keep control flow simple. Avoid clever constructs, and avoid running code built from strings at run time. `[P10]`

### Names

- Use meaningful names for functions and variables. `[GE]`
- Physical quantities **must** carry their units in the name when the units aren't otherwise clear (`duration_s`, `peakAccel_g`, `freq_Hz`). `[Eng]`
- Short or symbol-like names **may** be used when they match a cited equation, with the reference in a comment. `[Eng]`
- Names **must not** reuse the names of built-in functions or standard library functions. `[Eng]`

### Data and dependencies

- Declare each variable in the smallest scope that works. Don't use global variables or shared workspaces to pass data; pass it as arguments. `[P10]`
- Keep the number of function arguments small. Group related settings into one settings structure. `[Eng]`
- Make dependencies explicit: what the code needs is stated in the README and passed in, not assumed. `[GE]`
- File paths **must not** be hard-coded as absolute paths; pass them in or read them from configuration. `[Eng]`
- Don't change behavior by commenting code in and out. Use a setting or option instead. `[GE]`
- Before writing something general (a filter, a fit, a file reader), look for a well-maintained library, and test it before relying on it. `[GE]`

## 4. Documentation `[GE, BP, Eng]`

### 4.1 Public function headers

Every function that other code or other people call **must** have a header, in the language's documentation-comment format, containing:

```text
<One-line summary: what it does, starting with a verb.>

<Optional paragraph: method, context, when to use it.>

Inputs:
  name    type and shape, units, valid range or allowed values
Outputs:
  name    type and shape, units
Errors:   conditions that raise an error
Side effects: files written, settings changed, figures created (or "None")
Example:  a minimal call that works
References: standard, paper, book (with equation or section numbers)
Assumptions / limitations: what the function does not handle
```

Small private helpers need only a one-line summary, plus inputs and outputs if they aren't obvious.

### 4.2 Comments

- Explain **why**, not what. Comments **must** be present for: non-obvious steps of an algorithm (tied to the reference's equations or sections), unit conversions, constants (with source and units), workarounds (with the reason), and deliberate deviations from these standards.
- Don't write comments that repeat what the code plainly says.
- Comments **must** be updated in the same change as the code they describe.
- Commented-out code **must not** be committed; version control keeps old versions.
- TODOs use the form `TODO(owner, YYYY-MM-DD): description`.

### 4.3 How much to annotate

| Kind of code | Expected annotation |
| --- | --- |
| Simple glue and small private helpers | Clear names; one-line summary |
| Ordinary logic | Public header; comments where intent isn't obvious |
| Numerical or engineering algorithm | Full header with references; comments tying each major step to the reference |
| Workaround or surprising behavior | Comment stating why, and what would remove it |

### 4.4 Examples

Provide a simple example or small test dataset that shows the code running end to end. `[GE]`

## 5. Units, data and numerics `[Eng]`

- Units **must** be stated at every interface: function headers, file formats, configuration, plot axes.
- Each module **should** use one consistent set of units internally, converting at its boundaries.
- Constants **must** be named, with units and source. No unexplained numbers in calculations.
- Array or matrix shape and orientation **must** be documented for inputs and outputs. Operations that depend on a dimension **should** state the dimension explicitly.
- Floating-point values **must not** be compared for exact equality; use a tolerance with a stated basis.
- Handling of missing values, not-a-number, infinities and empty inputs **must** be defined and documented.
- Random number generation **must** be seedable, so runs can be reproduced.
- Coordinate systems and sign conventions **must** be documented at interfaces.

## 6. Checking and errors `[BP, P10]`

- Public functions **must** check their inputs (type, shape, range) and fail with a clear message if they're invalid.
- Use assertions for conditions that should never happen if the code is correct. `[P10]`
- Check the results of operations that can fail (opening files, reading data, external calls). `[P10]`
- Error messages **must** state what went wrong, the offending value, and what was expected.
- Errors **must not** be silently ignored. Catch only what you can handle.
- Treat every warning from the linter, compiler or run time as something to fix or explicitly justify. `[P10]`
- Code **must not** leave changed global state behind (working directory, settings, open files), even on error. `[Eng]`

## 7. Testing `[BP, GE, Eng]`

- Code **should** have automated tests that anyone can run with one command.
- New functions **must** come with tests. A bug fix **must** start with a test that reproduces the bug.
- Run the tests after every change.
- Numerical tests **must** use tolerances with a stated rationale. Prefer independent references: analytical solutions, invariants, hand calculations, trusted reference results.
- Keep approved reference outputs (golden results) for representative real inputs, and compare against them to catch unintended changes.
- Characterization tests, which pin down current behavior rather than correct behavior, **must** be labeled as such.

## 8. Version control and collaboration `[GE, BP]`

- Everything written by hand (code, settings, documentation) **must** be under version control.
- Make small commits, each with one purpose and a message saying what changed and why.
- Refactoring (structure) and changes in behavior (features, fixes) **must** be in separate commits.
- Don't commit generated outputs, except approved reference results used by tests.
- Important changes **should** be reviewed by a second person. `[BP]`
- Changes to public interfaces, file formats or numerical results **must** be noted in the changelog.

## 9. Working on existing code `[Eng]`

- New files and new functions **must** follow these standards fully.
- Changed code **must** follow the substantive rules: headers (4.1), units and numerics (5), checking and errors (6), tests (7).
- For cosmetic rules (naming case, formatting), changed lines inside an existing file **should** match that file's existing style, so the file stays consistent.
- Code that isn't otherwise changing **must not** be reformatted or renamed as a side effect of other work.
- Public functions **must not** be renamed without finding and updating every caller.
- Bringing a file up to standard **must** be its own change, verified by tests that existed before the change.

## 10. Enforcement and deviations

- The linter named in the language binding **must** show no new warnings for new or changed code. A suppressed warning **must** have a comment saying why.
- A deviation from a **must** rule needs a comment at that point stating the rule and the reason. If the same deviation keeps coming up, propose a change to this document instead.

---

## Checklist for every change

- [ ] Each file starts with a comment saying what it does and how to use it (3)
- [ ] Functions have one purpose and fit on a page; no duplication (3)
- [ ] Names are meaningful and carry units; no globals or hard-coded paths (3)
- [ ] Public functions have complete headers; comments explain why; no commented-out code (4)
- [ ] Units stated at every interface; no unexplained constants; tolerances justified (5)
- [ ] Inputs checked; errors are clear and not ignored; warnings fixed (6)
- [ ] Tests added or updated, and all tests pass (7)
- [ ] Small commits; refactoring separate from behavior changes; untouched code not reformatted (8, 9)

## References

- G. Wilson, J. Bryan, K. Cranston, J. Kitzes, L. Nederbragt, T. K. Teal, "Good enough practices in scientific computing," *PLOS Computational Biology* 13(6): e1005510, 2017.
- G. Wilson et al., "Best Practices for Scientific Computing," *PLOS Biology* 12(1): e1001745, 2014.
- G. J. Holzmann, "The Power of 10: Rules for Developing Safety-Critical Code," *IEEE Computer* 39(6): 95–99, 2006.
- M. Feathers, *Working Effectively with Legacy Code*, Prentice Hall, 2004 (characterization tests, section 9).
