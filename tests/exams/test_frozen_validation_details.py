# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""A refused question edit uses the documented error shape: `details` is a list of
{field, msg} (docs/api.md, EXM-04, EXM-05; BUG-17)."""

import pytest
from fastapi.testclient import TestClient

from tests.exams.helpers import API, make_exam

QUESTION = {
    "type": "multiple_choice",
    "text": "Which structure stores recursive call frames?",
    "options": ["Stack", "Queue", "Heap", "Tree"],
    "correct_answer": "Stack",
}


@pytest.mark.xfail(strict=True, reason="BUG-17")
def test_invalid_question_edit_lists_field_errors(signed_in: TestClient):
    """Three options for a multiple-choice question: 422 with a list of {field, msg}."""
    exam = make_exam(signed_in)
    qid = signed_in.post(f"{API}/exams/{exam['id']}/questions", json=QUESTION).json()["id"]
    res = signed_in.patch(f"{API}/questions/{qid}", json={"options": ["Stack", "Queue", "Heap"]})
    assert res.status_code == 422
    error = res.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert isinstance(error["details"], list) and error["details"]
    assert all(set(d) == {"field", "msg"} for d in error["details"])
