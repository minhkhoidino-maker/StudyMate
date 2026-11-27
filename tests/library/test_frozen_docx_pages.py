# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""DOCX files are split into ~3000-character pages like TXT, and files already uploaded can be
processed again without losing the sources of their exam questions (LIB-02, LIB-05; BUG-10).
Lead's decision (2026-11-27): split every ~3000 characters and re-process existing files."""

import io

import pytest
from docx import Document
from docx.enum.text import WD_BREAK
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.db import SessionLocal
from src.models.tables import AttemptRow, ChunkRow, QuestionRow
from tests.exams.helpers import SENTENCES

API = "/api/v1"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _docx(paragraphs: list[str], break_after: int | None = None) -> bytes:
    doc = Document()
    for i, text in enumerate(paragraphs):
        paragraph = doc.add_paragraph(text)
        if break_after is not None and i == break_after:
            paragraph.add_run().add_break(WD_BREAK.PAGE)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _upload(client: TestClient, data: bytes) -> dict:
    res = client.post(f"{API}/files", files={"file": ("notes.docx", data, DOCX)})
    assert res.status_code == 202
    return client.get(f"{API}/files/{res.json()['id']}").json()


@pytest.mark.xfail(strict=True, reason="BUG-10")
def test_docx_without_page_breaks_is_split_into_pages(signed_in: TestClient):
    """About 15,000 characters without a page break become several pages (BUG-10)."""
    file = _upload(signed_in, _docx(SENTENCES * 40))
    assert file["status"] == "ready"
    assert file["page_count"] >= 5
    page = signed_in.get(f"{API}/files/{file['id']}/pages/2")
    assert page.status_code == 200
    assert 0 < len(page.json()["text"]) <= 3000


@pytest.mark.xfail(strict=True, reason="BUG-10")
def test_docx_page_breaks_are_kept(signed_in: TestClient):
    """A manual page break ends its page; the text after it starts the next (LIB-05, BUG-10)."""
    file = _upload(signed_in, _docx(["First page text.", "Second page text."], break_after=0))
    assert file["page_count"] == 2
    second = signed_in.get(f"{API}/files/{file['id']}/pages/2").json()
    assert second["text"] == "Second page text."


@pytest.mark.xfail(strict=True, reason="BUG-10")
def test_reprocessing_keeps_question_sources(signed_in: TestClient):
    """Processing existing DOCX files again links their questions and attempt copies to the
    new chunks (BUG-10)."""
    from src.library.service import reprocess_files

    file = _upload(signed_in, _docx(SENTENCES * 40))
    body = {
        "title": "Rec",
        "source_file_ids": [file["id"]],
        "settings": {"num_questions": 5, "types": ["multiple_choice", "true_false"]},
    }
    exam = signed_in.post(f"{API}/exams", json=body).json()
    attempt = signed_in.post(f"{API}/exams/{exam['id']}/attempts").json()
    with SessionLocal() as db:
        old_chunks = set(db.scalars(select(ChunkRow.id)))

    assert reprocess_files("docx") == 1

    with SessionLocal() as db:
        chunks = {c.id: c for c in db.scalars(select(ChunkRow))}
        assert chunks and not set(chunks) & old_chunks  # the chunks were rebuilt
        questions = db.scalars(select(QuestionRow).where(QuestionRow.exam_id == exam["id"])).all()
        assert questions and all(q.source_chunk_id in chunks for q in questions)
        copies = db.get(AttemptRow, attempt["id"]).questions
        assert copies and all(q["source_chunk_id"] in chunks for q in copies)
