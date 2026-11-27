# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""Archived courses and past sessions (SET-01, SCH-01, SCH-04, DSH-03, CHT-13; BUG-24, BUG-25).

Lead's decisions (2026-11-27): tasks of an archived course are not planned or suggested; a study
session may be added in the past (to log time already studied)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from src.planner.service import local_now

API = "/api/v1"


def _course_task(client: TestClient, code: str, title: str) -> tuple[int, int]:
    course = client.post(f"{API}/courses", json={"code": code, "name": f"Course {code}"}).json()
    deadline = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    body = {
        "course_id": course["id"],
        "title": title,
        "type": "lab",
        "deadline": deadline,
        "est_hours": 2,
    }
    task = client.post(f"{API}/tasks", json=body)
    assert task.status_code == 201
    return course["id"], task.json()["id"]


def _archive(client: TestClient, course_id: int) -> None:
    res = client.patch(f"{API}/courses/{course_id}", json={"archived": True})
    assert res.status_code == 200


@pytest.mark.xfail(strict=True, reason="BUG-25")
def test_archived_course_tasks_are_not_planned(signed_in: TestClient):
    """A new plan has sessions for the active course only (SCH-04, SET-01)."""
    _, active = _course_task(signed_in, "CSC1", "Lab active")
    old_course, archived = _course_task(signed_in, "CSC2", "Lab archived")
    _archive(signed_in, old_course)
    plan = signed_in.post(f"{API}/plans/generate").json()
    planned = {s["task_id"] for s in plan["sessions"]}
    assert planned == {active}
    assert str(archived) not in plan["shortfalls"]


@pytest.mark.xfail(strict=True, reason="BUG-25")
def test_archived_course_tasks_are_not_suggested(signed_in: TestClient):
    """The next-step suggestion and the chat suggestions skip it (DSH-03, CHT-13)."""
    old_course, _ = _course_task(signed_in, "CSC2", "Lab archived")
    _archive(signed_in, old_course)
    assert signed_in.get(f"{API}/dashboard/next").json()["kind"] == "nothing"
    prompts = signed_in.get(f"{API}/chat/suggestions").json()
    assert not any("Lab archived" in p for p in prompts)


def test_a_session_can_be_added_in_the_past(signed_in: TestClient):
    """Logging time already studied: a session yesterday is accepted (SCH-01, BUG-24)."""
    _, task = _course_task(signed_in, "CSC1", "Lab")
    yesterday = (local_now().date() - timedelta(days=1)).isoformat()
    body = {"task_id": task, "on_date": yesterday, "start": "09:00", "end": "10:00"}
    assert signed_in.post(f"{API}/sessions", json=body).status_code == 201


def test_sessions_of_an_archived_course_can_still_be_pushed(signed_in: TestClient):
    """A new busy slot moves a planned session even when its course is archived (SCH-03)."""
    course, task = _course_task(signed_in, "CSC1", "Lab")
    day = (local_now().date() + timedelta(days=2)).isoformat()
    body = {"task_id": task, "on_date": day, "start": "09:00", "end": "10:00", "locked": False}
    session = signed_in.post(f"{API}/sessions", json=body)
    assert session.status_code == 201
    _archive(signed_in, course)
    busy = {"kind": "busy", "on_date": day, "start": "09:00", "end": "10:00"}
    assert signed_in.post(f"{API}/free-slots", json=busy).status_code == 201
    moved = signed_in.get(f"{API}/sessions?start={day}&end={day}").json()
    assert [s["start"] for s in moved if s["id"] == session.json()["id"]] != ["09:00:00"]
