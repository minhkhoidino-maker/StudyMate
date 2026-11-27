# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""An exam card built by the AI only names the student's own course (EXM-15; BUG-15)."""

import pytest
from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.models.schemas import ExamCreate, ExamSettings
from tests.exams.helpers import TEXT

API = "/api/v1"


def _card(client: TestClient, course_id: int) -> dict:
    up = client.post(f"{API}/files", files={"file": ("rec.txt", TEXT.encode(), "text/plain")})
    file_id = up.json()["id"]
    StubClient.register(
        ExamCreate,
        lambda s, u: ExamCreate(
            title="Recursion",
            course_id=course_id,
            source_file_ids=[file_id],
            settings=ExamSettings(num_questions=5),
        ),
    )
    res = client.post(f"{API}/chat", json={"text": "create an exam from my recursion notes"})
    action = res.json()["action"]
    assert action["type"] == "exam_settings"
    return action["payload"]


@pytest.mark.xfail(strict=True, reason="BUG-15")
def test_unknown_course_from_the_ai_is_dropped(signed_in: TestClient):
    """A course id the student does not own is left out, so "Create" works (BUG-15)."""
    payload = _card(signed_in, course_id=9999)
    assert payload["exam"]["course_id"] is None
    assert signed_in.post(f"{API}/exams", json=payload["exam"]).status_code == 201


def test_own_course_from_the_ai_is_kept(signed_in: TestClient):
    """The student's own course stays on the card (EXM-15)."""
    course = signed_in.post(f"{API}/courses", json={"code": "CSC1", "name": "Algo"}).json()
    payload = _card(signed_in, course_id=course["id"])
    assert payload["exam"]["course_id"] == course["id"]
    assert signed_in.post(f"{API}/exams", json=payload["exam"]).status_code == 201
