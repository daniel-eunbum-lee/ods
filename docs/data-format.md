# Input data format

One folder holds **one synchronized run** (one test axis). File names are fixed except for the time file, which `test.json` names. A ready-to-edit set is in [`examples/template/`](../examples/template/).

`ods` refuses any of these files (and `truth.npz` / `truth.mat`) if it is a link that leads outside the folder, because a test folder may come from someone else. For your own folder, for example with a large time file kept on another drive and linked in, allow such links with `--allow-outside-links` (`ods run`, `ods transient`), `load_test(folder, allow_outside_links=True)` in Python, or `opts.allowOutsideLinks = true` in MATLAB (`ods.loadTest`, `ods.process`, `ods.processTransient`). Links that stay inside the folder are always accepted.

| File | Required | Purpose |
|---|---|---|
| `test.json` | recommended | Sample rate, units, excitation axis, time-file name |
| `time.csv`, `time.mat` or `time.npz` | yes | Time histories (`.npz` is Python-only) |
| `geometry.csv` | yes | Node coordinates |
| `channels.csv` | yes | Channel → node, direction, role |
| `lines.csv` | no | Wireframe for the viewer |

CSV headers are case-insensitive, and surrounding spaces are trimmed.

The same folder serves both the spectral ODS (`ods run`) and the time-domain ODS for shock and other transients (`ods transient`). There is nothing extra to add.

## `test.json`

```json
{ "fs": 5120, "units": "g", "excitation_axis": "Z", "time_file": "time.csv" }
```

| Key | Default if missing | Notes |
|---|---|---|
| `fs` | `fs` inside the MAT/NPZ, or from the CSV `time` column ((N−1)/time span) | Sample rate in Hz. If given here it always wins over the time file |
| `units` | `"g"` | Acceleration units. `"g"` is converted with g₀ = 9.80665 m/s² for displacement; anything else is treated as m/s² |
| `excitation_axis` | the control channel's direction (with several controls: the phase-reference control's, by default the first control column) | `"X"`, `"Y"` or `"Z"` (optionally signed, e.g. `"-Z"`), in global axes. Set it whenever the control isn't mounted along a global axis, so a tilted control is corrected, and always with several controls: if the first control is mounted `-Z`, the default axis would be −Z and flip the sign of every T (see [method.md](method.md#2-three-views-of-the-motion)). Any other value is an error. Field data (`role=reference`) has no table and no input axis: leave it out or set it to `null` |
| `control_scheme` | none (required with several controls) | `"average"` or `"max"`: how the vibration controller combined several `role=control` channels, line by line. T is then per unit of that combined control level (see [method.md](method.md#7-several-control-channels)). Allowed but without effect with one control; not allowed for field data |
| `control_reference` | the first control column in the time file | Name of the `role=control` channel that sets the phase (the H1 reference) when there are several. Not allowed for field data |
| `time_file` | first of `time.npz`, `time.mat`, `time.csv` that exists (MATLAB: `time.mat`, `time.csv`) | A relative path inside the test folder, subfolders allowed (`raw/run3.csv`), ending in `.npz` (Python only), `.mat` or `.csv`. Absolute paths, network (UNC) paths, `..`, Windows device names (`NUL`, `CON`, `COM1`, …) and links that lead outside the folder (unless allowed, see above) are rejected, because a test folder may come from someone else |

## Time histories

**CSV**: the first row is the channel names. An optional first column named `time` (seconds) is used to infer `fs` if `test.json` doesn't give it, and is otherwise ignored.

```
time,CTRL,A1Z,A2Z,...
0.0000000,0.0123,-0.0045,0.0211,...
0.0001953,...
```

**NPZ** (`numpy.savez`): `data` is an array of shape (N samples × n channels), `channels` is an array of names in column order, and `fs` (optional) is a scalar.

```python
np.savez("time.npz", data=data, channels=np.array(names), fs=5120.0)
```

**MAT** (works in both Python and MATLAB): the same variables, with `channels` as a cell array of names.

```matlab
save('time.mat', 'data', 'channels', 'fs')   % data N x nch, channels {1 x nch} or {nch x 1}
```

The Python tool can write one: `uv run ods synth --format mat`.

Every channel name must appear in `channels.csv`.

From a MAT file only `data`, `channels` and `fs` are read; `data` and `fs` must be numeric and `channels` text. A time file whose `data`, `channels` and `fs` would take more than 8 GiB in memory (about 10⁹ samples as double) is refused before loading: the size comes from the file's headers (NPZ, MAT) or is estimated from the first lines (CSV). For a compressed MAT file the size is the one the file *declares*, so a deliberately crafted file can still use more memory than it declares; the limit protects against honest mistakes and oversized files, not against that. Raise `ods.io.MAX_TIME_DATA_BYTES` (Python) or the limit in `loadTest.m` (MATLAB) if you really need more. (GNU Octave reads a MAT file in full to list it, so there the check comes after reading.)

## `geometry.csv`

```
node,x,y,z,base
1,0.000,0.000,0.000,0
5,0.150,0.100,0.120,0
100,0.150,0.100,-0.020,1
```

| Column | Notes |
|---|---|
| `node` | Integer id |
| `x, y, z` | Global coordinates, finite numbers. Any length unit works as long as it's consistent; it only affects the drawing and the rigid-body fit |
| `base` | Optional. `1` marks a shaker-table or fixture point. These are not measured: they are drawn at rest in Relative/Elastic views and moving with the table in Absolute view. With field data (no control) there is no table: a base node is drawn from its own sensors like any other node, and one without sensors is shown as unmeasured |

## `channels.csv`

```
channel,node,direction,role
CTRL,100,+Z,control
A1Z,1,+Z,response
A5Y,5,-Y,response
A3S,3,0.707 0 0.707,response
```

| Column | Notes |
|---|---|
| `channel` | Must match the time-file column name exactly |
| `node` | A node from `geometry.csv` |
| `direction` | The sensor's positive axis in global coordinates: `+X`, `-Y`, `Z`, … or three components `dx dy dz` (normalized automatically) |
| `role` | One channel is the reference every other channel is measured against. **Shaker test:** `control` on the table accelerometer; Absolute, Relative and Elastic views. A test controlled from several accelerometers marks each of them `control` and sets `control_scheme` in `test.json`; controls are never part of the shape. **Field data** (no table input measured): `reference` on one sensor on the structure, ideally one that moves in every mode of interest; Absolute view only, and the reference is part of the shape. Not both, and not more than one `reference`. `response` or blank for the rest |

For field data there is no table row (if a table channel was recorded, remove it from the time file too, or list it as `response`), and one structural sensor is marked instead, for example `A5Z,5,+Z,reference`.

Nodes can have 1, 2 or 3 (or more) sensors. Node motion is solved per node by least squares from its sensors. Directions with no sensor are shown as zero motion.

## `lines.csv`

```
node_a,node_b
1,2
1,5
```

These are display-only edges. Lines can include `base` nodes, for example to draw isolators down to the table.

## Validation the loader performs

| Error | Meaning |
|---|---|
| `Channels in time data but not in channels.csv: [...]` | Name mismatch |
| `channels.csv references nodes missing from geometry.csv` | Node id typo |
| `Need one or more channels with role=control (shaker test) or exactly one with role=reference (field data)` | No control or reference row, or more than one reference |
| `N channels have role=control: set control_scheme` | Several controls but no `control_scheme` in `test.json`: say whether the controller averaged them or took the max |
| `control_scheme must be 'average' or 'max'` | Another value, e.g. `"min"` or `"rms"` |
| `control_reference must name a role=control channel` | The named channel doesn't exist or isn't a control |
| `control_scheme applies only to a shaker test` / `control_reference applies only to a shaker test` | Set with field data (a `reference`, no `control`). Remove it |
| `Control 'NAME' direction is N deg from the excitation axis` | With several controls, each one must be within 60° of `excitation_axis`, like a single control |
| `role=control channel(s) in channels.csv but not in the time data` | A control row whose channel is missing from the time file. Other missing rows are ignored, but a dropped control would change the combined control spectrum |
| `Need at least one channel besides the control(s) or reference` | Every channel is a control (or the reference is the only channel) |
| `channels.csv has both role=control and role=reference` | Use `control` for a shaker test or `reference` for field data, not both |
| `excitation_axis applies only to a shaker test` | `excitation_axis` is set with a `reference` and no `control`. Remove it or set it to `null` |
| `Bad direction '...'` | Not `±X/Y/Z` and not three numbers |
| `Sample rate unknown` | No `fs` anywhere and no `time` column (or a `time` column that does not increase) |
| `Sample rate fs must be a positive number` / `must be a number` | `fs` is zero, negative, not finite or not a number |
| `N channel names but data has shape ...` (MATLAB, CSV: `... but the first (or last) data row has N values`) | The time file has a different number of columns than channel names, or no samples |
| `NaN or infinite samples in channel(s) ...` | A time record contains NaN or inf; the named channels need fixing or trimming |
| `Control channel '...' is constant` / `Reference channel '...' is constant` | The control (any of them, with several) or the reference channel is flat (for example unplugged), so there is no reference signal |
| `df must be a positive frequency resolution` | `--df` (MATLAB `opts.df`) is zero, negative or NaN |
| `Test folder not found` | The folder path is wrong |
| `excitation_axis must be X, Y or Z (optionally signed)` | `excitation_axis` in `test.json` is something else (e.g. `"vertical"` or a number). Use `null` or leave it out to take the control's direction |
| `time_file must be a relative path inside the test folder` / `must end in ...` / `must not name a Windows device` | `time_file` is absolute, a network path, contains `..`, names a device, or has another extension |
| `... is a link to a file outside the test folder` | A file in the folder is a symbolic link to somewhere else. If it is your own folder, allow it (see the top of this page) |
| `holds more than one variable named data` (MATLAB: `with the same name`) | A MAT file with duplicate variables |
| `time data would take ... GiB, above the ... limit` | The time file declares more data than the memory limit (see [Time histories](#time-histories)) |
| `geometry.csv has non-finite coordinates` (MATLAB: `non-numeric or non-finite values`) | A coordinate is `nan` or `inf`; in MATLAB also a node id or coordinate that is not a number |
| `variable "..." has class ...` (MATLAB also: `"data" and "fs" must be numeric`) | A MAT file holds something other than numbers in `data`/`fs` or text (cell or char) in `channels` |
