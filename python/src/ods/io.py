"""Load a shaker test or a field test: time histories + geometry.

Expected directory layout (the synthetic generator writes the same thing)::

    test.json      {"fs": 5120, "units": "g", "excitation_axis": "Z", "time_file": "time.npz",
                    "control_scheme": "average" | "max",   (needed with several controls)
                    "control_reference": "CTRL1"}          (optional; phase reference, default first control)
    time.npz       data (N, nch), channels (nch,)      -- or --
    time.mat       data (N, nch), channels (cellstr), fs   (MATLAB-friendly) -- or --
    time.csv       header = channel names; optional first column "time" (s)
    geometry.csv   node,x,y,z[,base]                    (base=1: shaker table / fixture point)
    channels.csv   channel,node,direction,role          (direction "+X"/"-Z" or "dx dy dz";
                                                         role "control", "reference" or "response":
                                                         one or more controls (shaker table
                                                         accelerometers) or one reference (field
                                                         data), not both)
    lines.csv      node_a,node_b                        (optional, display wireframe)

All channels must come from one synchronised recording (one test axis).
"""

from __future__ import annotations

import csv
import json
import math
import os
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath

import numpy as np

_AXIS_VECTORS = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
_TIME_SUFFIXES = (".npz", ".mat", ".csv")
# Opening these on Windows reaches a device, whatever the folder or extension (NUL.csv is NUL).
_WINDOWS_DEVICES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{p}{i}" for p in ("COM", "LPT") for i in [*range(1, 10), "¹", "²", "³"]
}
_MAT_NUMERIC = {"double", "single", "logical"} | {f"{s}int{b}" for s in ("", "u") for b in (8, 16, 32, 64)}
_MAT_TEXT = {"cell", "char"}
# How a vibration controller combines several control ASDs into the one it holds to the profile.
CONTROL_SCHEMES = ("average", "max")

# Largest time-data array load_test accepts, as declared by the file (bytes, float64). A small
# crafted file can declare a huge array, or decompress to one (a .mat "zip bomb"); this refuses
# it up front. 8 GiB is ~1e9 samples, e.g. 64 channels x 5120 Hz x 54 min. Raise it if needed.
MAX_TIME_DATA_BYTES = 8 * 2**30


@dataclass
class TestData:
    fs: float
    units: str
    excitation_axis: np.ndarray | None  # (3,) unit vector; None without a control (field data)
    data: np.ndarray  # (N, nch)
    channel_names: list[str]
    channel_nodes: np.ndarray  # (nch,) node id per channel
    channel_dirs: np.ndarray  # (nch, 3) unit vectors, global axes
    # Column of the control (table) accelerometer that sets the phase (the H1 reference); with
    # several controls this is the phase reference among them. None for field data.
    control: int | None
    node_ids: np.ndarray  # (nn,)
    node_xyz: np.ndarray  # (nn, 3)
    node_is_base: np.ndarray  # (nn,) bool
    lines: list[tuple[int, int]] = field(default_factory=list)
    # Column every channel is referenced to (H1 and coherence). With a control this is the
    # control; field data names a response channel with role=reference instead.
    reference: int | None = None
    # Every control column (the phase reference included); defaults to [control]. With several,
    # control_scheme says how a controller combines their ASDs: "average" or "max".
    controls: np.ndarray | None = None
    control_scheme: str | None = None

    def __post_init__(self) -> None:
        # reference defaults to the control. dataclasses.replace(t, control=k) keeps the old
        # reference and controls, so pass reference=k (and controls containing k) as well.
        if self.reference is None:
            if self.control is None:
                raise ValueError("TestData needs a control or a reference channel")
            self.reference = self.control
        elif self.control is not None and self.reference != self.control:
            raise ValueError("With a control channel the reference must be the control")
        if self.controls is None:
            self.controls = np.array([] if self.control is None else [self.control], dtype=int)
        self.controls = np.asarray(self.controls, dtype=int)
        if self.control is None and self.controls.size:
            raise ValueError("controls given without a control (phase reference) channel")
        if self.control is not None and self.control not in self.controls:
            raise ValueError("The control (phase reference) must be one of the controls")
        if self.controls.size > 1 and self.control_scheme not in CONTROL_SCHEMES:
            raise ValueError(f"Several controls need control_scheme {' or '.join(CONTROL_SCHEMES)}, got {self.control_scheme!r}")

    @property
    def has_control(self) -> bool:
        """True for a shaker test (table input measured): relative and elastic views exist."""
        return self.control is not None

    @property
    def responses(self) -> np.ndarray:
        """Column indices of the channels that make up the shape.

        With controls that is every channel except the controls (they measure the table, not
        the unit). A reference is a sensor on the structure, so it is part of the shape.
        """
        return np.array([i for i in range(len(self.channel_names)) if i not in self.controls], dtype=int)

    @property
    def others(self) -> np.ndarray:
        """Channels other than the reference: the ones whose coherence says anything."""
        return np.array([i for i in range(len(self.channel_names)) if i != self.reference], dtype=int)


def parse_direction(text: str) -> np.ndarray:
    """'+X', '-z', 'Y' or 'dx dy dz' -> unit vector."""
    spec = text.strip().upper()
    if spec.lstrip("+-") in _AXIS_VECTORS:
        sign = -1.0 if spec.startswith("-") else 1.0
        return sign * np.array(_AXIS_VECTORS[spec.lstrip("+-")])
    vector = np.array([float(part) for part in spec.replace(",", " ").split()])
    if vector.shape != (3,) or not np.linalg.norm(vector) > 0:
        raise ValueError(f"Bad direction {text!r}: use +X/-Y/Z or three components")
    return vector / np.linalg.norm(vector)


def _read_csv(path: Path) -> list[dict[str, str]]:
    """Rows as dicts with lower-cased keys. utf-8-sig drops the BOM Excel writes; short rows
    get "" for missing fields, extra fields are dropped, and blank rows are skipped."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = []
        for row in csv.DictReader(fh):
            clean = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k is not None}
            if any(clean.values()):
                rows.append(clean)
        return rows


def _mat_names(raw: np.ndarray) -> list[str]:
    """Channel names from a .mat file: a cell array (object array) or a char matrix."""
    if raw.dtype == object:
        return [str(np.squeeze(c)).strip() for c in raw.ravel()]
    return [str(r).strip() for r in np.atleast_1d(raw)]


def _time_file_path(test_dir: Path, name: object, allow_outside_links: bool = False) -> Path:
    """test.json's time_file, which must be a relative path inside the test folder.

    test.json travels with the data, possibly from someone else. An absolute path, a UNC path
    (//host/share/x.csv, which makes Windows connect to that host and send the user's login
    hash) or a ".." step would otherwise read files outside the folder.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"time_file must be a file name, got {name!r}")
    parts = re.split(r"[\\/]", name)
    if PureWindowsPath(name).anchor or PurePosixPath(name).is_absolute() or ".." in parts:
        raise ValueError(f"time_file must be a relative path inside the test folder, got {name!r}")
    if any(re.split(r"[.:]", p)[0].strip().upper() in _WINDOWS_DEVICES for p in parts) or (
        os.name == "nt" and os.path.abspath(test_dir / name).startswith("\\\\.\\")  # Windows' own verdict
    ):
        raise ValueError(f"time_file must not name a Windows device (CON, NUL, COM1, ...), got {name!r}")
    if PurePosixPath(name.replace("\\", "/")).suffix.lower() not in _TIME_SUFFIXES:
        raise ValueError(f"time_file must end in {', '.join(_TIME_SUFFIXES)}, got {name!r}")
    return _in_folder(test_dir, name, allow_outside_links)


def _in_folder(test_dir: Path, name: str, allow_outside_links: bool = False) -> Path:
    """test_dir / name, refusing a symbolic link that leads outside the folder (archives keep links).

    A folder from someone else could link to any file on this machine. ``allow_outside_links``
    accepts such a link: for the user's own folder whose time file is kept elsewhere.
    """
    path = test_dir / name
    if not allow_outside_links and not path.resolve().is_relative_to(test_dir.resolve()):
        raise ValueError(f"{name} is a link to a file outside the test folder (allow it with allow_outside_links / --allow-outside-links)")
    return path


def _check_size(nbytes: int, path: Path) -> None:
    if nbytes > MAX_TIME_DATA_BYTES:
        raise ValueError(
            f"{path.name}: time data would take {nbytes / 2**30:.3g} GiB, above the "
            f"{MAX_TIME_DATA_BYTES / 2**30:.3g} GiB limit (ods.io.MAX_TIME_DATA_BYTES)"
        )


def npz_bytes(path: Path, keys: tuple[str, ...], numeric: str | None = None) -> int:
    """Upper bound on the memory np.load(path)[key] takes for these keys, without loading them.

    Members are resolved as numpy does ("data" wins over "data.npy"). A member's uncompressed
    size from the zip directory is a hard bound on what is read, so a decompression bomb is
    caught; for the ``numeric`` key the .npy header's shape also counts, as float64 after conversion.
    """
    total = 0
    with zipfile.ZipFile(path) as zip_file:
        names = set(zip_file.namelist())
        for key in keys:
            member = key if key in names else f"{key}.npy" if f"{key}.npy" in names else None
            if member is None:
                continue
            nbytes = zip_file.getinfo(member).file_size
            if key == numeric:
                with zip_file.open(member) as fh:
                    try:
                        version = np.lib.format.read_magic(fh)
                        read_header = np.lib.format.read_array_header_1_0 if version == (1, 0) else np.lib.format.read_array_header_2_0
                        shape, _, _ = read_header(fh)
                        nbytes = max(nbytes, math.prod(shape) * 8)
                    except ValueError:
                        pass  # not a .npy member: np.load hands back raw bytes, bounded by file_size
            total += nbytes
    return total


def _csv_data_bytes(path: Path) -> int:
    """Estimated float64 size of a time CSV: rows (file size / median line length) x columns."""
    max_line_bytes = 1 << 20  # a file with no line breaks must not be read whole just to estimate its size
    with open(path, "rb") as fh:
        header = fh.readline(max_line_bytes)
        sample = [line for line in (fh.readline(max_line_bytes) for _ in range(200)) if line.strip()]
    if not sample:
        return 0
    row_len = sorted(len(line) for line in sample)[len(sample) // 2]
    rows = (path.stat().st_size - len(header)) / row_len
    return int(rows * (header.count(b",") + 1) * 8)


def _load_time(path: Path, fs_meta: float | None) -> tuple[np.ndarray, list[str], float]:
    suffix = path.suffix.lower()
    if suffix == ".mat":
        import scipy.io

        wanted = ("data", "channels", "fs")
        listed = [(name, shape, cls) for name, shape, cls in scipy.io.whosmat(path) if name in wanted]
        names_seen = [name for name, _, _ in listed]
        duplicates = sorted({n for n in names_seen if names_seen.count(n) > 1})
        if duplicates:  # loadmat reads the first copy, so a second, small one could hide a huge first
            raise ValueError(f"{path.name} holds more than one variable named {', '.join(duplicates)}")
        for name, _, cls in listed:
            # A cell's listed shape says nothing about what it holds, so only plain numeric
            # data/fs count correctly. channels may be a cell: its strings are not bounded here
            # (they are small in any real file; MATLAB's whos does count them).
            if cls not in (_MAT_TEXT if name == "channels" else _MAT_NUMERIC):
                raise ValueError(f"{path.name}: variable {name!r} has class {cls}")
        _check_size(sum(math.prod(shape) * 8 for _, shape, _ in listed), path)
        file_vars = scipy.io.loadmat(path, variable_names=list(wanted))
        data = np.asarray(file_vars["data"], dtype=float)
        names = _mat_names(file_vars["channels"])
        fs_file = float(np.squeeze(file_vars["fs"])) if "fs" in file_vars else None
    elif suffix == ".npz":
        _check_size(npz_bytes(path, ("data", "channels", "fs"), numeric="data"), path)
        with np.load(path) as file_vars:
            data = np.asarray(file_vars["data"], dtype=float)
            names = [str(c) for c in file_vars["channels"]]
            fs_file = float(file_vars["fs"]) if "fs" in file_vars else None
    elif suffix == ".csv":
        _check_size(_csv_data_bytes(path), path)  # a text file cannot decompress: an estimate is enough
        with open(path, newline="", encoding="utf-8-sig") as fh:
            names = [h.strip() for h in next(csv.reader(fh))]
        data = np.loadtxt(path, delimiter=",", skiprows=1, ndmin=2, encoding="utf-8-sig")
        fs_file = None
        if names[0].lower() == "time":
            time_s = data[:, 0]
            # Span over count, not 1/median(diff): printed times are rounded, so individual
            # steps are quantised and the median step can be off by one rounding unit.
            if len(time_s) > 1 and time_s[-1] > time_s[0]:
                fs_file = (len(time_s) - 1) / (time_s[-1] - time_s[0])
            data, names = data[:, 1:], names[1:]
    else:
        raise ValueError(f"Unsupported time file {path.name} (use .npz, .mat or .csv)")
    # test.json wins, so a user can correct a wrong rate without rewriting the time file.
    fs = fs_meta if fs_meta is not None else fs_file
    if fs is None:
        raise ValueError("Sample rate unknown: put 'fs' in test.json, or a strictly increasing 'time' column in the CSV")
    try:
        if isinstance(fs, (bool, str)):  # float() would read true as 1 Hz and "1024" as 1024 Hz
            raise TypeError
        fs = float(fs)
    except (TypeError, ValueError):
        raise ValueError(f"Sample rate fs must be a number, got {fs!r}") from None
    if not math.isfinite(fs) or fs <= 0:
        raise ValueError(f"Sample rate fs must be a positive number (Hz), got {fs!r}")
    if data.ndim != 2 or data.shape[0] == 0 or data.shape[1] != len(names):
        raise ValueError(
            f"{path.name}: {len(names)} channel names but data has shape {data.shape} (expected N >= 1 samples x {len(names)} channels)"
        )
    bad_channels = [n for n, ok in zip(names, np.isfinite(data).all(axis=0)) if not ok]
    if bad_channels:  # NaN or inf would propagate through every spectrum of that channel
        raise ValueError(f"{path.name}: NaN or infinite samples in channel(s) {bad_channels}")
    return data, names, fs


def load_test(test_dir: str | Path, *, allow_outside_links: bool = False) -> TestData:
    """Read a test folder (``docs/data-format.md``) into a checked :class:`TestData`.

    Raises ``FileNotFoundError`` if the folder does not exist and ``ValueError`` for input that
    would give a meaningless result (bad sample rate, NaN or infinite samples, mismatched
    columns, inconsistent channel roles, ...) or that is unsafe to read. An input file that is a
    link leading outside the folder is refused unless ``allow_outside_links`` is true.
    """
    test_dir = Path(test_dir)
    if not test_dir.is_dir():
        raise FileNotFoundError(f"Test folder not found: {test_dir}")
    meta_path = _in_folder(test_dir, "test.json", allow_outside_links)
    meta = json.loads(meta_path.read_text(encoding="utf-8-sig")) if meta_path.exists() else {}
    default_time_file = next((n for n in ("time.npz", "time.mat", "time.csv") if (test_dir / n).exists()), "time.csv")
    if "time_file" in meta:
        time_file = _time_file_path(test_dir, meta["time_file"], allow_outside_links)
    else:
        time_file = _in_folder(test_dir, default_time_file, allow_outside_links)
    data, names, fs = _load_time(time_file, meta.get("fs"))

    geometry_rows = _read_csv(_in_folder(test_dir, "geometry.csv", allow_outside_links))
    node_ids = np.array([int(row["node"]) for row in geometry_rows])
    node_xyz = np.array([[float(row["x"]), float(row["y"]), float(row["z"])] for row in geometry_rows])
    node_is_base = np.array([row.get("base", "0").lower() in ("1", "true", "yes") for row in geometry_rows])
    nonfinite_nodes = node_ids[~np.isfinite(node_xyz).all(axis=1)] if node_xyz.size else node_ids[:0]
    if nonfinite_nodes.size:  # float() accepts "nan" and "inf"; such a node has no position to draw or fit
        raise ValueError(f"geometry.csv has non-finite coordinates for node(s) {nonfinite_nodes.tolist()}")

    channel_rows: dict[str, dict[str, str]] = {}
    for row in _read_csv(_in_folder(test_dir, "channels.csv", allow_outside_links)):
        if row["channel"] in channel_rows:
            raise ValueError(f"Duplicate channel in channels.csv: {row['channel']!r}")
        channel_rows[row["channel"]] = row
    missing = [n for n in names if n not in channel_rows]
    if missing:
        raise ValueError(f"Channels in time data but not in channels.csv: {missing}")
    unknown_nodes = {int(row["node"]) for row in channel_rows.values()} - set(node_ids.tolist())
    if unknown_nodes:
        raise ValueError(f"channels.csv references nodes missing from geometry.csv: {sorted(unknown_nodes)}")

    channel_nodes = np.array([int(channel_rows[n]["node"]) for n in names])
    channel_dirs = np.array([parse_direction(channel_rows[n]["direction"]) for n in names])
    roles = [channel_rows[n].get("role", "response").lower() for n in names]
    absent = [c for c, row in channel_rows.items() if row.get("role", "").lower() == "control" and c not in names]
    if absent:  # dropping one silently would change the combined control spectrum
        raise ValueError(f"role=control channel(s) in channels.csv but not in the time data: {absent}")
    controls = [i for i, role in enumerate(roles) if role == "control"]
    references = [i for i, role in enumerate(roles) if role == "reference"]
    if controls and references:
        raise ValueError(
            "channels.csv has both role=control and role=reference: use control for a shaker test "
            "(the table accelerometer) or reference for field data, not both"
        )
    if len(references) > 1 or not (controls or references):
        raise ValueError(
            f"Need one or more channels with role=control (shaker test) or exactly one with role=reference "
            f"(field data), found {len(controls)} control and {len(references)} reference"
        )
    if len(names) <= len(controls) or len(names) < 2:
        raise ValueError("Need at least one channel besides the control(s) or reference: there is nothing to compare with it")

    scheme = meta.get("control_scheme")  # JSON null means "not set"
    control_reference = meta.get("control_reference")
    if not controls:
        for key in ("control_scheme", "control_reference"):
            if meta.get(key) is not None:
                raise ValueError(f"{key} applies only to a shaker test with role=control channel(s); remove it for field data")
    if scheme is not None:
        if not isinstance(scheme, str) or scheme.strip().lower() not in CONTROL_SCHEMES:
            raise ValueError(f"control_scheme must be {' or '.join(map(repr, CONTROL_SCHEMES))}, got {scheme!r}")
        scheme = scheme.strip().lower()
    elif len(controls) > 1:
        raise ValueError(
            f"{len(controls)} channels have role=control: set control_scheme in test.json to "
            f"{' or '.join(map(repr, CONTROL_SCHEMES))}, as the vibration controller combined them"
        )
    control = controls[0] if controls else None
    if control_reference is not None:
        if not isinstance(control_reference, str) or control_reference not in names or names.index(control_reference) not in controls:
            raise ValueError(f"control_reference must name a role=control channel, got {control_reference!r}")
        control = names.index(control_reference)
    reference = control if control is not None else references[0]

    lines: list[tuple[int, int]] = []
    if (test_dir / "lines.csv").exists():
        lines = [(int(row["node_a"]), int(row["node_b"])) for row in _read_csv(_in_folder(test_dir, "lines.csv", allow_outside_links))]

    excitation_axis: np.ndarray | None
    if control is None:
        # Field data: there is no table, so no input axis. Ignoring a value copied from a shaker
        # template would hide a channels.csv that was meant to mark a control.
        if meta.get("excitation_axis") is not None:
            raise ValueError(
                "excitation_axis applies only to a shaker test with a role=control channel; "
                "remove it (or set it to null) for field data with role=reference"
            )
        excitation_axis = None
    elif meta.get("excitation_axis") is not None:  # JSON null means "not set"
        raw = meta["excitation_axis"]
        axis_name = raw.strip().upper() if isinstance(raw, str) else ""
        if not re.fullmatch(r"[+-]?[XYZ]", axis_name):
            # Silently falling back to the control's direction would hide a skewed control (#12).
            raise ValueError(f"excitation_axis must be X, Y or Z (optionally signed), got {meta['excitation_axis']!r}")
        excitation_axis = parse_direction(axis_name)
    else:
        excitation_axis = channel_dirs[control]  # the phase-reference control's direction

    return TestData(
        fs=fs,
        units=meta.get("units", "g"),
        excitation_axis=excitation_axis,
        data=data,
        channel_names=names,
        channel_nodes=channel_nodes,
        channel_dirs=channel_dirs,
        control=control,
        node_ids=node_ids,
        node_xyz=node_xyz,
        node_is_base=node_is_base,
        lines=lines,
        reference=reference,
        controls=np.array(controls, dtype=int),
        control_scheme=scheme,
    )
