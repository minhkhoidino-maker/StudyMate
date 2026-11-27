# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""The text splitter always ends and keeps every character (LIB-02, BUG-01).

The splitter runs in a child process with a time limit, so a regression fails the test instead
of hanging the whole suite.
"""

import multiprocessing as mp
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

API = "/api/v1"
LIMIT_S = 10
LONG_AFTER_BREAK = "a" * 2000 + "\n" + "b" * 5000
BREAK_FIRST = "\n" + "x" * 9000


def _split(text: str, queue) -> None:
    from src.library.parsing import _split_text

    queue.put(_split_text(text))


def _extract_txt(path: str, queue) -> None:
    from src.library.parsing import extract_pages

    queue.put(extract_pages(Path(path), "txt"))


def _run(target, arg) -> list[str]:
    """Run target(arg) in a child process; fail when it does not finish in LIMIT_S seconds."""
    ctx = mp.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(target=target, args=(arg, queue))
    proc.start()
    try:
        return queue.get(timeout=LIMIT_S)
    except Exception:  # noqa: BLE001 - queue.Empty: the child is still looping
        pytest.fail(f"text splitting did not finish within {LIMIT_S} s")
    finally:
        proc.join(1)
        if proc.is_alive():
            proc.terminate()


def _letters(text: str) -> str:
    return "".join(text.split())


BUG_01 = pytest.mark.xfail(strict=True, reason="BUG-01")


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(LONG_AFTER_BREAK, marks=BUG_01),
        pytest.param(BREAK_FIRST, marks=BUG_01),
        "short text",
        "",
    ],
)
def test_split_text_ends_and_keeps_all_text(text: str):
    """A long paragraph after a line break is split, nothing is lost (LIB-02, BUG-01)."""
    pages = _run(_split, text)
    assert _letters("".join(pages)) == _letters(text)
    assert all(len(p) <= 3000 for p in pages)
    if text.strip():
        assert all(p.strip() for p in pages)


@BUG_01
def test_txt_and_photo_text_split_the_same_way(tmp_path: Path):
    """TXT/MD files and the text read from photos use one splitter (LIB-02, LIB-13, BUG-01)."""
    path = tmp_path / "notes.txt"
    path.write_text(LONG_AFTER_BREAK, encoding="utf-8")
    assert _run(_extract_txt, str(path)) == _run(_split, LONG_AFTER_BREAK)


@BUG_01
def test_long_line_markdown_upload_becomes_ready(signed_in: TestClient):
    """A Markdown file with a long paragraph after a line break is indexed (LIB-02, BUG-01)."""
    _run(_split, LONG_AFTER_BREAK)  # fails fast instead of hanging the upload below
    text = "# Notes\n" + ("Recursion calls itself until a base case stops it. " * 120)
    res = signed_in.post(
        f"{API}/files", files={"file": ("notes.md", text.encode(), "text/markdown")}
    )
    assert res.status_code == 202
    file = signed_in.get(f"{API}/files/{res.json()['id']}").json()
    assert file["status"] == "ready"
    assert file["page_count"] >= 3
