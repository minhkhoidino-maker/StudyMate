# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""Chat confirm cards for sessions and task deletion read the same data as the planner
(CHT-02, ADR 0008; BUG-05, BUG-14)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.db import SessionLocal
from src.models.tables import StudySessionRow
from src.planner.service import local_now

API = "/api/v1"


def _course_and_task(client: TestClient) -> int:
    course = client.post(f"{API}/courses", json={"code": "CSC1", "name": "Algo"}).json()
    deadline = (datetime.now(UTC) + timedelta(days=6)).isoformat()
    task = client.post(
        f"{API}/tasks",
        json={
            "course_id": course["id"],
            "title": "Lab 3 pointers",
            "type": "lab",
            "deadline": deadline,
            "est_hours": 2,
        },
    )
    assert task.status_code == 201
    return task.json()["id"]


def _plan(client: TestClient) -> dict:
    plan = client.post(f"{API}/plans/generate").json()
    return client.post(f"{API}/plans/{plan['id']}/accept").json()


@pytest.mark.xfail(strict=True, reason="BUG-05")
def test_move_card_proposes_a_time_with_the_default_week(signed_in: TestClient):
    """No saved free-time grid: the move card still proposes a free time that the planner
    accepts (CHT-02, SCH-09, ACC-06; BUG-05)."""
    _course_and_task(signed_in)
    assert signed_in.get(f"{API}/free-slots").json() == []
    assert _plan(signed_in)["sessions"]
    res = signed_in.post(f"{API}/chat", json={"text": "move my study session to tomorrow"})
    card = res.json()["action"]
    assert card["type"] == "session_change"
    move = card["payload"]["move"]
    assert move["start"] is not None and move["end"] is not None
    session_id = card["payload"]["session"]["id"]
    applied = signed_in.patch(f"{API}/sessions/{session_id}", json=move)
    assert applied.status_code == 200, applied.text


@pytest.mark.xfail(strict=True, reason="BUG-14")
def test_delete_card_counts_sessions_of_the_current_plan_only(signed_in: TestClient):
    """Old plan versions keep their rows; the card counts the sessions that will really be
    removed from the current plan (CHT-02, SCH-08; BUG-14)."""
    task_id = _course_and_task(signed_in)
    _plan(signed_in)
    current = _plan(signed_in)  # a second accepted version; the first keeps its rows
    today = local_now().date().isoformat()
    expected = sum(
        1
        for s in current["sessions"]
        if s["task_id"] == task_id and s["status"] == "planned" and s["on_date"] >= today
    )
    with SessionLocal() as db:
        every_plan = db.scalars(
            select(StudySessionRow).where(StudySessionRow.task_id == task_id)
        ).all()
    assert expected > 0 and len(every_plan) > expected  # the setup has old rows
    res = signed_in.post(f"{API}/chat", json={"text": "xóa task lab 3"})
    card = res.json()["action"]
    assert card["type"] == "task_delete"
    assert card["payload"]["sessions"] == expected
