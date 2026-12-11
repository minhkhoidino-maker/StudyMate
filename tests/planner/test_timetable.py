"""Timetable import → class slots + Courses (D18, v2 WP12), and the first plan on its own
(D21)."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.db import engine
from src.models.tables import UserRow
from src.planner import service, timetable

API = "/api/v1"
CSV = """weekday,start,end,course,room
Mon,07:30,09:30,CSC10014 - Computational Thinking,E201
2,13:00,15:00,MTH00003 Calculus,
Thứ 6,07:30,09:30,csc 10014,E202
"""


def _import(client: TestClient, **body):
    return client.post(f"{API}/timetable", json=body)


def test_split_course_finds_the_code() -> None:
    assert timetable.split_course("CSC10014 - Computational Thinking") == (
        "CSC10014",
        "Computational Thinking",
    )
    assert timetable.split_course("Triết học Mác") == ("THM", "Triết học Mác")


def test_csv_creates_slots_and_the_courses_it_names(signed_in: TestClient) -> None:
    res = _import(signed_in, csv=CSV)
    assert res.status_code == 201, res.text
    found = res.json()
    assert sorted(c["code"] for c in found["created_courses"]) == ["CSC10014", "MTH00003"]
    assert found["reused_courses"] == [] or found["reused_courses"][0]["code"] == "CSC10014"
    slots = found["slots"]
    assert [(s["weekday"], s["start"][:5], s["label"]) for s in slots] == [
        (0, "07:30", "E201"),
        (2, "13:00", None),
        (4, "07:30", "E202"),
    ]
    assert slots[0]["course_id"] == slots[2]["course_id"]  # "csc 10014" is the same Course
    assert all(s["kind"] == "class" for s in slots)


def test_an_active_course_is_reused_an_archived_one_is_not(signed_in: TestClient) -> None:
    mine = signed_in.post(f"{API}/courses", json={"code": "CSC10014", "name": "CT"}).json()
    old = signed_in.post(f"{API}/courses", json={"code": "MTH00003", "name": "Calc"}).json()
    signed_in.patch(f"{API}/courses/{old['id']}", json={"archived": True})
    found = _import(signed_in, csv=CSV).json()
    assert [c["id"] for c in found["reused_courses"]] == [mine["id"]]
    assert [c["code"] for c in found["created_courses"]] == ["MTH00003"]
    assert found["created_courses"][0]["id"] != old["id"]


def test_importing_twice_skips_what_is_there(signed_in: TestClient) -> None:
    assert _import(signed_in, csv=CSV).status_code == 201
    again = _import(signed_in, csv=CSV).json()
    assert again["slots"] == [] and again["created_courses"] == [] and again["skipped"] == 3
    assert len(signed_in.get(f"{API}/courses").json()) == 2


def test_a_bad_row_names_its_number_and_saves_nothing(signed_in: TestClient) -> None:
    bad = CSV + "Funday,07:00,08:00,X1 Test,\n"
    res = _import(signed_in, csv=bad)
    assert res.status_code == 422
    assert res.json()["error"]["details"] == {"row": 5}
    assert "Row 5" in res.json()["error"]["message"]
    assert signed_in.get(f"{API}/free-slots").json() == []
    late = _import(signed_in, csv="Mon,10:00,09:00,CSC1 A")
    assert late.status_code == 422 and late.json()["error"]["details"] == {"row": 1}


def test_overlapping_rows_are_refused(signed_in: TestClient) -> None:
    rows = [
        {"weekday": 0, "start": "07:30", "end": "09:30", "course": "CSC1 A"},
        {"weekday": 0, "start": "09:00", "end": "10:00", "course": "CSC2 B"},
    ]
    res = _import(signed_in, rows=rows)
    assert res.status_code == 422 and res.json()["error"]["details"] == {"row": 2}
    assert _import(signed_in).status_code == 422  # neither rows nor csv


def test_free_time_under_a_class_is_cut_out(signed_in: TestClient) -> None:
    grid = [{"kind": "free", "weekday": 0, "start": "07:00", "end": "12:00"}]
    assert signed_in.put(f"{API}/free-slots/weekly", json=grid).status_code == 200
    rows = [{"weekday": 0, "start": "08:00", "end": "10:00", "course": "CSC1 A"}]
    assert _import(signed_in, rows=rows).status_code == 201
    free = [
        (s["start"][:5], s["end"][:5])
        for s in signed_in.get(f"{API}/free-slots").json()
        if s["kind"] == "free"
    ]
    assert sorted(free) == [("07:00", "08:00"), ("10:00", "12:00")]


def test_a_locked_mission_under_a_class_is_a_conflict(signed_in: TestClient) -> None:
    course = signed_in.post(f"{API}/courses", json={"code": "OOP", "name": "OOP"}).json()["id"]
    deadline = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    body = {"course_id": course, "title": "Lab", "type": "lab", "deadline": deadline}
    task = signed_in.post(f"{API}/tasks", json=body).json()["id"]
    tomorrow = datetime.now(ZoneInfo(get_settings().APP_TIMEZONE)).date() + timedelta(days=1)
    session = {"task_id": task, "on_date": tomorrow.isoformat(), "start": "09:00", "end": "10:00"}
    assert signed_in.post(f"{API}/sessions", json=session).status_code == 201
    rows = [{"weekday": tomorrow.weekday(), "start": "00:00", "end": "23:59", "course": "CSC1 A"}]
    res = _import(signed_in, rows=rows)
    assert res.status_code == 409 and res.json()["error"]["code"] == "MOVE_REJECTED"
    assert [s for s in signed_in.get(f"{API}/free-slots").json() if s["kind"] == "class"] == []


def test_the_first_task_makes_the_first_plan_at_the_next_request(signed_in: TestClient) -> None:
    course = signed_in.post(f"{API}/courses", json={"code": "OOP", "name": "OOP"}).json()["id"]
    with Session(engine) as db:
        user = db.query(UserRow).one()
        assert service.first_plan(db, user) is None  # nothing to plan yet
    deadline = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    body = {"course_id": course, "title": "Lab", "type": "lab", "deadline": deadline}
    signed_in.post(f"{API}/tasks", json=body)
    assert signed_in.get(f"{API}/plans/current").status_code == 404
    assert signed_in.get(f"{API}/notifications").status_code == 200  # the poll runs lazy jobs
    plan = signed_in.get(f"{API}/plans/current")
    assert plan.status_code == 200 and plan.json()["sessions"]
