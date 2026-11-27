# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""PATCH bodies are validated before they reach the database (ACC-07, SET-01, SET-02, SCH-08,
CHT-02, CHT-08; BUG-03, BUG-04, BUG-16). The schema part is schema v1.17
(`lead/schema-teaching-protocols`); these tests check the endpoints end to end."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from src.ai.llm import LLMClient

API = "/api/v1"


def _course(client: TestClient) -> int:
    return client.post(f"{API}/courses", json={"code": "CSC1", "name": "Algo"}).json()["id"]


def _task(client: TestClient) -> int:
    deadline = (datetime.now(UTC) + timedelta(days=6)).isoformat()
    body = {"course_id": _course(client), "title": "Lab 3", "type": "lab", "deadline": deadline}
    return client.post(f"{API}/tasks", json=body).json()["id"]


def _invalid(res) -> None:
    assert res.status_code == 422, res.text
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    "field", ["name", "language", "theme", "onboarding_done", "save_chat_history"]
)
def test_profile_null_is_422(signed_in: TestClient, field: str):
    """BUG-03: `null` for a NOT NULL profile field is a validation error, not a 500."""
    _invalid(signed_in.patch(f"{API}/auth/me", json={field: None}))
    assert signed_in.get(f"{API}/auth/me").json()["name"] == "An"


@pytest.mark.parametrize("field", ["session_minutes", "max_hours_per_day", "break_minutes"])
def test_study_preference_null_is_422(signed_in: TestClient, field: str):
    """BUG-03 for study preferences (SET-02)."""
    _invalid(signed_in.patch(f"{API}/settings/study-preferences", json={field: None}))


def test_study_window_can_still_be_cleared(signed_in: TestClient):
    """A nullable field keeps accepting null: the study window is removed (SET-02)."""
    res = signed_in.patch(
        f"{API}/settings/study-preferences", json={"preferred_start": None, "preferred_end": None}
    )
    assert res.status_code == 200
    assert res.json()["preferred_start"] is None


@pytest.mark.parametrize("field", ["code", "name", "credits", "archived"])
def test_course_null_is_422(signed_in: TestClient, field: str):
    """BUG-03 for courses (SET-01)."""
    _invalid(signed_in.patch(f"{API}/courses/{_course(signed_in)}", json={field: None}))


@pytest.mark.parametrize("field", ["title", "pinned"])
def test_conversation_null_is_422(signed_in: TestClient, field: str):
    """BUG-03 for conversations (CHT-08)."""
    conv = signed_in.post(f"{API}/chat", json={"text": "hôm nay thứ mấy"}).json()
    _invalid(signed_in.patch(f"{API}/conversations/{conv['conversation_id']}", json={field: None}))


def test_task_deadline_without_time_zone_is_422(signed_in: TestClient):
    """BUG-04: a naive deadline is refused (SCH-08)."""
    task = _task(signed_in)
    _invalid(signed_in.patch(f"{API}/tasks/{task}", json={"deadline": "2030-01-01T10:00:00"}))


class NaiveDateLLM(LLMClient):
    """A provider whose JSON answers carry a deadline without a time zone."""

    name = "naive"

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        if json_mode:
            return json.dumps(
                {"op": "task_deadline", "target": "lab 3", "deadline": "2030-01-05T23:59:00"}
            )
        return "ok"


def test_chat_survives_a_naive_ai_deadline(signed_in: TestClient, monkeypatch):
    """BUG-04: the AI's naive date fails validation, the rules answer, no 500 (CHT-02)."""
    _task(signed_in)
    monkeypatch.setattr("src.chat.service.get_llm", lambda user_key=None: NaiveDateLLM())
    res = signed_in.post(f"{API}/chat", json={"text": "lab 3 deadline extend please"})
    assert res.status_code == 200
    action = res.json()["action"]
    if action is not None and action["type"] == "task_update":
        assert action["payload"]["changes"]["deadline"].endswith(("+07:00", "Z", "+00:00"))


def test_study_window_both_ends_in_order(signed_in: TestClient):
    """BUG-16: an inverted window in one body is refused (SET-02)."""
    body = {"preferred_start": "22:00:00", "preferred_end": "08:00:00"}
    _invalid(signed_in.patch(f"{API}/settings/study-preferences", json=body))


@pytest.mark.xfail(strict=True, reason="BUG-16: one end checked against the stored one")
@pytest.mark.parametrize("body", [{"preferred_start": "23:00:00"}, {"preferred_end": "07:00:00"}])
def test_study_window_one_end_checked_against_the_stored_end(signed_in: TestClient, body: dict):
    """New accounts store 08:00-22:00; moving one end past the other is refused (SET-02)."""
    _invalid(signed_in.patch(f"{API}/settings/study-preferences", json=body))
    prefs = signed_in.get(f"{API}/settings/study-preferences").json()
    assert (prefs["preferred_start"], prefs["preferred_end"]) == ("08:00:00", "22:00:00")
