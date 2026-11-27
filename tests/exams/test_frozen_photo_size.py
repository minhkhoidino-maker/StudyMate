# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""An answer photo is never read past its size limit (EXM-25, R7; BUG-23)."""

import pytest
from fastapi.testclient import TestClient

from src.exams import service
from src.models.schemas import OcrResult

API = "/api/v1"
LIMIT = service.MAX_PHOTO_MB * 1024 * 1024


@pytest.mark.xfail(strict=True, reason="BUG-23")
def test_router_reads_at_most_one_byte_past_the_limit(signed_in: TestClient, monkeypatch):
    """A 9 MB upload reaches the service cut to limit + 1 bytes, enough to refuse it (BUG-23)."""
    seen: list[int] = []

    def fake(db, user, attempt_id, question_id, data, mime_type):
        seen.append(len(data))
        return OcrResult(text="", confidence=0)

    monkeypatch.setattr(service, "read_answer_photo", fake)
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (9 * 1024 * 1024)
    signed_in.post(
        f"{API}/attempts/1/photo",
        data={"question_id": "1"},
        files={"file": ("answer.png", big, "image/png")},
    )
    assert seen and seen[0] <= LIMIT + 1


def test_too_large_photo_is_refused(signed_in: TestClient):
    """413 FILE_TOO_LARGE is still the answer for a big photo (EXM-25)."""
    from tests.exams.helpers import make_exam, start

    exam = make_exam(signed_in)
    essay = {
        "type": "essay",
        "text": "Explain recursion and why it needs a base case.",
        "correct_answer": "A function calls itself on a smaller input and stops at a base case.",
    }
    qid = signed_in.post(f"{API}/exams/{exam['id']}/questions", json=essay).json()["id"]
    attempt = start(signed_in, exam["id"])
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (9 * 1024 * 1024)
    res = signed_in.post(
        f"{API}/attempts/{attempt['id']}/photo",
        data={"question_id": str(qid)},
        files={"file": ("answer.png", big, "image/png")},
    )
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "FILE_TOO_LARGE"
