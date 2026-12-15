"""The viewers' PNG and GIF export, run in Node against real built pages (requirement R19).

There is no browser in CI, so ``tests/js/harness.js`` runs each page's script under a small DOM
stub: canvases draw nothing, and downloads are captured instead of written. That covers the
export logic (file names, which panels go in a PNG, how many GIF frames, restoring the page after
recording) and the GIF encoder itself, which is checked by decoding its output with the
independent decoder below. What the images look like is checked by hand (docs/sqa.md).
"""

from __future__ import annotations

import base64
import json
import math
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

import numpy as np
import pytest

import ods.io
from ods.io import load_test
from ods.pipeline import run
from ods.synth import build_box_model, simulate, simulate_shock, write_test
from ods.transient import run_transient
from ods.viewer import build_transient_viewer, build_viewer, embed_json

HARNESS = Path(__file__).with_name("js") / "harness.js"
PKG = Path(ods.io.__file__).parent
TEMPLATES = [PKG / "viewer_template.html", PKG / "transient_viewer_template.html"]
EXPORT_BLOCK = re.compile(r"// ---------- export \(shared\) ----------.*?// ---------- end export ----------", re.S)
CAMERA_BLOCK = re.compile(r"// ---------- camera \(shared\) ----------.*?// ---------- end camera ----------", re.S)
DATA = re.compile(r'<script id="ods-data" type="application/json">(.*?)</script>', re.S)
TESTDATA = Path(__file__).resolve().parents[2] / "testdata" / "data"


@pytest.fixture(scope="module")
def node() -> str:
    """The node executable. Missing node skips these tests locally but fails them in CI."""
    exe = shutil.which("node")
    if exe is None:
        if os.environ.get("CI"):
            pytest.fail("node is required in CI for the viewer export tests")
        pytest.skip("node is not installed")
    return exe


def _harness(node: str, page: Path, actions: list[dict]) -> list:
    acts = page.with_name(f"actions-{os.getpid()}-{abs(hash(json.dumps(actions)))}.json")
    acts.write_text(json.dumps(actions), encoding="utf-8")
    try:
        r = subprocess.run([node, str(HARNESS), str(page), str(acts)], capture_output=True,
                           text=True, encoding="utf-8", timeout=300, check=False)
    finally:
        acts.unlink()
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.fixture(scope="module")
def spectral_page(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("export")
    model = build_box_model()
    write_test(d / "box", model, simulate(model, "Z", 5120.0, 8.0, seed=1))
    out = d / "spectral.html"
    build_viewer(run(load_test(d / "box")), out, title='Box <b>"1"</b> ../../etc')
    return out


@pytest.fixture(scope="module")
def transient_page(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("export")
    model = build_box_model()
    write_test(d / "shock", model, simulate_shock(model))
    out = d / "transient.html"
    build_transient_viewer(run_transient(load_test(d / "shock"), highpass_hz=10.0), out, title="Shock / test")
    return out


# ---------- an independent GIF decoder ----------

def _sub_blocks(b: bytes, pos: int) -> tuple[list[bytes], int]:
    blocks = []
    while (n := b[pos]) != 0:
        blocks.append(b[pos + 1:pos + 1 + n])
        pos += 1 + n
    return blocks, pos + 1


def _lzw_decode(data: bytes, min_code: int, n_pixels: int) -> np.ndarray:
    """GIF LZW (variable code width from min_code + 1 up to 12 bits, clear and end codes)."""
    clear, end = 1 << min_code, (1 << min_code) + 1
    table: list[bytes] = []
    size, bit, prev = min_code + 1, 0, None
    out = bytearray()
    while True:
        assert bit + size <= 8 * len(data), "image data ends without an end code"
        byte = bit >> 3
        code = (int.from_bytes(data[byte:byte + 3], "little") >> (bit & 7)) & ((1 << size) - 1)
        bit += size
        if code == clear:
            table = [bytes([i]) for i in range(clear)] + [b"", b""]
            size, prev = min_code + 1, None
            continue
        if code == end:
            break
        assert table, "first code is not a clear code"
        if prev is None:
            entry = table[code]
        elif code < len(table):
            entry = table[code]
            table.append(prev + entry[:1])
        else:
            assert code == len(table), f"code {code} beyond the table ({len(table)})"
            entry = prev + prev[:1]
            table.append(entry)
        out += entry
        prev = entry
        if len(table) == 1 << size and size < 12:
            size += 1
    assert len(out) == n_pixels, (len(out), n_pixels)
    return np.frombuffer(bytes(out), np.uint8)


def decode_gif(b: bytes) -> dict:
    """Header, frames (h x w x 3 uint8), per-frame delays and loop count of a GIF89a."""
    assert b[:6] == b"GIF89a"
    w, h, flags = struct.unpack_from("<HHB", b, 6)
    pos = 13
    assert flags & 0x80, "no global colour table"
    n_colours = 2 << (flags & 7)
    palette = np.frombuffer(b[pos:pos + 3 * n_colours], np.uint8).reshape(n_colours, 3)
    pos += 3 * n_colours
    frames, delays, loop, delay = [], [], None, None
    while True:
        intro = b[pos]
        pos += 1
        if intro == 0x3B:
            break
        if intro == 0x21:
            label = b[pos]
            blocks, pos = _sub_blocks(b, pos + 1)
            if label == 0xF9:
                delay = struct.unpack_from("<H", blocks[0], 1)[0]
            elif label == 0xFF and blocks[0] == b"NETSCAPE2.0":
                loop = struct.unpack_from("<H", blocks[1], 1)[0]
        elif intro == 0x2C:
            x, y, fw, fh, fflags = struct.unpack_from("<HHHHB", b, pos)
            assert (x, y, fw, fh) == (0, 0, w, h) and fflags == 0
            min_code = b[pos + 9]
            blocks, pos = _sub_blocks(b, pos + 10)
            idx = _lzw_decode(b"".join(blocks), min_code, fw * fh)
            frames.append(palette[idx].reshape(fh, fw, 3))
            delays.append(delay)
        else:
            raise AssertionError(f"unexpected block 0x{intro:02x} at {pos - 1}")
    assert pos == len(b), "bytes after the trailer"
    return {"w": w, "h": h, "frames": frames, "delays": delays, "loop": loop}


def _encode(node: str, page: Path, frames: list[np.ndarray], delay: int = 4) -> tuple[dict, int]:
    h, w = frames[0].shape[:2]
    rgba = [np.dstack([f, np.full((h, w), 255, np.uint8)]).astype(np.uint8) for f in frames]
    (res,) = _harness(node, page, [{"op": "encode", "w": w, "h": h, "delay": delay,
                                    "frames": [base64.b64encode(f.tobytes()).decode() for f in rgba]}])
    return decode_gif(base64.b64decode(res["gif"])), res["ms"]


# ---------- the encoder ----------

def test_gif_with_up_to_256_colours_round_trips_exactly(node, spectral_page):
    """Random pixels of 200 colours: the LZW table fills, grows to 12-bit codes and is reset."""
    rng = np.random.default_rng(3)
    colours = rng.integers(0, 256, (200, 3), dtype=np.uint8)
    frames = [colours[rng.integers(0, 200, (60, 80))] for _ in range(3)]
    gif, _ = _encode(node, spectral_page, frames, delay=7)
    assert (gif["w"], gif["h"], gif["loop"]) == (80, 60, 0)
    assert gif["delays"] == [7, 7, 7]
    for got, want in zip(gif["frames"], frames, strict=True):
        np.testing.assert_array_equal(got, want)


def test_gif_quantizes_more_than_256_colours_to_within_7_levels(node, spectral_page):
    """Many exact colours in 150 bins of 8 levels per channel: each pixel is off by at most 7."""
    rng = np.random.default_rng(4)
    centres = rng.integers(0, 32, (150, 3)) * 8
    pick = rng.integers(0, 150, (2, 50, 70))
    frames = [(centres[p] + rng.integers(0, 8, (50, 70, 3))).astype(np.uint8) for p in pick]
    assert len({tuple(c) for f in frames for c in f.reshape(-1, 3)}) > 256
    gif, _ = _encode(node, spectral_page, frames)
    for got, want in zip(gif["frames"], frames, strict=True):
        assert np.abs(got.astype(int) - want.astype(int)).max() <= 7


def test_gif_switches_to_bins_when_a_later_frame_crosses_256_colours(node, spectral_page):
    """Frame 1 fits the exact palette; frame 2 brings the 257th colour (all in 150 bins), so frame 1
    is converted to bins after it was stored. Every pixel of both is within 7 levels."""
    rng = np.random.default_rng(5)
    centres = rng.integers(0, 32, (150, 3)) * 8
    first = centres[rng.integers(0, 150, (40, 50))].astype(np.uint8)  # 150 exact colours
    second = (centres[rng.integers(0, 150, (40, 50))] + rng.integers(0, 8, (40, 50, 3))).astype(np.uint8)
    assert len({tuple(c) for c in first.reshape(-1, 3)}) <= 256 < len({tuple(c) for f in (first, second) for c in f.reshape(-1, 3)})
    gif, _ = _encode(node, spectral_page, [first, second])
    for got, want in zip(gif["frames"], [first, second], strict=True):
        assert np.abs(got.astype(int) - want.astype(int)).max() <= 7


@pytest.mark.parametrize("shape", [(1, 1), (1, 300), (300, 1)])
def test_gif_of_one_colour_and_degenerate_sizes(node, spectral_page, shape):
    frame = np.full((*shape, 3), (12, 34, 56), np.uint8)
    gif, _ = _encode(node, spectral_page, [frame])
    assert len(gif["frames"]) == 1
    np.testing.assert_array_equal(gif["frames"][0], frame)


# ---------- file names ----------

@pytest.mark.parametrize(("parts", "expected"), [
    (['Box <b>"1"</b> ../../etc', "54.38Hz", "elastic", "shape"], "Box_b_1_b_etc_54.38Hz_elastic_shape"),
    (["con", "x"], "ods_con_x"),
    (["NUL"], "ods_NUL"),
    (["", None, "../"], "ods"),
    (["日本語"], "ods"),
    (["a" * 200], "a" * 80),
])
def test_file_names_are_safe(node, spectral_page, parts, expected):
    (got,) = _harness(node, spectral_page, [{"op": "stem", "parts": parts}])
    assert got == expected
    assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", got)


# ---------- the buttons on real pages ----------

def test_spectral_viewer_buttons_save_png_and_a_one_cycle_gif(node, spectral_page):
    res = _harness(node, spectral_page, [{"op": "click", "id": i} for i in ("png3d", "pngPlots", "savePage", "gif")])
    names = [r["files"][0]["name"] for r in res]
    assert all(len(r["files"]) == 1 for r in res)
    stem = names[0].removesuffix("_shape.png")
    assert re.fullmatch(r"Box_b_1_b_etc_\d+\.\d+Hz_absolute", stem), names
    assert names == [f"{stem}_shape.png", f"{stem}_plots.png", f"{stem}_page.png", f"{stem}_cycle.gif"]
    assert [r["files"][0]["type"] for r in res] == ["image/png"] * 3 + ["image/gif"]
    pngs = [json.loads(base64.b64decode(r["files"][0]["b64"])) for r in res[:3]]
    assert [p["layers"] for p in pngs] == [["view3d"], ["spec", "specOv", "coh", "cohOv"],
                                           ["view3d", "spec", "specOv", "coh", "cohOv"]]
    # 800 x 400 stub canvases at devicePixelRatio 2: pad 12, caption lines of 18 px + 4
    assert [(p["w"], p["h"]) for p in pngs] == [(1648, 2 * (12 + 40 + 412)), (1648, 2 * (12 + 58 + 2 * 412)),
                                                (1648, 2 * (12 + 58 + 3 * 412))]
    gif = decode_gif(base64.b64decode(res[-1]["files"][0]["b64"]))
    assert len(gif["frames"]) == 36 and set(gif["delays"]) == {4} and gif["loop"] == 0
    assert gif["w"] == 640  # the 800 px stub canvas, capped at 640
    assert (res[-1]["label"], res[-1]["disabled"]) == ("GIF", False)


def _times(page: Path) -> np.ndarray:
    return np.asarray(json.loads(DATA.search(page.read_text(encoding="utf-8")).group(1))["t"])


@pytest.mark.parametrize(("t0", "t1"), [(0.1, 0.15), (0.15, 0.1), (None, None), (5.0, 6.0)])
def test_transient_viewer_gif_covers_the_time_range(node, transient_page, t0, t1):
    t = _times(transient_page)
    sets = {} if t0 is None else {"gifFrom": t0, "gifTo": t1}
    (res,) = _harness(node, transient_page, [{"op": "click", "id": "gif", "set": sets}])
    lo, hi = (t[0], t[-1]) if t0 is None else sorted((t0, t1))
    n = max(1, int(np.count_nonzero((t >= lo) & (t <= hi))))
    expected = math.ceil(n / math.ceil(n / 240))
    gif = decode_gif(base64.b64decode(res["files"][0]["b64"]))
    assert len(gif["frames"]) == expected <= 240
    assert re.fullmatch(r"Shock_test_t\d+\.\d{4}-\d+\.\d{4}s_elastic_disp\.gif", res["files"][0]["name"])
    assert (res["label"], res["disabled"]) == ("GIF", False)


def test_transient_gif_default_range_keeps_both_ends_of_any_window(node, tmp_path):
    """A window starting and ending between 6-decimal times: the default from/to still take every sample."""
    model = build_box_model()
    write_test(tmp_path / "shock", model, simulate_shock(model, fs=3000.0, duration_s=0.4))
    page = tmp_path / "odd.html"
    build_transient_viewer(run_transient(load_test(tmp_path / "shock"), start_s=0.0503, end_s=0.2988, highpass_hz=10.0), page)
    t = _times(page)
    assert t[0] != round(t[0], 6) and t[-1] != round(t[-1], 6)
    (res,) = _harness(node, page, [{"op": "click", "id": "gif"}])
    n = len(t)
    assert len(decode_gif(base64.b64decode(res["files"][0]["b64"]))["frames"]) == math.ceil(n / math.ceil(n / 240))
    assert res["files"][0]["name"].endswith(f"_t{t[0]:.4f}-{t[-1]:.4f}s_elastic_disp.gif")


def test_transient_viewer_png_buttons(node, transient_page):
    res = _harness(node, transient_page, [{"op": "click", "id": i} for i in ("png3d", "pngHist", "savePage")])
    names = [r["files"][0]["name"] for r in res]
    assert [n.rsplit("_", 1)[1] for n in names] == ["shape.png", "history.png", "page.png"]
    assert all(re.fullmatch(r"Shock_test_t\d+\.\d{4}s_elastic_disp_\w+\.png", n) for n in names)
    pngs = [json.loads(base64.b64decode(r["files"][0]["b64"])) for r in res]
    assert [p["layers"] for p in pngs] == [["view3d"], ["hist", "histOv"], ["view3d", "hist", "histOv"]]
    assert [(p["w"], p["h"]) for p in pngs] == [(1648, 2 * (12 + 40 + 412))] * 2 + [(1648, 2 * (12 + 58 + 2 * 412))]


def test_the_export_code_is_the_same_in_both_viewers():
    blocks = [EXPORT_BLOCK.findall(p.read_text(encoding="utf-8")) for p in TEMPLATES]
    assert [len(b) for b in blocks] == [1, 1]
    assert blocks[0] == blocks[1]


# ---------- transient viewer: SVD noise removal switch ----------


def _page_data(page: Path) -> dict:
    return json.loads(DATA.search(page.read_text(encoding="utf-8")).group(1))


def _expected_views(data: dict, mode: str, svd: bool) -> np.ndarray:
    """What the page should show over the response channels: raw -> rel -> el, then minus view N."""
    resp = data["responses"]
    x = np.array(data["disp"])[resp]
    if mode != "abs":
        dots = np.array([np.dot(data["channels"][c]["dir"], data["meta"]["excitation"]) for c in resp])
        x = x - np.outer(dots, data["tableDisp"])
    if mode == "el":
        x = np.array(data["rigidProjector"]) @ x
    if svd:
        x = x - np.array(data["svdNoise"]) @ x
    return x


@pytest.mark.parametrize("mode", ["abs", "rel", "el"])
def test_transient_viewer_svd_switch_cleans_every_view(node, transient_page, mode):
    data = _page_data(transient_page)
    actions = [{"op": "view", "mode": mode, "qty": "disp"}] + [
        {"op": "view", "svd": on, "mode": mode, "qty": "disp"} for on in (False, True)
    ]
    opened, off, on = _harness(node, transient_page, actions)
    assert opened["svd"] is True  # built with svd on
    resp = data["responses"]
    for res, svd in ((off, False), (on, True)):
        got = np.array(res["arrays"])[resp]
        want = _expected_views(data, mode, svd)
        assert np.allclose(got, want, rtol=0, atol=1e-9 * np.abs(want).max())
    assert on["events"] == [e["sample"] for e in data["events"]] and off["events"] == [e["sample"] for e in data["eventsRaw"]]
    assert not np.allclose(np.array(on["arrays"])[resp], np.array(off["arrays"])[resp])  # the switch changes the view
    if mode != "el":  # the control channel is never cleaned
        c = data["meta"]["control"]
        assert on["arrays"][c] == off["arrays"][c]


def test_transient_viewer_opens_in_the_state_it_was_built_with(node, tmp_path):
    model = build_box_model()
    write_test(tmp_path / "shock", model, simulate_shock(model))
    test = load_test(tmp_path / "shock")
    page = tmp_path / "off.html"
    build_transient_viewer(run_transient(test, highpass_hz=10.0, svd=False), page)
    opened, on = _harness(node, page, [{"op": "view", "mode": "el", "qty": "acc"}, {"op": "view", "svd": True, "mode": "el", "qty": "acc"}])
    data = _page_data(page)
    assert opened["svd"] is False and opened["events"] == [e["sample"] for e in data["eventsRaw"]]
    assert on["svd"] is True and on["events"] == [e["sample"] for e in data["events"]]


def test_transient_viewer_without_svd_data_keeps_the_switch_off(node, tmp_path, transient_page):
    """A page with no noise matrix (e.g. hand-built data) cannot switch the cleaning on."""
    html = transient_page.read_text(encoding="utf-8")
    data = _page_data(transient_page)
    data["svdNoise"] = []
    page = tmp_path / "nosvd.html"
    page.write_text(html.replace(DATA.search(html).group(1), embed_json(data)), encoding="utf-8")
    opened, tried = _harness(node, page, [{"op": "view", "mode": "el", "qty": "disp"}, {"op": "view", "svd": True, "mode": "el", "qty": "disp"}])
    assert opened["svd"] is False and tried["svd"] is False


# ---------- both viewers: typed view angles ----------


def test_camera_code_is_the_same_in_both_viewers():
    blocks = [CAMERA_BLOCK.findall(t.read_text(encoding="utf-8")) for t in TEMPLATES]
    assert all(len(b) == 1 for b in blocks) and blocks[0] == blocks[1]


@pytest.mark.parametrize("page", ["spectral_page", "transient_page"])
def test_typed_view_angles_and_their_sync_with_presets_drag_and_wheel(node, request, page):
    deg = math.pi / 180
    steps = [
        {},  # as opened: the Iso preset
        {"type": {"viewAz": "45"}},
        {"type": {"viewEl": "120"}},  # past the top: upside down, no clamp
        {"type": {"viewAz": "270"}},  # wrapped to (-180, 180]
        {"type": {"viewZoom": "1000"}},  # clamped to the wheel's 500 %
        {"type": {"viewAz": "", "viewEl": "abc"}},  # invalid: nothing changes, the fields show the camera
        {"preset": "xy"},
        {"type": {"viewAz": "0", "viewEl": "0"}},  # typed into a preset: it lights up
        {"drag": [100, -50]},  # 0.01 rad per pixel
        {"wheel": 1000},
        {"dblclick": True},
        {"type": {"viewAz": "-179.96", "viewEl": "22.04", "viewZoom": "100.4"}},  # rounds, then wraps
        {"drag": [100, 100], "wheel": 500, "dblclick": True, "gifBusy": True},  # all ignored while a GIF records
        {"type": {"viewAz": "540", "viewEl": "-90"}},
    ]
    r = _harness(node, request.getfixturevalue(page), [{"op": "camera", **s} for s in steps])

    def state(i):
        x = r[i]
        return (round(x["yaw"] / deg, 6), round(x["pitch"] / deg, 6), round(x["zoom"], 6), x["az"], x["el"], x["zoomField"], x["on"])

    assert state(0) == (-35, 22, 1, "-35", "22", "100", ["iso"])
    assert state(1) == (45, 22, 1, "45", "22", "100", [])
    assert state(2) == (45, 120, 1, "45", "120", "100", [])
    assert state(3) == (-90, 120, 1, "-90", "120", "100", [])
    assert state(4) == (-90, 120, 5, "-90", "120", "500", [])
    assert state(5) == state(4)
    assert state(6) == (0, 90, 1, "0", "90", "100", ["xy"])
    assert state(7) == (0, 0, 1, "0", "0", "100", ["xz"])
    assert r[8]["yaw"] == pytest.approx(1.0) and r[8]["pitch"] == pytest.approx(-0.5)
    assert (r[8]["az"], r[8]["el"], r[8]["on"]) == ("57.3", "-28.6", [])
    assert r[9]["zoom"] == pytest.approx(math.exp(-1)) and r[9]["zoomField"] == "37"
    assert state(10) == (-35, 22, 1, "-35", "22", "100", ["iso"])
    assert r[10]["tag"] == "az -35°, el 22°" and r[8]["tag"] == "az 57.3°, el -28.6°"  # captions record the view
    assert state(11) == (180, 22, 1, "180", "22", "100", [])
    assert state(12) == state(11)
    assert state(13) == (180, -90, 1, "180", "-90", "100", [])


@pytest.mark.parametrize("page", ["spectral_page", "transient_page"])
def test_elevation_goes_all_the_way_round(node, request, page):
    deg = math.pi / 180
    px = 30 * deg / 0.01  # pixels of drag for 30 degrees
    steps = [
        {"type": {"viewAz": "-35", "viewEl": "158"}},  # Iso with Z pointing down
        {"type": {"viewEl": "270"}},
        {"type": {"viewEl": "202"}},
        {"type": {"viewEl": "-180"}},
        {"type": {"viewAz": "0", "viewEl": "80"}, "drag": [0, px]},  # over the top, no clamp
        {"type": {"viewEl": "170"}, "drag": [0, px]},  # and on round past 180
        {"type": {"viewEl": "158"}, "drag": [100, 0]},  # upside down: horizontal drag reversed
        {"type": {"viewEl": "22"}, "drag": [100, 0]},
        {"type": {"viewAz": "0", "viewEl": "80"}, "drag": [[0, px], [100, px]]},  # one drag over the top, then sideways
        {"preset": "iso"},
    ]
    r = _harness(node, request.getfixturevalue(page), [{"op": "camera", **s} for s in steps])
    assert (r[0]["az"], r[0]["el"], r[0]["on"]) == ("-35", "158", [])
    # The page's own project(): [right, up, depth] of the unit X, Y, Z (depth: larger is farther).
    iso, flipped = r[9]["axes"], r[0]["axes"]
    for i in (0, 1):  # X and Y where Iso draws them ...
        assert flipped[i][:2] == pytest.approx(iso[i][:2], abs=1e-9)
    assert flipped[2][1] == pytest.approx(-iso[2][1]) and iso[2][1] > 0  # ... and Z pointing down,
    assert iso[2][2] < 0 and flipped[2][2] < 0  # and +Z nearer the viewer (drawn later) in both: seen from above
    assert [x["el"] for x in r[1:4]] == ["-90", "-158", "180"]
    assert r[3]["pitch"] == pytest.approx(math.pi)
    assert r[4]["pitch"] == pytest.approx(110 * deg) and r[4]["el"] == "110"
    assert r[5]["pitch"] == pytest.approx(-160 * deg) and r[5]["el"] == "-160"
    assert r[6]["yaw"] - r[5]["yaw"] == pytest.approx(-1.0)  # 100 px right turns the other way upside down
    assert r[7]["yaw"] - r[6]["yaw"] == pytest.approx(1.0)
    # The drag is re-anchored where it crosses the top, so moving right afterwards turns the flipped way.
    assert r[8]["pitch"] == pytest.approx(110 * deg) and r[8]["yaw"] == pytest.approx(-1.0)


# The data keys each kind of page looks for and does not find: what its writer leaves out on purpose
# (one control: no per-bin table scale; field data: no table motion). Any other miss is a key the
# writer and the page script name differently.
ABSENT_KEYS = {
    "spectral": {"data.tableScale"},
    "spectral-multi": set(),
    "spectral-field": {"data.tableScale"},
    "transient": set(),
    "transient-field": {"data.tableAcc", "data.tableDisp"},
}


@pytest.fixture(scope="module")
def audit_pages(tmp_path_factory, spectral_page, transient_page) -> dict[str, Path]:
    """One page of each kind: spectral with one control, several controls and field data; transient
    with a control and field data."""
    d = tmp_path_factory.mktemp("audit")
    field = load_test(TESTDATA / "parity-field")
    pages = {"spectral": spectral_page, "transient": transient_page}
    pages["spectral-multi"] = build_viewer(run(load_test(TESTDATA / "parity-multi")), d / "multi.html")
    pages["spectral-field"] = build_viewer(run(field), d / "field.html")
    pages["transient-field"] = build_transient_viewer(run_transient(field, highpass_hz=10.0), d / "transient-field.html")
    return pages


@pytest.mark.parametrize("kind", list(ABSENT_KEYS))
def test_viewer_reads_only_data_keys_the_writer_emits(node, audit_pages, kind):
    """The export buttons, every view, peak or event, a channel picked in the table and the plot
    tooltip: the page reads no data key its writer does not emit (a key renamed on one side only
    would read as undefined) and no view-state member the state does not hold, and the header,
    readouts and lists show no undefined or NaN."""
    page = audit_pages[kind]
    data = _page_data(page)
    transient = kind.startswith("transient")
    select = [e["sample"] for e in data["events"]][:3] if transient else [p["bin"] for p in data["peaks"]][:3]
    assert select, "the page has no peak or event to select"
    texts = (
        ["meta", "eventHint", "events", "rMax", "keySelName", "histTip"]
        if transient
        else ["meta", "specTitle", "peaks", "rMax", "keySelName", "specTip"]
    )
    exports = ("png3d", "pngHist", "savePage", "gif") if transient else ("png3d", "pngPlots", "savePage", "gif")
    audit = {
        "op": "audit",
        "modes": ["abs", "rel", "el"] if data["meta"]["control"] >= 0 else ["abs"],
        "select": select,
        "channel": data["responses"][0],
        "hover": ["histOv"] if transient else ["specOv", "cohOv"],
        "ids": texts,
    }
    if transient:
        audit["qtys"] = ["disp", "acc"]
    *_, res = _harness(node, page, [{"op": "click", "id": i} for i in exports] + [audit])
    assert set(res["missing"]) == ABSENT_KEYS[kind]
    for element, text in res["text"].items():
        assert "undefined" not in text and "NaN" not in text, (element, text)
        assert text.strip(" |"), f"{element} is empty"
