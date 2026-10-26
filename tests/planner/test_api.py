from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from src.main import app

API = "/api/v1"


def _soon(days: int) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def _setup(client: TestClient) -> int:
    course = client.post(f"{API}/courses", json={"code": "CSC1", "name": "Algo"}).json()
    week = [
        {"kind": "free", "weekday": d, "start": "06:00:00", "end": "23:00:00"} for d in range(7)
    ]
    assert client.put(f"{API}/free-slots/weekly", json=week).status_code == 200
    return course["id"]


def test_post_task_with_course_id(signed_in: TestClient):
    course_id = _setup(signed_in)
    res = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Task 1",
            "type": "assignment",
            "deadline": _soon(1),
        },
    )
    assert res.status_code == 201
    assert "id" in res.json()


def test_post_task_exam_default_hours(signed_in: TestClient):
    course_id = _setup(signed_in)
    res = signed_in.post(
        f"{API}/tasks",
        json={"course_id": course_id, "title": "Exam", "type": "exam", "deadline": _soon(1)},
    )
    assert res.status_code == 201
    assert res.json()["est_hours"] == 10


def test_post_task_invalid_course_id(signed_in: TestClient):
    res = signed_in.post(
        f"{API}/tasks",
        json={"course_id": 9999, "title": "Task 1", "type": "assignment", "deadline": _soon(1)},
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "NOT_FOUND"


def test_post_plan_generate_no_course(signed_in: TestClient):
    res = signed_in.post(f"{API}/plans/generate", json={})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "NO_COURSE"


def test_post_plan_accept(signed_in: TestClient):
    course_id = _setup(signed_in)
    signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Task 1",
            "type": "assignment",
            "deadline": _soon(1),
        },
    )
    res = signed_in.post(f"{API}/plans/generate", json={})
    plan_id = res.json()["id"]
    res = signed_in.post(f"{API}/plans/{plan_id}/accept")
    assert res.status_code == 200
    assert res.json()["accepted"] is True
    res = signed_in.get(f"{API}/plans/current")
    assert res.json()["id"] == plan_id


def test_get_current_plan_before_accept(signed_in: TestClient):
    res = signed_in.get(f"{API}/plans/current")
    assert res.status_code == 404


def test_patch_session_done(signed_in: TestClient):
    course_id = _setup(signed_in)
    task_res = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Task 1",
            "type": "assignment",
            "deadline": _soon(1),
        },
    )
    task_res.json()["id"]
    plan_res = signed_in.post(f"{API}/plans/generate", json={})
    plan_id = plan_res.json()["id"]
    signed_in.post(f"{API}/plans/{plan_id}/accept")
    session_id = signed_in.get(f"{API}/plans/current").json()["sessions"][0]["id"]
    res = signed_in.patch(f"{API}/sessions/{session_id}", json={"status": "done"})
    assert res.status_code == 200
    task = signed_in.get(f"{API}/tasks").json()[0]
    assert task["hours_done"] > 0


def test_patch_session_partial_no_minutes(signed_in: TestClient):
    course_id = _setup(signed_in)
    task_res = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Task 1",
            "type": "assignment",
            "deadline": _soon(1),
        },
    )
    task_res.json()["id"]
    plan_res = signed_in.post(f"{API}/plans/generate", json={})
    plan_id = plan_res.json()["id"]
    signed_in.post(f"{API}/plans/{plan_id}/accept")
    session_id = signed_in.get(f"{API}/plans/current").json()["sessions"][0]["id"]
    res = signed_in.patch(f"{API}/sessions/{session_id}", json={"status": "partial"})
    assert res.status_code == 422


def test_patch_session_outside_free_time(signed_in: TestClient):
    course_id = _setup(signed_in)
    task_res = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Task 1",
            "type": "assignment",
            "deadline": _soon(1),
        },
    )
    task_res.json()["id"]
    plan_res = signed_in.post(f"{API}/plans/generate", json={})
    plan_id = plan_res.json()["id"]
    signed_in.post(f"{API}/plans/{plan_id}/accept")
    session_id = signed_in.get(f"{API}/plans/current").json()["sessions"][0]["id"]
    res = signed_in.patch(
        f"{API}/sessions/{session_id}", json={"start": "02:00:00", "end": "03:00:00"}
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "MOVE_REJECTED"


def test_delete_task(signed_in: TestClient):
    course_id = _setup(signed_in)
    task_res = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Task 1",
            "type": "assignment",
            "deadline": _soon(1),
        },
    )
    task_id = task_res.json()["id"]
    res = signed_in.delete(f"{API}/tasks/{task_id}")
    assert res.status_code == 204
    res = signed_in.get(f"{API}/tasks")
    assert res.json() == []


def test_dashboard_shows_deadline_with_risk(signed_in: TestClient) -> None:
    course_id = _setup(signed_in)
    body = {"course_id": course_id, "title": "Lab", "type": "lab", "deadline": _soon(2)}
    signed_in.post(f"{API}/tasks", json=body)
    res = signed_in.get(f"{API}/dashboard/today")
    assert res.status_code == 200
    view = res.json()
    assert view["has_plan"] is False
    assert [d["title"] for d in view["deadlines"]] == ["Lab"]
    assert view["deadlines"][0]["risk"] in {"green", "amber", "red"}


def test_other_user_cannot_touch_task(signed_in: TestClient) -> None:
    course_id = _setup(signed_in)
    body = {"course_id": course_id, "title": "Mine", "type": "quiz", "deadline": _soon(3)}
    task_id = signed_in.post(f"{API}/tasks", json=body).json()["id"]
    other = TestClient(app)
    other.post(
        f"{API}/auth/signup",
        json={
            "name": "B",
            "email": "b@example.com",
            "password": "secret123",
            "confirm_password": "secret123",
        },
    )
    assert other.patch(f"{API}/tasks/{task_id}", json={"title": "x"}).status_code == 404
    assert other.get(f"{API}/tasks").json() == []
