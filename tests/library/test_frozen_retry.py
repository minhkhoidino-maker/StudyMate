# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""Retry is only for failed files (LIB-02; BUG-08). Lead's decision (2026-11-27): any other
status is refused with 409 FILE_NOT_FAILED, so the chunks that exam questions cite are never
rebuilt behind the student's back."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.db import SessionLocal
from src.models.schemas import FileStatus
from src.models.tables import QuestionRow, StoredFileRow
from tests.exams.helpers import make_exam

API = "/api/v1"


def _sources(exam_id: int) -> list[int | None]:
    with SessionLocal() as db:
        rows = db.scalars(select(QuestionRow).where(QuestionRow.exam_id == exam_id))
        return [row.source_chunk_id for row in rows]


@pytest.mark.xfail(strict=True, reason="BUG-08")
def test_retry_of_a_ready_file_is_refused_and_keeps_question_sources(signed_in: TestClient):
    """A ready file used by an exam: 409 FILE_NOT_FAILED, its questions keep their source."""
    exam = make_exam(signed_in)
    file_id = exam["source_file_ids"][0]
    before = _sources(exam["id"])
    assert before and all(before)
    res = signed_in.post(f"{API}/files/{file_id}/retry")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "FILE_NOT_FAILED"
    assert _sources(exam["id"]) == before


@pytest.mark.xfail(strict=True, reason="BUG-08")
def test_retry_of_a_processing_file_is_refused(signed_in: TestClient):
    """A file still processing is not started a second time (BUG-08)."""
    up = signed_in.post(
        f"{API}/files", files={"file": ("a.txt", b"Some notes here.", "text/plain")}
    )
    with SessionLocal() as db:
        db.get(StoredFileRow, up.json()["id"]).status = FileStatus.processing.value
        db.commit()
    res = signed_in.post(f"{API}/files/{up.json()['id']}/retry")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "FILE_NOT_FAILED"


def test_retry_of_a_failed_file_works(signed_in: TestClient):
    """A failed file goes back to processing and can become ready (LIB-02)."""
    up = signed_in.post(f"{API}/files", files={"file": ("empty.txt", b"   ", "text/plain")})
    file_id = up.json()["id"]
    assert signed_in.get(f"{API}/files/{file_id}").json()["status"] == "failed"
    res = signed_in.post(f"{API}/files/{file_id}/retry")
    assert res.status_code == 202


def test_retry_of_someone_elses_file_is_not_found(signed_in: TestClient):
    """Another student's id is 404, whatever its status (LIB-02, ownership)."""
    assert signed_in.post(f"{API}/files/9999/retry").status_code == 404
