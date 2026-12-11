# FROZEN (Agent 3, approved 2026-11-28): change only with the lead's OK.
"""Only the newest plan preview is kept; "Add to schedule" on an older one says it was replaced
(SCH-04, SCH-07, CHT-02; BUG-22). Lead's decision (2026-11-28): 409 PLAN_REPLACED, not a bare
404.

v2 WP10 (ADR 0020, R44): `POST /plans/generate` saves the plan at once; only the chat still makes
drafts, so the tests make theirs there."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.db import SessionLocal
from src.models.tables import StudySessionRow

API = "/api/v1"


def _setup(client: TestClient) -> None:
    course = client.post(f"{API}/courses", json={"code": "CSC1", "name": "Algo"}).json()
    deadline = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    body = {
        "course_id": course["id"],
        "title": "Lab 3",
        "type": "lab",
        "deadline": deadline,
        "est_hours": 2,
    }
    assert client.post(f"{API}/tasks", json=body).status_code == 201


def _draft(client: TestClient) -> dict:
    """The plan on the chat's "Add to schedule" card, not in the schedule yet (CHT-02)."""
    res = client.post(f"{API}/chat", json={"text": "plan my week"}).json()
    plan = res["action"]["payload"]["plan"]
    assert plan["accepted"] is False
    return plan


def _sessions_of(plan_id: int) -> int:
    with SessionLocal() as db:
        query = select(func.count()).where(StudySessionRow.plan_id == plan_id)
        return db.scalar(query.select_from(StudySessionRow))


def test_an_older_preview_answers_plan_replaced(signed_in: TestClient):
    """Two previews: the first one's button gets 409 PLAN_REPLACED (BUG-22)."""
    _setup(signed_in)
    old = _draft(signed_in)
    new = _draft(signed_in)
    res = signed_in.post(f"{API}/plans/{old['id']}/accept")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "PLAN_REPLACED"
    assert signed_in.post(f"{API}/plans/{new['id']}/accept").status_code == 200


def test_a_preview_older_than_an_accepted_plan_is_replaced(signed_in: TestClient):
    """A preview made before the plan that was accepted is replaced too (SCH-07, BUG-22)."""
    _setup(signed_in)
    old = _draft(signed_in)
    new = _draft(signed_in)
    assert signed_in.post(f"{API}/plans/{new['id']}/accept").status_code == 200
    res = signed_in.post(f"{API}/plans/{old['id']}/accept")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "PLAN_REPLACED"


def test_only_the_newest_preview_keeps_its_sessions(signed_in: TestClient):
    """An older preview holds no sessions any more, and the new one never reuses its id: SQLite
    gave a deleted preview's id to the next one, so an old button accepted the new plan (BUG-22)."""
    _setup(signed_in)
    old = _draft(signed_in)
    new = _draft(signed_in)
    assert new["id"] != old["id"]
    assert _sessions_of(old["id"]) == 0
    assert _sessions_of(new["id"]) == len(new["sessions"]) > 0


def test_an_unknown_plan_is_not_found(signed_in: TestClient):
    """An id that never existed (or is someone else's) stays 404 (SCH-04)."""
    assert signed_in.post(f"{API}/plans/9999/accept").status_code == 404
