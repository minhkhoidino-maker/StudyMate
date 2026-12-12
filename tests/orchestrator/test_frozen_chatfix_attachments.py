# FROZEN (chat composer fixes, 2026-11-28): change only with the lead's OK.
"""A file attached to a chat message reaches the pipeline and its passages reach the prompt, even
when the file is still being read; the teaching protocols start without a "guided" flag from the
browser (CHT-07, CHT-14, CHT-17)."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from src.db import SessionLocal
from src.models.tables import StoredFileRow
from src.orchestrator import pipeline
from tests.orchestrator.protocol_helpers import (
    LECTURE,
    chat,
    choices,
    register_plans,
    upload,
)


def _set_status(file_id: int, status: str) -> None:
    with SessionLocal() as db:
        row = db.scalars(select(StoredFileRow).where(StoredFileRow.id == file_id)).one()
        row.status = status
        db.commit()


def test_lesson_from_an_attached_file_uses_its_passages(signed_in: TestClient, recorder):
    """ "dạy mình …" with the file attached: the answer cites the file and the file's text is in
    the prompt. Changed by ADR 0020 / D26: chat file lessons moved to the Lecture module, so no
    diagnostic chips any more."""
    register_plans()
    file_id = upload(signed_in, "oop.txt", LECTURE)
    res = chat(signed_in, "dạy mình chương 3 trong file này", attached_file_ids=[file_id])
    assert not choices(res, "diagnostic")
    assert {s["file_id"] for s in res["sources"]} == {file_id}
    assert any("Đa hình" in user for _, _, user in recorder)


def test_english_teach_me_starts_without_the_flag(signed_in: TestClient, recorder):
    """ "teach me about this file" is enough: it is answered from the file. Changed by ADR 0020 /
    D26: the lesson itself is the Lecture module's now."""
    register_plans()
    file_id = upload(signed_in, "oop.txt", LECTURE)
    res = chat(signed_in, "teach me about this file", attached_file_ids=[file_id])
    assert res["sources"] and res["sources"][0]["file_id"] == file_id


def test_message_waits_for_a_file_that_is_still_processing(
    signed_in: TestClient, recorder, monkeypatch
):
    """A file read finishing during the wait is used by the same message."""
    register_plans()
    file_id = upload(signed_in, "oop.txt", LECTURE)
    _set_status(file_id, "processing")
    naps: list[float] = []

    def nap(seconds: float) -> None:
        naps.append(seconds)
        _set_status(file_id, "ready")  # the background job finishes meanwhile

    monkeypatch.setattr(pipeline.time, "sleep", nap)
    res = chat(signed_in, "dạy mình chương 3 trong file này", attached_file_ids=[file_id])
    assert naps, "the pipeline did not wait"
    assert {s["file_id"] for s in res["sources"]} == {file_id}


def test_message_says_so_when_the_file_is_never_ready(signed_in: TestClient, recorder, monkeypatch):
    """No silent answer without the file: the reply says it is still being processed."""
    file_id = upload(signed_in, "oop.txt", LECTURE)
    _set_status(file_id, "processing")
    recorder.clear()  # the upload's own analysis call
    monkeypatch.setattr(pipeline, "ATTACH_WAIT_S", 0.0)
    res = chat(signed_in, "dạy mình chương 3 trong file này", attached_file_ids=[file_id])
    assert "xử lý" in res["text"] and res["sources"] == []
    assert not recorder  # no AI call was made without the file


def test_guided_stays_on_after_teach_me_without_the_flag(signed_in: TestClient, recorder):
    """The first message asks to be taught; the next ("ok") is a lesson step although the browser
    sends no guided flag."""
    first = chat(signed_in, "teach me recursion", guided=False)
    second = chat(signed_in, "ok", conversation_id=first["conversation_id"], guided=False)
    assert second["route"] == "explain"
