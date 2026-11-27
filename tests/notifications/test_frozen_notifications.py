# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""Deadline alerts and risk alerts (NTF-02, NTF-03, NTF-05, SET-04; BUG-06, BUG-13).

Lead's decisions (2026-11-27): alerts 3 days, 1 day and 2 hours before every deadline; when a
task is created after a threshold has passed, only the nearest threshold's alert is created (a
task created less than a day before its deadline gets the 1-day alert, not the 3-day one).
Alerts are still created lazily by GET /notifications (ADR 0005).
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

API = "/api/v1"


def _task(client: TestClient, hours: float, title: str = "Report", est_hours: float = 1) -> int:
    course = client.get(f"{API}/courses").json()
    if not course:
        course = [client.post(f"{API}/courses", json={"code": "CSC1", "name": "Algo"}).json()]
    deadline = (datetime.now(UTC) + timedelta(hours=hours)).isoformat()
    res = client.post(
        f"{API}/tasks",
        json={
            "course_id": course[0]["id"],
            "title": title,
            "type": "lab",
            "deadline": deadline,
            "est_hours": est_hours,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _alerts(client: TestClient, kind: str = "deadline_alert") -> list[dict]:
    return [n for n in client.get(f"{API}/notifications").json() if n["type"] == kind]


def _keys(client: TestClient) -> set[str]:
    return {n["dedupe_key"] for n in _alerts(client)}


def test_three_day_alert(signed_in: TestClient):
    """A deadline in 2.5 days gets the 3-day alert only, once (NTF-02)."""
    task_id = _task(signed_in, hours=60)
    assert _keys(signed_in) == {f"deadline:{task_id}:3d"}
    assert len(_alerts(signed_in)) == 1  # a second poll adds nothing


@pytest.mark.xfail(strict=True, reason="BUG-06")
def test_task_created_less_than_a_day_before_gets_only_the_one_day_alert(signed_in: TestClient):
    """Created 20 h before its deadline: the 1-day alert, not "due in 3 days" (NTF-02, BUG-06)."""
    task_id = _task(signed_in, hours=20)
    alerts = _alerts(signed_in)
    assert {n["dedupe_key"] for n in alerts} == {f"deadline:{task_id}:1d"}
    assert "3" not in alerts[0]["text"].split(":", 1)[1]


@pytest.mark.xfail(strict=True, reason="BUG-06")
def test_one_day_alert_follows_the_three_day_alert(signed_in: TestClient):
    """The 3-day alert was sent; when one day is left the 1-day alert comes too (NTF-02, BUG-06)."""
    task_id = _task(signed_in, hours=60)
    assert _keys(signed_in) == {f"deadline:{task_id}:3d"}
    soon = (datetime.now(UTC) + timedelta(hours=20)).isoformat()
    assert signed_in.patch(f"{API}/tasks/{task_id}", json={"deadline": soon}).status_code == 200
    assert _keys(signed_in) == {f"deadline:{task_id}:3d", f"deadline:{task_id}:1d"}


@pytest.mark.xfail(strict=True, reason="NTF-05: 2-hour alert added by the lead")
def test_two_hour_alert_before_every_deadline(signed_in: TestClient):
    """A deadline in 90 minutes gets the 2-hour alert, which names hours, not days (NTF-05)."""
    task_id = _task(signed_in, hours=1.5)
    alerts = _alerts(signed_in)
    assert {n["dedupe_key"] for n in alerts} == {f"deadline:{task_id}:2h"}
    assert "2" in alerts[0]["text"]


@pytest.mark.xfail(strict=True, reason="BUG-13")
def test_risk_alert_uses_the_study_preferences_like_the_dashboard(signed_in: TestClient):
    """A study window of one hour a day makes a 10-hour task due in 2 days red on the dashboard,
    and the notification agrees (DSH-02, NTF-02, BUG-13)."""
    window = {"preferred_start": "20:00:00", "preferred_end": "21:00:00"}
    assert signed_in.patch(f"{API}/settings/study-preferences", json=window).status_code == 200
    task_id = _task(signed_in, hours=48, est_hours=10)
    today = signed_in.get(f"{API}/dashboard/today").json()
    assert [d["risk"] for d in today["deadlines"] if d["task_id"] == task_id] == ["red"]
    risks = _alerts(signed_in, "deadline_risk")
    assert [n["dedupe_key"].split(":")[1] for n in risks] == [str(task_id)]


def test_no_risk_alert_when_the_task_fits(signed_in: TestClient):
    """A 1-hour task due in 2 days with the default free week is not at risk (NTF-02)."""
    _task(signed_in, hours=48, est_hours=1)
    assert _alerts(signed_in, "deadline_risk") == []


def test_deadline_alerts_can_be_turned_off(signed_in: TestClient):
    """SET-04: no deadline alerts when the type is off."""
    off = {"deadline_alert": False}
    assert signed_in.patch(f"{API}/settings/notification-preferences", json=off).status_code == 200
    _task(signed_in, hours=20)
    assert _alerts(signed_in) == []


def test_done_tasks_get_no_alert(signed_in: TestClient):
    """A finished task is never announced (NTF-02)."""
    task_id = _task(signed_in, hours=20)
    signed_in.patch(f"{API}/tasks/{task_id}", json={"status": "done"})
    assert _alerts(signed_in) == []


def test_mark_read_and_read_all(signed_in: TestClient):
    """NTF-03: one read, then all read."""
    _task(signed_in, hours=60, title="A")
    _task(signed_in, hours=60, title="B")
    first, second = _alerts(signed_in)
    assert signed_in.post(f"{API}/notifications/{first['id']}/read").status_code == 204
    read = {n["id"]: n["read"] for n in signed_in.get(f"{API}/notifications").json()}
    assert read[first["id"]] is True and read[second["id"]] is False
    assert signed_in.post(f"{API}/notifications/read-all").status_code == 204
    assert all(n["read"] for n in signed_in.get(f"{API}/notifications").json())
