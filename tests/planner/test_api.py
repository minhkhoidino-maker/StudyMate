from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from src.main import app


def _local_tomorrow() -> str:
    """Tomorrow in APP_TIMEZONE: in UTC it was today between 00:00 and 07:00 in Vietnam, so the
    test failed at night (fixed in v2 WP20, lead's OK D24)."""
    from zoneinfo import ZoneInfo

    from src.core.config import get_settings

    zone = ZoneInfo(get_settings().APP_TIMEZONE)
    return (datetime.now(zone) + timedelta(days=1)).strftime("%Y-%m-%d")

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


def test_create_and_delete_session(signed_in: TestClient) -> None:
    course_id = _setup(signed_in)
    task_res = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Manual Study Task",
            "type": "assignment",
            "deadline": _soon(3),
        },
    )
    task_id = task_res.json()["id"]
    tomorrow = _local_tomorrow()

    # Create session manually
    create_res = signed_in.post(
        f"{API}/sessions",
        json={
            "task_id": task_id,
            "on_date": tomorrow,
            "start": "14:00:00",
            "end": "15:00:00",
            "locked": True,
        },
    )
    assert create_res.status_code == 201
    session_data = create_res.json()
    assert session_data["task_id"] == task_id
    assert session_data["on_date"] == tomorrow
    assert session_data["start"].startswith("14:00")
    assert session_data["end"].startswith("15:00")
    assert session_data["locked"] is True
    session_id = session_data["id"]

    # Overlapping create session is rejected
    overlap_res = signed_in.post(
        f"{API}/sessions",
        json={
            "task_id": task_id,
            "on_date": tomorrow,
            "start": "14:30:00",
            "end": "15:30:00",
        },
    )
    assert overlap_res.status_code == 409
    assert overlap_res.json()["error"]["code"] == "SESSION_CONFLICT"

    # Mark done and verify task hours_done
    patch_res = signed_in.patch(
        f"{API}/sessions/{session_id}",
        json={"status": "done"},
    )
    assert patch_res.status_code == 200
    task_res = signed_in.get(f"{API}/tasks")
    assert task_res.json()[0]["hours_done"] == 1.0

    # Delete session reverts hours_done
    del_res = signed_in.delete(f"{API}/sessions/{session_id}")
    assert del_res.status_code == 204

    # Verify session is deleted
    sessions_res = signed_in.get(f"{API}/sessions?start={tomorrow}&end={tomorrow}")
    assert sessions_res.json() == []

    # Verify task hours_done reverted
    task_res = signed_in.get(f"{API}/tasks")
    assert task_res.json()[0]["hours_done"] == 0.0


def test_swap_sessions_on_drag(signed_in: TestClient) -> None:
    course_id = _setup(signed_in)
    task1 = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Task A",
            "type": "assignment",
            "deadline": _soon(3),
        },
    ).json()
    task2 = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Task B",
            "type": "assignment",
            "deadline": _soon(3),
        },
    ).json()
    tomorrow = _local_tomorrow()

    # Session A: 14:00 - 15:00
    res_a = signed_in.post(
        f"{API}/sessions",
        json={
            "task_id": task1["id"],
            "on_date": tomorrow,
            "start": "14:00:00",
            "end": "15:00:00",
        },
    )
    assert res_a.status_code == 201
    s_a = res_a.json()

    # Session B: 16:00 - 17:00
    res_b = signed_in.post(
        f"{API}/sessions",
        json={
            "task_id": task2["id"],
            "on_date": tomorrow,
            "start": "16:00:00",
            "end": "17:00:00",
        },
    )
    assert res_b.status_code == 201
    s_b = res_b.json()

    # Drag session A onto session B (16:00 - 17:00)
    move_res = signed_in.patch(
        f"{API}/sessions/{s_a['id']}",
        json={"on_date": tomorrow, "start": "16:00:00", "end": "17:00:00"},
    )
    assert move_res.status_code == 200

    # Verify both sessions swapped
    all_sessions = signed_in.get(f"{API}/sessions?start={tomorrow}&end={tomorrow}").json()
    by_id = {s["id"]: s for s in all_sessions}
    # Session A should now be at 16:00 - 17:00
    assert by_id[s_a["id"]]["start"].startswith("16:00")
    assert by_id[s_a["id"]]["end"].startswith("17:00")
    # Session B should now be swapped into A's old slot at 14:00 - 15:00
    assert by_id[s_b["id"]]["start"].startswith("14:00")
    assert by_id[s_b["id"]]["end"].startswith("15:00")

    # Now mark Session B as done
    signed_in.patch(f"{API}/sessions/{s_b['id']}", json={"status": "done"})

    # Try to drag Session A back to 14:00 - 15:00 (which is now Session B, marked done)
    fail_res = signed_in.patch(
        f"{API}/sessions/{s_a['id']}",
        json={"on_date": tomorrow, "start": "14:00:00", "end": "15:00:00"},
    )
    assert fail_res.status_code == 409
    assert fail_res.json()["error"]["message"] == "Cannot swap with a past or completed session"


def test_blocking_slots_push_sessions_down(signed_in: TestClient) -> None:
    course_id = _setup(signed_in)
    task = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course_id,
            "title": "Pushable Task",
            "type": "assignment",
            "deadline": _soon(3),
        },
    ).json()
    tomorrow_dt = datetime.now(UTC) + timedelta(days=1)
    tomorrow = tomorrow_dt.strftime("%Y-%m-%d")
    wd = tomorrow_dt.weekday()

    # Create two unlocked sessions on tomorrow: 08:00-09:00 and 09:15-10:00
    s1 = signed_in.post(
        f"{API}/sessions",
        json={
            "task_id": task["id"],
            "on_date": tomorrow,
            "start": "08:00:00",
            "end": "09:00:00",
            "locked": False,
        },
    ).json()
    s2 = signed_in.post(
        f"{API}/sessions",
        json={
            "task_id": task["id"],
            "on_date": tomorrow,
            "start": "09:15:00",
            "end": "10:00:00",
            "locked": False,
        },
    ).json()

    # 1) Add a one-off busy slot 08:00 - 09:30 -> pushes s1 to 09:30-10:30,
    # and domino-pushes s2 past 11:00-13:00 rest to 13:00-13:45.
    slot_res = signed_in.post(
        f"{API}/free-slots",
        json={
            "kind": "busy",
            "on_date": tomorrow,
            "start": "08:00:00",
            "end": "09:30:00",
        },
    )
    assert slot_res.status_code == 201
    sessions = {
        s["id"]: s
        for s in signed_in.get(f"{API}/sessions?start={tomorrow}&end={tomorrow}").json()
    }
    assert sessions[s1["id"]]["start"].startswith("09:30")
    assert sessions[s1["id"]]["end"].startswith("10:30")
    assert sessions[s2["id"]]["start"].startswith("13:00")
    assert sessions[s2["id"]]["end"].startswith("13:45")

    # 2) Replace weekly slots with a busy block on `wd` 13:00-14:00 -> pushes s2 to 14:00-14:45
    weekly_payload = [
        {"kind": "free", "weekday": d, "start": "07:00:00", "end": "22:00:00"}
        for d in range(7)
        if d != wd
    ] + [
        {"kind": "free", "weekday": wd, "start": "07:00:00", "end": "13:00:00"},
        {"kind": "busy", "weekday": wd, "start": "13:00:00", "end": "14:00:00"},
        {"kind": "free", "weekday": wd, "start": "14:00:00", "end": "22:00:00"},
    ]
    put_res = signed_in.put(f"{API}/free-slots/weekly", json=weekly_payload)
    assert put_res.status_code == 200
    sessions2 = {
        s["id"]: s
        for s in signed_in.get(f"{API}/sessions?start={tomorrow}&end={tomorrow}").json()
    }
    assert sessions2[s2["id"]]["start"].startswith("14:00")
    assert sessions2[s2["id"]]["end"].startswith("14:45")

    # 3) Moving a session into the past (yesterday) is rejected
    yesterday = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d")
    past_res = signed_in.patch(
        f"{API}/sessions/{s2['id']}",
        json={"on_date": yesterday, "start": "14:00:00", "end": "14:45:00"},
    )
    assert past_res.status_code == 409
    assert past_res.json()["error"]["code"] == "MOVE_REJECTED"


# --- First plan without a saved free-time grid (ACC-06) and the default study window (SET-02) ---


def _course_and_task(client: TestClient, days: int = 3, hours: float = 4) -> int:
    course = client.post(f"{API}/courses", json={"code": "CSC2", "name": "Data"}).json()
    task = client.post(
        f"{API}/tasks",
        json={
            "course_id": course["id"],
            "title": "Lab",
            "type": "lab",
            "deadline": _soon(days),
            "est_hours": hours,
        },
    )
    assert task.status_code == 201
    return task.json()["id"]


def test_new_account_gets_a_study_window(signed_in: TestClient) -> None:
    prefs = signed_in.get(f"{API}/settings/study-preferences").json()
    assert prefs["preferred_start"].startswith("08:00")
    assert prefs["preferred_end"].startswith("22:00")


def test_first_plan_without_saved_free_time_is_not_empty(signed_in: TestClient) -> None:
    _course_and_task(signed_in)
    assert signed_in.get(f"{API}/free-slots").json() == []  # nothing saved, the grid shows free
    plan = signed_in.post(f"{API}/plans/generate", json={}).json()
    assert plan["sessions"], plan.get("shortfalls")
    assert all("08:00:00" <= s["start"] and s["end"] <= "22:00:00" for s in plan["sessions"])
    deadline = signed_in.get(f"{API}/dashboard/today").json()["deadlines"][0]
    assert deadline["risk"] != "red"


def test_saved_grid_replaces_the_default_free_time(signed_in: TestClient) -> None:
    _course_and_task(signed_in)
    all_busy = [
        {"kind": "busy", "weekday": d, "start": "06:00:00", "end": "23:59:00"} for d in range(7)
    ]
    assert signed_in.put(f"{API}/free-slots/weekly", json=all_busy).status_code == 200
    plan = signed_in.post(f"{API}/plans/generate", json={}).json()
    assert plan["sessions"] == [] and plan["shortfalls"]


def test_free_slot_course_and_label_crud(signed_in: TestClient) -> None:
    c1 = signed_in.post(f"{API}/courses", json={"code": "CSC10014", "name": "CompThink"}).json()
    c2 = signed_in.post(f"{API}/courses", json={"code": "MTH00001", "name": "Calculus"}).json()

    # Weekly slots: course_id & label on class, label on busy (course_id ignored on busy)
    weekly = [
        {
            "kind": "class",
            "weekday": 0,
            "start": "07:30:00",
            "end": "09:30:00",
            "course_id": c1["id"],
            "label": "  Room E203  ",
        },
        {
            "kind": "busy",
            "weekday": 0,
            "start": "13:00:00",
            "end": "15:00:00",
            "course_id": c1["id"],
            "label": "Part-time job",
        },
        {
            "kind": "free",
            "weekday": 0,
            "start": "15:00:00",
            "end": "22:00:00",
            "label": "should be cleared",
        },
    ]
    res = signed_in.put(f"{API}/free-slots/weekly", json=weekly)
    assert res.status_code == 200
    by_kind = {s["kind"]: s for s in res.json()}
    assert by_kind["class"]["course_id"] == c1["id"]
    assert by_kind["class"]["label"] == "Room E203"
    assert by_kind["busy"]["course_id"] is None
    assert by_kind["busy"]["label"] == "Part-time job"
    assert by_kind["free"]["label"] is None

    # PATCH class slot to switch course and clear label
    class_id = by_kind["class"]["id"]
    patch_class = signed_in.patch(
        f"{API}/free-slots/{class_id}",
        json={"course_id": c2["id"], "label": "   "},
    )
    assert patch_class.status_code == 200
    assert patch_class.json()["course_id"] == c2["id"]
    assert patch_class.json()["label"] is None

    # PATCH busy slot to update label (course_id stays None)
    busy_id = by_kind["busy"]["id"]
    patch_busy = signed_in.patch(
        f"{API}/free-slots/{busy_id}",
        json={"course_id": c1["id"], "label": "Club meeting"},
    )
    assert patch_busy.status_code == 200
    assert patch_busy.json()["course_id"] is None
    assert patch_busy.json()["label"] == "Club meeting"

    # Reject unknown course_id with 404
    bad_course = signed_in.patch(f"{API}/free-slots/{class_id}", json={"course_id": 999999})
    assert bad_course.status_code == 404
    assert bad_course.json()["error"]["code"] == "NOT_FOUND"

    # One-off exception with course_id & label
    tomorrow = _local_tomorrow()
    exc = signed_in.post(
        f"{API}/free-slots",
        json={
            "kind": "class",
            "on_date": tomorrow,
            "start": "10:00:00",
            "end": "11:30:00",
            "course_id": c1["id"],
            "label": "Makeup class",
        },
    )
    assert exc.status_code == 201
    assert exc.json()["course_id"] == c1["id"]
    assert exc.json()["label"] == "Makeup class"

    # Another user cannot patch this slot
    other = TestClient(app)
    other.post(
        f"{API}/auth/signup",
        json={
            "name": "Other",
            "email": "other-slot@example.com",
            "password": "secret123",
            "confirm_password": "secret123",
        },
    )
    assert other.patch(f"{API}/free-slots/{class_id}", json={"label": "Hacked"}).status_code == 404
