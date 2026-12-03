"""The documentation figures made by the tool must be rebuilt whenever the processing changes."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GENERATOR = ROOT / "testdata" / "generate" / "make_doc_figures.py"
NUMBER = re.compile(r"-?\d+(?:\.(\d+))?")


def _generator():
    spec = importlib.util.spec_from_file_location("make_doc_figures", GENERATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_transient_svd_figure_is_current():
    """Rebuild docs/images/transient-svd.svg and compare it with the committed file.

    The text must match exactly once numbers are taken out; each number may differ by one unit
    of its last printed digit, so a rounding flip from platform floating-point differences does
    not fail the test, but a change in the processing or the figure does.
    """
    gen = _generator()
    committed = gen.OUT.read_text(encoding="utf-8")
    fresh = gen.build_svg()
    stale = "docs/images/transient-svd.svg is out of date: run testdata/generate/make_doc_figures.py"
    assert NUMBER.sub("#", fresh) == NUMBER.sub("#", committed), stale
    for a, b in zip(NUMBER.finditer(fresh), NUMBER.finditer(committed)):
        unit = 10.0 ** -len(a.group(1) or "")
        assert abs(float(a.group()) - float(b.group())) <= 1.01 * unit, f"{stale} ({a.group()} vs {b.group()})"


def test_transient_svd_figure_is_referenced_and_safe():
    svg = (ROOT / "docs" / "images" / "transient-svd.svg").read_text(encoding="utf-8")
    assert "<script" not in svg and "href" not in svg  # a static image: nothing to run or fetch
    assert "prefers-color-scheme: dark" in svg  # readable on a dark page too
    for doc in ("docs/method.md", "docs/how-to-use.md"):
        assert "images/transient-svd.svg" in (ROOT / doc).read_text(encoding="utf-8"), f"{doc} should show the figure"
