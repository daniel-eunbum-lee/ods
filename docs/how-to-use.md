# How to use

This guide covers installing the tool, running the built-in demo, preparing your own shaker data, and reading the results. For the exact file formats see [data-format.md](data-format.md). For the math behind each quantity see [method.md](method.md).

- [1. Install](#1-install)
- [2. Run the demo](#2-run-the-demo)
- [3. Explore the viewer](#3-explore-the-viewer)
- [4. Process your own test](#4-process-your-own-test)
- [5. Read the outputs](#5-read-the-outputs)
- [6. Tuning options](#6-tuning-options)
- [7. Shock and other transients: `ods transient`](#7-shock-and-other-transients-ods-transient)
- [8. Troubleshooting](#8-troubleshooting)

---

> **Using MATLAB?** The same workflow is available in MATLAB, using the same test folders, outputs and viewer. See [matlab/README.md](../matlab/README.md).

## 1. Install

You need Python ≥ 3.11 and [uv](https://docs.astral.sh/uv/).

```powershell
git clone https://github.com/daniel-eunbum-lee/ods.git
```

```powershell
cd ods/python
```

The Python tool lives in `python/`; run every `uv` command in this guide from that folder.

```powershell
uv sync
```

`uv sync` creates `python/.venv/` and installs numpy and scipy (needed to run the tool), pytest, pytest-cov and ruff (needed only to work on it), plus the `ods` command itself. See [Dependencies](../README.md#dependencies) in the README. Check the install with:

```powershell
uv run pytest
```

> Upgrading from an older checkout? The environment now lives in `python/.venv`. Delete any old `.venv` in the repository root and select the new interpreter in your editor (in VS Code: *Python: Select Interpreter*).

> No uv? Run `python -m venv .venv` (inside `python/`), activate it, then `pip install -e .` and `pip install pytest`. Everything below then works without the `uv run` prefix.

## 2. Run the demo

The demo generates a synthetic shaker test. The unit is a 3.8 kg box on four corner isolators, with a triaxial accelerometer at each of 9 nodes. It is driven in Z with a 6.06 grms random profile. Because its true modes are known, the demo shows what the tool recovers.

```powershell
uv run ods synth
```

```powershell
uv run ods run data/synthetic
```

Each step takes a few seconds. The second step prints the peaks it found. Since the test is synthetic, it also prints a table comparing each peak with the true mode (see [method.md § Validation](method.md#validation)). Open the viewer:

```powershell
start outputs/ods_viewer.html
```

You can also open a demo viewer without running anything. Download it and open it in a browser; GitHub shows HTML as source.

- [`docs/demo/ods_viewer.html`](demo/ods_viewer.html): the box-on-isolators test above.
- [`docs/demo/ods_viewer_cantilever.html`](demo/ods_viewer_cantilever.html): the base-driven aluminium cantilever (200 × 25 × 3 mm, eight accelerometers along the beam) whose exact solution is the [benchmark](method.md#validation). The three peaks are at 61.6, 386.6 and 1082.5 Hz, against exact natural frequencies of 61.7, 386.6 and 1082.5 Hz.
- [`docs/demo/ods_transient_viewer.html`](demo/ods_transient_viewer.html): the same box under an 11 ms, 20 g half-sine shock, in the time-domain viewer of [§7](#7-shock-and-other-transients-ods-transient).

## 3. Explore the viewer

![Shape view](images/viewer-shape.jpg)

| Control | What it does |
|---|---|
| **Peaks** list (right) | Jumps to a picked resonance. γ² is the coherence at the peak, weighted toward the channels that move most |
| **Absolute / Relative to table / Elastic only** | Which motion is animated and plotted. See below |
| **Play / Pause**, **Amplitude**, **Speed** | Animation controls. Shapes are scaled automatically to be visible; Amplitude multiplies that |
| **Iso / Top XY / Front XZ / Side YZ** | Preset views. Drag to rotate, wheel to zoom, double-click to reset |
| **Az / El / Zoom** | The view as numbers. Type a value and press Enter for an exact view: azimuth is the rotation about Z in degrees (0 = Front XZ, −90 = Side YZ), elevation tilts the view up or down and goes all the way round (90 = Top XY, −90 = from below; beyond ±90 the view is upside down, so Az −35, El 158 is Iso with Z pointing down; dragging also carries on over the top), and zoom is a % of the preset size (30 to 500). The fields follow the presets, dragging and the wheel, and the captions of the 3D-view PNG, the page PNG and the GIF record the angles, so a view can be reproduced. The transient viewer ([§7](#7-shock-and-other-transients-ods-transient)) has the same fields |
| **Node labels** | Shows node ids |
| Readout under the 3D view | Frequency, the largest displacement and the node it's at (in mm, µm or nm per g of table input), MPC (shape "realness"), mean coherence |
| Spectrum plot | Click anywhere to animate that exact frequency; hover for values. Numbered dots are the picked peaks |
| Coherence plot | Mean and minimum coherence across response channels |
| **Channel table** (collapsed) | Per-channel magnitude, phase, displacement and coherence at the selected frequency. Click a row to highlight that channel in the spectrum |
| Keyboard | ← / → step one frequency bin; space pauses |
| **PNG** (on the 3D view, and above the plots) | Saves the 3D view, or the spectrum and coherence plots together, as one PNG, as shown, with a caption: the test title, the view, and the readout or the plot titles. Plots keep their cursor, peak marks and highlighted channel |
| **Save page PNG** (top right) | One PNG of the 3D view and both plots, with the test summary line and the readout |
| **GIF** | Records one cycle of the shape shown (36 frames, 25 frames per second, looping) with the current view, amplitude and camera, and saves it as an animated GIF. Controls are locked while it records; the button shows the progress |

![Spectrum and coherence](images/viewer-spectra.jpg)

**Which view to use:**

- **Absolute**: what the accelerometers saw, including the table's own motion.
- **Relative to table**: motion relative to the fixture. Use it for isolator and rigid-body modes (bounce, rock, sway). Above the isolation frequency an isolated unit is nearly still, so this view mostly shows the table moving under it.
- **Elastic only**: the least-squares rigid-body motion (3 translations + 3 rotations) is removed, leaving deformation only. Use it for panel, bracket and other structural modes.

With field data (a `reference` channel, no `control`) only **Absolute** is available; Relative and Elastic are greyed out because they need the table motion. The spectrum then shows the response ASDs (the peaks are picked from them), coherence is with the reference, and displacements are per g at the reference sensor. `base` nodes have no table to move with, so they are drawn from their own sensors, if any. See [method.md](method.md#6-field-data-a-reference-channel-instead-of-a-control).

**MPC** (modal phase collinearity) is close to 1 when every point moves exactly in or out of phase, i.e. a standing wave. Low MPC looks like a travelling wave. It means closely spaced modes are mixing at that frequency, or the damping is non-proportional. See [method.md](method.md#mpc-and-mac).

## 4. Process your own test

### Step 1: Export one run per test axis

All channels, including the control accelerometer (or the reference, for field data), must come from **one synchronized recording**. Phase between channels is the whole point. X, Y and Z runs are separate tests, so process each one separately.

Export the time histories to CSV (one column per channel, optional `time` column first), MAT or NPZ. Units are usually g. If your data is in m/s², set `"units": "m/s^2"`.

### Step 2: Make a test folder

```
my_test_z/
  test.json      sample rate, units, excitation axis
  time.csv       the time histories
  geometry.csv   node coordinates
  channels.csv   which node and direction each channel measures, and which channel is the control (or reference)
  lines.csv      (optional) wireframe for display
```

You can copy the templates in [`examples/template/`](../examples/template/), or generate a full CSV example to copy from:

```powershell
uv run ods synth --format csv --duration-s 20 --out data/example_csv
```

### Step 3: Describe the geometry

- **geometry.csv**: one row per node, in any consistent length unit. Add `base=1` rows for points on the shaker table or fixture. They aren't measured, but they're drawn, and in Absolute view they move with the table.
- **channels.csv**: one row per channel name in the time file. `direction` is the sensor's positive axis in **global** coordinates: `+X`, `-Z`, or a vector like `0.707 0.707 0` for a skewed mount. Mark the table accelerometer `role=control`. If the controller used several control accelerometers, mark each of them `control` and set `control_scheme` (`"average"` or `"max"`, as set in the controller) in `test.json`; optionally name the one that sets the phase with `control_reference` (default: the first). See [method.md](method.md#7-several-control-channels). For field data with no shaker, mark one sensor on the structure `role=reference` instead, and leave `excitation_axis` out of `test.json`.
- **lines.csv**: pairs of nodes to connect in the wireframe. Optional, but without it you only see dots.

Common pitfalls:
- A sensor mounted upside-down is `-Z`, not `+Z`. Get the sign right, or that node will look like it moves the wrong way.
- Nodes with fewer than 3 sensors are fine. Unmeasured directions are drawn as zero motion.
- The **Elastic** view needs ≥ 6 sensors spread out in 3D, so all six rigid-body motions can be fitted.

### Step 4: Run

```powershell
uv run ods run my_test_z --out results/my_test_z --title "Unit 3, Z random, -3 dB"
```

The default is 0.625 Hz resolution with a Hann window and 50 % overlap. Check the printed number of averages. Aim for ≥ 30; fewer means noisy estimates. See [§6](#6-tuning-options) for how to trade resolution against averages.

### Step 5: Sanity checks before you trust a shape

1. **Coherence** near each peak should be high (≳ 0.9) for the channels that move.
2. **Control channel**: its own transmissibility is 1 by definition. Check that its ASD matches the test profile you ran.
3. **Low frequency**: in Relative view the unit should move together with the table well below the first resonance.
4. **Directions**: at the first bounce or sway mode, all sensors along that axis should be in phase. Any that are 180° off probably have the wrong sign in `channels.csv`.

## 5. Read the outputs

| File | Contents |
|---|---|
| `ods_viewer.html` | The interactive viewer: a single file with no dependencies, easy to share |
| `ods_peaks.csv` | One row per (peak, channel): frequency, MPC, absolute / relative / elastic magnitude and phase, displacement in mm per g, coherence. Best for tables in a report. Field data has no relative / elastic columns; its displacement column is `disp_mm_per_g_ref` (absolute, per g at the reference), and the reference has a row too |
| `transmissibility.csv` | `f_hz`, then `<ch>_mag` and `<ch>_phase_deg` for every channel |
| `coherence.csv` | Coherence of every channel with the control (field data: with the reference) |
| `asd.csv` | ASD of every channel (units²/Hz), including the control or reference. With several controls, a last column `control_<scheme>_<units²/Hz>` holds the combined control spectrum the controller held to the profile |
| `ods_results.npz` | Everything as arrays, for further work in Python (keys listed below) |

```python
import numpy as np
r = np.load("outputs/ods_results.npz")
r["f"], r["T"], r["T_rel"], r["T_elastic"], r["coherence"], r["Gxx"], r["Gbb"]
r["peak_f"], r["peak_shapes_mm_per_unit"], r["peak_shapes_elastic_mm_per_unit"]
r["channels"], r["channel_nodes"], r["channel_dirs"], r["rigid_projector"]
r["reference_role"], r["reference_channel"]   # "control" or "reference", and its column (0-based; 1-based in MATLAB's .mat)
```

With a control, the npz also has `control_channels`, `control_scheme` (`"single"` with one control and no scheme set), `control_asd` (the combined control ASD, units²/Hz) and `control_scale` (s, the per-bin scale applied to T; all ones with one control).

Through 0.7.x the files also carry the key names used before 0.7, with the same values: `rigid_R`, `Gctrl` and `ctrl_scale` here; `hp`, `lp`, `baseline`, `t0`, `t1`, `min_spacing`, `svd`, `svd_dirs`, `svd_s` and `rigid_R` in `transient_results.npz`; `u_rel` in a shock test's `truth.npz`. They go in 0.8.0: read the new names.

Field data leaves out `T_rel`, `T_elastic`, `disp_elastic_mm_per_unit`, `peak_shapes_elastic_mm_per_unit` and `rigid_projector`.

The CSV files are UTF-8. Text taken from your input (channel names, units) is written so a spreadsheet shows it as text: a name starting with `=`, `+`, `-` or `@` gets a leading `'` (otherwise Excel would run it as a formula), and a name containing a comma or quote is quoted. The viewer escapes the same text and only runs its own script (it carries a Content-Security-Policy), so a test folder from someone else can't put markup or script in it.

Displacements are **per unit of table acceleration**, e.g. mm per g (field data: per unit of acceleration at the reference sensor). To estimate the actual response amplitude at a peak, multiply by the input level at that frequency.

## 6. Tuning options

```powershell
uv run ods run --help
```

Options were renamed in 0.7 to carry their unit (`--fmax` → `--fmax-hz`, `--hp` → `--highpass-hz`, ...; the full list is in [CHANGELOG.md](../CHANGELOG.md)). The old spellings still work through 0.7.x, with a warning naming the new one, and go in 0.8.0. Spell options in full: some abbreviations are now ambiguous with the new names and are refused, such as `--prom` and `ods transient --s` (which meant `--svd-rank`).

| Option | Default | Use it when |
|---|---|---|
| `--df` | 0.625 Hz | Lightly damped peaks need finer resolution (half-power bandwidth = 2ζf_n; aim for ≥ 3 bins across it). Finer Δf means fewer averages |
| `--fmin-hz`, `--fmax-hz` | 20, 2000 Hz | Your test profile covers a different band |
| `--prominence-db` | 3 dB | Too many minor peaks (raise it) or real ones missing (lower it) |
| `--min-coh` | 0.5 | Peaks are being rejected for low coherence. Lower this only if you understand why the coherence is low |
| `--title` | folder name | Heading shown in the viewer |
| `--allow-outside-links` | off | Your own test folder links to a file kept elsewhere, such as a large time file on another drive. Off by default because a folder from someone else could link to any file (see [data-format.md](data-format.md)) |

A synthetic test can be adjusted too: `uv run ods synth --axis X --duration-s 120 --seed 7 --format csv`.

## 7. Shock and other transients: `ods transient`

For a shock, a drop or any other single event, the spectral ODS above does not fit: it assumes stationary data. `ods transient` reads the same test folder and shows the deflection at each instant instead ([method §8](method.md#8-time-domain-ods-for-transients-shock)).

```powershell
uv run ods synth --shock --out data/shock                 # synthetic 11 ms, 20 g half-sine on the box
uv run ods transient data/shock --out outputs/shock --highpass-hz 10
```

It prints the SVD rank it kept (see below), the largest-deflection instants ("events") and writes:

| File | Contents |
|---|---|
| `ods_transient_viewer.html` | Time slider, Play, Absolute / Relative / Elastic, Displacement / Acceleration and **SVD on / SVD off**, the channel time histories with the events marked |
| `transient_events.csv` | One row per (event, response channel): time, acceleration and displacement in every view |
| `transient_time_histories.csv` | Event-view displacement (elastic, or absolute for field data) vs. time, decimated like the viewer |
| `transient_results.npz` | Everything at full rate: `t`, `acc`, `disp_mm`, `acc_rel`, `disp_rel_mm`, `acc_elastic`, `disp_elastic_mm`, `table_acc`, `table_disp_mm`, `rigid_projector`, `event_*`, the SVD noise removal (`svd_applied`, `svd_rank`, `svd_rank_auto`, `svd_n_directions`, `svd_singular_values`, `svd_noise`), and the settings used (`highpass_hz`, `lowpass_hz`, `baseline_s`, `start_s`, `end_s`, `min_spacing_s`) |

The [transient demo](demo/ods_transient_viewer.html) is this example, built with `--start-s 0.05 --end-s 0.6 --highpass-hz 10 --max-points 1500`. The viewer has a **PNG** button on the 3D view and on the time-history plot, and **Save page PNG**. **GIF** records the shape from the time in **from** to the time in **to** (the whole window by default), one displayed sample per frame at 25 frames per second, so a GIF is slow motion, and the caption gives t. Deflections keep the window's fixed scale. A range of more than 240 displayed samples is recorded at 1 in n samples, and the caption says so.

**Noise removal (SVD), on by default.** Sensor noise is uncorrelated between channels, while the structure moves in only a few spatial patterns. `ods transient` keeps the dominant patterns of the elastic acceleration (a truncated SVD, rank chosen automatically) and removes the rest from every view. The table and rigid-body motion are left alone. With a low `--highpass-hz` this is what keeps the elastic shapes clean:

![SVD noise removal on the synthetic box](images/transient-svd.svg)

The viewer's **SVD on / SVD off** buttons switch between the cleaned and the unprocessed data, and the event list switches with them. The page opens in the state the command used. The CSVs and the NPZ hold that state, and `transient_results.npz` also keeps the noise matrix `svd_noise`. From `--no-svd` output the cleaned data can be rebuilt as view[:, resp] − view[:, resp] · svd_noise. The reverse is not possible: the cleaning discards directions, so keep a `--no-svd` run if you need both.

| Option | Default | Use it when |
|---|---|---|
| `--start-s`, `--end-s` | whole record | The record is long: keep the event with quiet time before and after it |
| `--highpass-hz` | 5 Hz | **Always check this one.** Displacement is integrated, so low frequencies (noise, drift) are amplified. Set it to about ¼ of the lowest mode you care about. Lower it for amplitudes of slow isolator motion on clean data; raise it for cleaner elastic shapes. See the table in [method §8](method.md#8-time-domain-ods-for-transients-shock) |
| `--lowpass-hz` | none | High-frequency noise or aliasing clutters the acceleration view |
| `--baseline-s` | 5 % of the window | The pre-event part is shorter or longer; 0 turns offset removal off |
| `--n-events`, `--min-spacing-s` | 5, 10 ms | More or fewer instants, or instants closer together |
| `--no-svd` | SVD on | Turns the noise removal off in the outputs (the viewer can still switch it on). Use it to check what the SVD removed, or when an elastic mode has almost no acceleration (see method §8) |
| `--svd-rank` | automatic | Keeps this many spatial directions instead of the automatic choice. Use it when the automatic rank warns (fewer than 10 independent directions) or drops a mode you can see in the SVD-off view |
| `--max-points` | 4000 | Samples kept in the viewer and the time-history CSV (every k-th, plus the events) |

Sanity checks:

1. Heed the warning about a window shorter than 2/hp: lengthen the window or raise `--highpass-hz`. The response should also have died away before the window ends.
2. The quiet time before the event should show near-zero motion. A slow drift there means `--highpass-hz` is too low, or the baseline span includes the event.
3. The table displacement from a shock with a net velocity change grows without bound. The high-pass bends it back to zero, so judge the Absolute displacement view with that in mind. Relative and Elastic views are not affected.
4. An event at the very start or end of the window sits in the taper. Widen the window.
5. Switch **SVD off** in the viewer at an event: the shape should be the same pattern, only noisier. If a motion you expect is in the SVD-off view only, the SVD rank is too low; set `--svd-rank` higher.

## 8. Troubleshooting

| Symptom | Likely cause, and the fix |
|---|---|
| `Channels in time data but not in channels.csv` | Names must match exactly, including case and spaces |
| `Need one or more channels with role=control ... or exactly one with role=reference` | Mark the control row(s) `control` (shaker test) or one row `reference` (field data); every other row `response` (or leave it blank) |
| `N channels have role=control: set control_scheme` | Add `"control_scheme": "average"` or `"max"` to `test.json`, matching the controller setup |
| `excitation_axis applies only to a shaker test` | Field data has no input axis: remove `excitation_axis` from `test.json` |
| `Record ... shorter than nfft` | Record too short for the requested `--df`. Use a coarser `--df` or a longer record |
| `Sample rate unknown` | Add `"fs"` to `test.json`, or a `time` column to the CSV |
| No peaks found | Check the band, then lower `--prominence-db` or `--min-coh`, and look at the coherence plot |
| Peaks with low γ² | Noise floor (low response), nonlinearity (rattle, impacts, gaps), or a second input source |
| Shape looks like a travelling wave (low MPC) | Two modes close together. ODS is showing the real mix; use a modal fit if you need them separated |
| A node moves opposite to its neighbours at the first mode | Sensor direction sign wrong in `channels.csv` |
| Relative view shows the whole unit moving uniformly at high frequency | This is expected for isolated units: it's the table moving underneath. Switch to Elastic |
| `ods transient`: the displacement drifts or swings slowly before the event | `--highpass-hz` is too low for the noise or offset in the data: raise it, or check the baseline span |
| `ods transient`: shapes are fine but amplitudes look low | `--highpass-hz` removes part of slow (isolator) motion: lower it if the data are clean (see method §8) |
| `ods transient`: `Only N independent channel directions` warning | Too few response channels for the automatic SVD rank: set `--svd-rank`, or use `--no-svd` |
| `ods transient`: `No channel direction stands above the noise level` warning | The window holds no event the sensors resolve above their noise (wrong window, or a very weak event). The SVD then leaves the data unchanged; check `--start-s/--end-s`, or set `--svd-rank` |
