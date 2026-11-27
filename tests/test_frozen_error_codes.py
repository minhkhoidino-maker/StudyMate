# FROZEN (Agent 3, approved 2026-11-28): change only with the lead's OK.
"""Every error code the backend can send is listed in the error table of docs/api.md
(AGENTS.md 5.4; BUG-17)."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CODE = re.compile(r"AppError\(\s*\"([A-Z][A-Z0-9_]+)\"")
TABLE_ROW = re.compile(r"^\| ([A-Z][A-Z0-9_]+) \| [0-9–-]+ \|", re.M)


def _emitted() -> set[str]:
    codes = set()
    for path in (ROOT / "src").rglob("*.py"):
        codes |= set(CODE.findall(path.read_text(encoding="utf-8")))
    errors = (ROOT / "src" / "core" / "errors.py").read_text(encoding="utf-8")
    codes |= set(re.findall(r"\d{3}: \"([A-Z_]+)\"", errors))  # mapped HTTP errors
    codes |= set(re.findall(r"code = .*?\"([A-Z_]+)\"\)", errors))  # the fallback code
    return codes


def _documented() -> set[str]:
    return set(TABLE_ROW.findall((ROOT / "docs" / "api.md").read_text(encoding="utf-8")))


@pytest.mark.xfail(strict=True, reason="BUG-17")
def test_every_emitted_error_code_is_documented():
    """A code the API can send but docs/api.md does not list is a contract gap (BUG-17)."""
    assert sorted(_emitted() - _documented()) == []


@pytest.mark.xfail(strict=True, reason="BUG-17")
def test_free_slot_endpoints_document_move_rejected():
    """A new busy or class slot that cannot push the sessions it covers answers 409
    MOVE_REJECTED; the free-slot rows say so (SCH-03, BUG-17)."""
    rows = [
        line
        for line in (ROOT / "docs" / "api.md").read_text(encoding="utf-8").splitlines()
        if re.match(r"\| (POST|PUT) \| /free-slots", line)
    ]
    assert len(rows) == 2 and all("MOVE_REJECTED" in row for row in rows)
