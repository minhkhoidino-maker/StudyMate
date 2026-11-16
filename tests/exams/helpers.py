"""Shared helpers for the exam tests: build an exam offline and read what the API hides."""

import re

from fastapi.testclient import TestClient
from sqlalchemy import select

from src.db import SessionLocal
from src.models.tables import AttemptRow, QuestionRow

API = "/api/v1"
SENTENCES = [
    "Recursion is a technique where a function calls itself.",
    "Every recursion needs a base case to stop.",
    "The stack stores each recursive call frame.",
    "A stack overflow happens when recursion never reaches the base case.",
    "Iteration can replace recursion using an explicit stack.",
    "Memoization stores results of recursive calls to avoid repeated work.",
    "Divide and conquer splits a problem into smaller recursive subproblems.",
]
TEXT = " ".join(SENTENCES * 40)
QUESTION_TAG = re.compile(r'<question id="(\d+)" type="(\w+)">(.*?)</question>', re.S)


def make_exam(
    client: TestClient, n: int = 5, types=("multiple_choice", "true_false"), **settings
) -> dict:
    """Upload the sample text and generate an exam with the offline question builder."""
    up = client.post(f"{API}/files", files={"file": ("rec.txt", TEXT.encode(), "text/plain")})
    body = {
        "title": "Rec",
        "source_file_ids": [up.json()["id"]],
        "settings": {"num_questions": n, "types": list(types), **settings},
    }
    res = client.post(f"{API}/exams", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def answer_key(exam_id: int) -> dict[int, str]:
    """Correct answers straight from the database: the review API hides them until practice."""
    with SessionLocal() as db:
        rows = db.scalars(select(QuestionRow).where(QuestionRow.exam_id == exam_id))
        return {row.id: row.correct_answer for row in rows}


def wrong_answer(question: dict, key: dict[int, str]) -> str:
    """An answer that is certainly wrong for this question."""
    correct = key[question["id"]]
    if question["type"] == "true_false":
        return "false" if correct == "true" else "true"
    if question["type"] == "multiple_choice":
        return next(o for o in question["options"] if o != correct)
    return "definitely not the answer"


def start(client: TestClient, exam_id: int, mode: str | None = None) -> dict:
    body = {"mode": mode} if mode else None
    res = client.post(f"{API}/exams/{exam_id}/attempts", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def check(client: TestClient, attempt_id: int, question_id: int, answer: str, **extra):
    body = {"question_id": question_id, "answer": answer, **extra}
    return client.post(f"{API}/attempts/{attempt_id}/check", json=body)


def practise_all(client: TestClient, exam_id: int) -> dict:
    """Answer every question correctly in practice and submit; returns the result."""
    key = answer_key(exam_id)
    attempt = start(client, exam_id)
    for question_id, answer in key.items():
        assert check(client, attempt["id"], question_id, answer).status_code == 200
    res = client.post(f"{API}/attempts/{attempt['id']}/submit")
    assert res.status_code == 200, res.text
    return res.json()


def backdate(attempt_id: int, minutes: int) -> None:
    """Pretend an attempt started `minutes` ago."""
    from datetime import timedelta

    with SessionLocal() as db:
        row = db.get(AttemptRow, attempt_id)
        row.started_at = row.started_at - timedelta(minutes=minutes)
        db.commit()
