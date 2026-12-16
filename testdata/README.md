# Shared test data and cases

Language-neutral tests that both the Python (`python/`) and MATLAB (`matlab/`) implementations
must pass. Each language has one thin runner that reads the same files, so the two cannot drift:

| Language | Runner |
|---|---|
| Python | `python/tests/test_shared_cases.py` |
| MATLAB / Octave | `testSharedCases` in `matlab/tests/run_tests.m` |

```
testdata/
  cases/      one JSON spec per case: input folder, options, expected file, checks and tolerances
  data/       input test folders (ods data format, see docs/data-format.md) and golden outputs
  generate/   scripts that (re)create golden outputs; run with the Python environment
```

## Case format (`cases/*.json`)

| Field | Meaning |
|---|---|
| `id` | Unique name, shown in test reports |
| `description` | What the case verifies, and where the golden values come from |
| `input` | Test folder, relative to `testdata/` |
| `pipeline` | Optional: `"transient"` runs the time-domain pipeline; absent means the spectral one |
| `options` | Pipeline options. Spectral: `df` (Hz) and `band` (`[fmin, fmax]` Hz). Transient: `t0`, `t1` (s), `hp` (Hz), `n_events`, `min_spacing` (s). These are the names from before 0.7; the runners pass them to `band_hz`, `start_s`, `end_s`, `highpass_hz` and `min_spacing_s` (MATLAB `bandHz`, ...) |
| `expected` | Golden outputs (`.mat`, readable from both languages), relative to `testdata/` |
| `checks` | List of `{quantity, rtol, atol, atol_fullscale}`; `quantity` is a variable name in the golden file |

Every check uses the same rule, element by element (complex values compare by modulus of the difference):

```
|actual - expected| <= atol + atol_fullscale * max|expected| + rtol * |expected|
```

All three tolerances at 0 means exact equality (counts, peak bins). `atol_fullscale` absorbs
round-off in small elements that remain after cancellation (they differ between BLAS builds).
Arrays are compared as flat lists of numbers, so only the element count must match (a transposed
array of the same size is compared in a different order by the two languages and will fail).
NaN must appear in the same places, and an empty expected array passes. A case must have at
least one check. Every field is always present and in the same order, so MATLAB's `jsondecode`
returns a struct array.

## Adding a case

1. Put the input folder in `data/<name>/` and write the golden outputs (extend a script in `generate/`).
2. Add `cases/<name>.json`. A runner needs a new quantity only if it is not already one of
   the names both runners expose (`T`, `coh`, `Gbb`, `Gxx`, `T_rel`, `T_el`, `disp`, `disp_el`, `rigid_R`,
   `Gctrl`, `ctrl_scale`, `nfft`, `n_avg`, `f`, `peak_index`, `peak_f`, `peak_mpc`, `peak_coh`; for transient cases
   `tr_t`, `tr_disp`, `tr_acc_el`, `tr_disp_el`, `tr_table_disp`, `tr_event_index` (1-based), `tr_event_t`); add it to both.
   The golden files keep the quantity names from before 0.7 (`T_el`, `rigid_R`, `Gctrl`, ...), so they stay
   byte-identical; each runner maps them to the renamed result fields (D-30 in `docs/se/decisions.md`).
3. Run both suites. Do not loosen a tolerance to make a case pass without saying why in the PR.

## Regenerating the parity golden file

`parity-box-z` is produced by the Python pipeline, so it detects drift between the two
implementations but cannot say which is wrong. Regenerate only after an intended behaviour change:

```
cd python && uv run python ../testdata/generate/make_parity_fixture.py
```

`parity-box-field` (field data, `role=reference`) is derived from the `parity` data: the table
channel is dropped and N5Z is the reference. Regenerate it after `parity`, or after an intended
change to the reference mode:

```
cd python && uv run python ../testdata/generate/make_field_fixture.py
```

`parity-box-multi` (several controls, `max` scheme) is also derived from `parity`: CTRL3 (−CTRL plus
noise, first column), CTRL (named the phase reference) and CTRL2 (CTRL behind a 180 Hz, Q 8 fixture
resonance). Regenerate it after `parity`, or after an intended change to the multi-control method:

```
cd python && uv run python ../testdata/generate/make_multicontrol_fixture.py
```

`parity-shock` (time-domain pipeline) is a 0.5 s synthetic half-sine shock on the box (fs 1024 Hz),
processed by the Python transient pipeline. Regenerate it only after an intended change to that
method:

```
cd python && uv run python ../testdata/generate/make_shock_fixture.py
```

It is processed with the SVD noise removal on (the default), and also checks the data before it
(`tr_disp_raw`, `tr_event_index_raw`) and the SVD itself (`tr_svd_rank`, `tr_svd_dirs`, `tr_svd_s`,
`tr_svd_noise`). Singular values below about 1e-8 of the largest come from the null directions
of rigid-body removal and are rounding noise, hence that check's full-scale tolerance.

`generate/make_doc_figures.py` is not a test fixture: it writes the documentation figure
`docs/images/transient-svd.svg` from the same synthetic box, and `python/tests/test_doc_figures.py`
checks it is current. Rerun it after any change to the transient processing:

```
cd python && uv run python ../testdata/generate/make_doc_figures.py
```
