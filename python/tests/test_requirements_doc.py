"""The requirements baseline in docs/se/requirements.md must stay internally consistent.

The file is kept by hand: system requirements (SYS-nn) in section 2, detailed requirements
(DSR-<area>-<nn>) in section 3, each with one SYS parent, and a status count table in section 4.
These tests catch the drift that hand edits cause: a broken parent link, a SYS status that no
longer matches its children, a stale count, or a cited test that was renamed or removed.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = ROOT / "docs" / "se" / "requirements.md"
NEEDS_DOC = ROOT / "docs" / "se" / "needs.md"
PYTHON_TESTS = ROOT / "python" / "tests"
MATLAB_TESTS = ROOT / "matlab" / "tests" / "run_tests.m"

# Best to worst, as defined in requirements.md section 1; a SYS takes the worst of its children.
STATUS_ORDER = [
    "Verified",
    "Verified (Py)",
    "Verified (Py), MATLAB gap",
    "Partly verified",
    "Implemented, unverified",
    "In progress",
    "Not implemented",
]


def _section(text: str, number: int) -> str:
    """Return the text of top-level section `number` (from its '## n.' heading to the next one)."""
    start = text.index(f"\n## {number}. ")
    end = text.find("\n## ", start + 1)
    return text[start : end if end != -1 else len(text)]


def _rows(section: str, prefix: str, n_cells: int) -> list[list[str]]:
    """Table rows of a section whose first cell starts with `prefix`, split into stripped cells."""
    rows = []
    for line in section.splitlines():
        if line.startswith(f"| {prefix}"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            assert len(cells) == n_cells, f"expected {n_cells} cells: {line[:80]}"
            rows.append(cells)
    return rows


def _row_id(cell: str) -> str:
    """The ID in a first cell, without markers such as '*(new)*'."""
    return cell.split()[0]


def _category(status: str) -> str:
    """Map a status cell to one of STATUS_ORDER, as the note rule in section 1 defines it.

    A cell is a status name alone, or followed by a note in parentheses ("In progress (PR #38)").
    "Verified (Py); MATLAB <what is missing>" is the category "Verified (Py), MATLAB gap".
    Anything else (e.g. "Verified; MATLAB ...") is rejected rather than guessed.
    """
    if status.startswith("Verified (Py); MATLAB "):
        return "Verified (Py), MATLAB gap"
    for name in sorted(STATUS_ORDER, key=len, reverse=True):  # longest first: "Verified (Py)" before "Verified"
        if status == name or status.startswith(name + " ("):
            return name
    raise AssertionError(f"unknown status: {status!r}")


@pytest.fixture(scope="module")
def doc() -> dict:
    """The parsed requirements document: its text and its SYS and DSR table rows."""
    text = REQUIREMENTS.read_text(encoding="utf-8")
    # SYS: ID | Requirement | Parent need(s) | Method | Status | Detailed requirements
    sys_rows = _rows(_section(text, 2), "SYS-", 6)
    # DSR: ID | Parent | Requirement | Rationale | Method | Verified by | Status | Old ID
    dsr_rows = _rows(_section(text, 3), "DSR-", 8)
    return {"text": text, "sys": sys_rows, "dsr": dsr_rows}


def test_ids_are_unique(doc):
    for rows in (doc["sys"], doc["dsr"]):
        ids = [_row_id(row[0]) for row in rows]
        duplicates = [i for i, n in Counter(ids).items() if n > 1]
        assert not duplicates, f"duplicate IDs: {duplicates}"


def test_every_detailed_requirement_has_an_existing_parent_that_lists_it(doc):
    children = {_row_id(row[0]): set(re.findall(r"DSR-[A-Z]+-\d+[a-z]?", row[5])) for row in doc["sys"]}
    for row in doc["dsr"]:
        dsr_id, parent = _row_id(row[0]), row[1]
        assert parent in children, f"{dsr_id}: parent {parent} does not exist"
        assert dsr_id in children[parent], f"{parent} does not list its child {dsr_id}"
    listed = set().union(*children.values())
    assert listed == {_row_id(row[0]) for row in doc["dsr"]}, "SYS child lists name DSRs that do not exist"


def test_every_need_has_a_system_requirement_and_every_cited_need_exists(doc):
    text = NEEDS_DOC.read_text(encoding="utf-8")
    start = text.index("\n## Needs")
    needs_section = text[start : text.index("\n## ", start + 1)]  # only the needs table, not the findings
    needs = set(re.findall(r"^\| (N-\d\d) \|", needs_section, re.M))
    assert needs, "no needs found in needs.md"
    cited = set(re.findall(r"N-\d\d", " ".join(row[2] for row in doc["sys"])))
    assert not needs - cited, f"needs with no system requirement: {sorted(needs - cited)}"
    assert not cited - needs, f"system requirements cite needs that do not exist: {sorted(cited - needs)}"


def test_system_status_is_the_worst_child_status(doc):
    child_status: dict[str, list[str]] = {}
    for row in doc["dsr"]:
        child_status.setdefault(row[1], []).append(_category(row[6]))
    for row in doc["sys"]:
        sys_id = _row_id(row[0])
        assert sys_id in child_status, f"{sys_id} has no detailed requirements"
        expected = max(child_status[sys_id], key=STATUS_ORDER.index)
        assert _category(row[4]) == expected, f"{sys_id}: status {row[4]!r}, worst child {expected!r}"


def test_status_count_table_matches_the_rows(doc):
    section = _section(doc["text"], 4)
    header = "| Status | SYS | DSR |"
    assert header in section, "section 4 must open with the status count table"
    counts = {}
    for line in section[section.index(header) :].splitlines()[2:]:
        if not line.startswith("|"):
            break  # end of the count table
        status, n_sys, n_dsr = (cell.strip() for cell in line.strip().strip("|").split("|"))
        counts[status] = (int(n_sys), int(n_dsr))
    assert set(counts) == set(STATUS_ORDER), "the section 4 count table must list every status"
    sys_counts = Counter(_category(row[4]) for row in doc["sys"])
    dsr_counts = Counter(_category(row[6]) for row in doc["dsr"])
    for status in STATUS_ORDER:
        assert counts[status] == (sys_counts[status], dsr_counts[status]), f"count for {status!r}"
    totals = f"Counts: {len(doc['sys'])} system requirements, {len(doc['dsr'])} detailed requirements."
    assert totals in section, f"section 4 must state the totals as: {totals}"


def _python_tests() -> set[str]:
    """Names of all pytest functions in python/tests/test_*.py."""
    return {name for path in PYTHON_TESTS.glob("test_*.py") for name in re.findall(r"^def (test_\w+)", path.read_text(encoding="utf-8"), re.M)}


def _matlab_tests() -> set[str]:
    """Names of the MATLAB tests registered (as function handles) in run_tests.m."""
    return set(re.findall(r"@(test[A-Z]\w*)", MATLAB_TESTS.read_text(encoding="utf-8")))


def test_every_cited_test_exists(doc):
    cited_python = set(re.findall(r"`(test_[a-z0-9_]+)`", doc["text"]))
    cited_matlab = set(re.findall(r"`(test[A-Z]\w*)`", doc["text"]))
    assert not cited_python - _python_tests(), f"cited Python tests that do not exist: {sorted(cited_python - _python_tests())}"
    assert not cited_matlab - _matlab_tests(), f"cited MATLAB tests that are not registered: {sorted(cited_matlab - _matlab_tests())}"


def test_every_test_traces_to_a_detailed_requirement(doc):
    """Section 4.3 states that no test is untraced; a new test must be cited by some DSR row."""
    detailed = _section(doc["text"], 3)
    cited = set(re.findall(r"`(test_[a-z0-9_]+)`", detailed)) | set(re.findall(r"`(test[A-Z]\w*)`", detailed))
    untraced = (_python_tests() | _matlab_tests()) - cited
    assert not untraced, f"tests cited by no detailed requirement: {sorted(untraced)}"
