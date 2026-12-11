"""Study time (A22) and the Daily / Weekly panels, habits, asset status and the low-day reminder
(A18), v2 WP12."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.db import engine
from src.models.tables import (
    AssetRow,
    NotificationRow,
    StarEventRow,
    StudySessionRow,
    StudyTimeEventRow,
    UserRow,
)
from src.progress import daily, study_time

API = "/api/v1"
T0 = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)


def _zone() -> ZoneInfo:
    return ZoneInfo(get_settings().APP_TIMEZONE)


def _m(minutes: float) -> timedelta:
    return timedelta(minutes=minutes)


# --- Pure parts --------------------------------------------------------------------------------


def test_a_four_hour_exam_is_capped_at_three() -> None:
    parts = study_time.session_intervals(T0, T0 + _m(240))
    assert sum((b - a for a, b in parts), timedelta()) == _m(180)


def test_an_idle_gap_over_ten_minutes_is_cut_out() -> None:
    answers = [T0 + _m(5), T0 + _m(10), T0 + _m(25), T0 + _m(30)]
    parts = study_time.session_intervals(T0, T0 + _m(30), answers)
    assert sum((b - a for a, b in parts), timedelta()) == _m(15)


def test_a_timer_inside_an_exam_counts_once_and_as_measured() -> None:
    exam = (T0, T0 + _m(60), True, 1)
    timer = (T0 + _m(10), T0 + _m(40), True, 1)
    mission = (T0 + _m(50), T0 + _m(90), False, 2)
    total, measured, by_course = study_time.count([exam, timer, mission])
    assert total == 90 and measured == 60
    assert by_course == {1: 60, 2: 30}


# --- Through the API ---------------------------------------------------------------------------


def _course_and_task(client: TestClient) -> tuple[int, int]:
    course = client.post(f"{API}/courses", json={"code": "OOP", "name": "OOP"}).json()["id"]
    deadline = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    body = {"course_id": course, "title": "Lab", "type": "lab", "deadline": deadline}
    return course, client.post(f"{API}/tasks", json=body).json()["id"]


def _mission(client: TestClient, task_id: int, day: date) -> int:
    body = {"task_id": task_id, "on_date": day.isoformat(), "start": "09:00", "end": "10:00"}
    res = client.post(f"{API}/sessions", json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _tomorrow() -> date:
    return datetime.now(_zone()).date() + timedelta(days=1)


def test_the_focus_timer_is_saved_on_its_local_day(signed_in: TestClient) -> None:
    start = datetime.combine(_tomorrow(), time(23, 30), _zone())
    body = {"started_at": start.isoformat(), "ended_at": (start + _m(45)).isoformat()}
    res = signed_in.post(f"{API}/study-time", json=body)
    assert res.status_code == 201, res.text
    assert res.json()["on_date"] == _tomorrow().isoformat()
    assert res.json()["minutes"] == 45
    day = _tomorrow().isoformat()
    days = signed_in.get(f"{API}/study-time?start={day}&end={day}").json()
    assert days[0]["minutes"] == 45 and days[0]["confidence"] == 1


def test_a_done_mission_counts_its_minutes_and_a_timer_replaces_them(
    signed_in: TestClient,
) -> None:
    _, task = _course_and_task(signed_in)
    day = _tomorrow()
    session = _mission(signed_in, task, day)
    assert signed_in.patch(f"{API}/sessions/{session}", json={"status": "done"}).status_code == 200
    q = f"{API}/study-time?start={day}&end={day}"
    assert signed_in.get(q).json()[0] == {
        "on_date": day.isoformat(), "minutes": 60, "measured_minutes": 0, "confidence": 0,
        "by_course": {"1": 60},
    }  # fmt: skip
    start = datetime.combine(day, time(9, 0), _zone())
    body = {"started_at": start.isoformat(), "ended_at": (start + _m(50)).isoformat(),
            "session_id": session}  # fmt: skip
    assert signed_in.post(f"{API}/study-time", json=body).status_code == 201
    found = signed_in.get(q).json()[0]
    assert found["minutes"] == 50 and found["confidence"] == 1
    patch = {"status": "missed"}
    assert signed_in.patch(f"{API}/sessions/{session}", json=patch).status_code == 200
    assert signed_in.get(q).json()[0]["minutes"] == 50  # the timer's minutes stay


def test_a_partial_mission_without_minutes_counts_half(signed_in: TestClient) -> None:
    _, task = _course_and_task(signed_in)
    session = _mission(signed_in, task, _tomorrow())
    with Session(engine) as db:
        user = db.query(UserRow).one()
        row = db.get(StudySessionRow, session)
        row.status = "partial"
        study_time.on_mission(db, user, row)
        db.commit()
        assert db.query(StudyTimeEventRow).one().minutes == 30


def test_a_missed_mission_counts_nothing(signed_in: TestClient) -> None:
    _, task = _course_and_task(signed_in)
    session = _mission(signed_in, task, _tomorrow())
    signed_in.patch(f"{API}/sessions/{session}", json={"status": "missed"})
    with Session(engine) as db:
        assert db.query(StudyTimeEventRow).count() == 0


def test_too_many_days_are_refused(signed_in: TestClient) -> None:
    res = signed_in.get(f"{API}/study-time?start=2026-01-01&end=2026-06-01")
    assert res.status_code == 422


def test_the_timer_start_notes_the_order(signed_in: TestClient) -> None:
    _, task = _course_and_task(signed_in)
    session = _mission(signed_in, task, _tomorrow())
    res = signed_in.post(f"{API}/study-time/timer-start", json={"session_id": session})
    assert res.status_code == 204
    assert (
        signed_in.post(f"{API}/study-time/timer-start", json={"session_id": 999}).status_code == 404
    )


def test_real_minutes_calibrate_the_asset_measure(signed_in: TestClient) -> None:
    book = signed_in.post(f"{API}/books", json={"name": "Notes"}).json()["id"]
    text = "word " * 400
    ids = [
        signed_in.post(
            f"{API}/books/{book}/assets",
            json={"title": f"A{n}", "content": {"format": "text", "markdown": text}},
        ).json()["id"]
        for n in range(3)
    ]
    first = signed_in.get(f"{API}/assets/{ids[2]}").json()["measure"]
    for asset_id in ids[:2]:  # this student needs far longer than estimated
        start = T0
        body = {"started_at": start.isoformat(), "ended_at": (start + _m(120)).isoformat(),
                "asset_id": asset_id}  # fmt: skip
        assert signed_in.post(f"{API}/study-time", json=body).status_code == 201
    signed_in.patch(
        f"{API}/assets/{ids[2]}", json={"content": {"format": "text", "markdown": text + "x"}}
    )
    again = signed_in.get(f"{API}/assets/{ids[2]}").json()["measure"]
    assert again["completion_minutes"] > first["completion_minutes"]


# --- A18 ---------------------------------------------------------------------------------------


def test_the_daily_panel_counts_the_day(signed_in: TestClient) -> None:
    _, task = _course_and_task(signed_in)
    today = datetime.now(_zone()).date()
    start = datetime.combine(today, time(0, 0), _zone())  # never yesterday at 00:10
    body = {"started_at": start.isoformat(), "ended_at": (start + _m(20)).isoformat()}
    signed_in.post(f"{API}/study-time", json=body)
    book = signed_in.post(f"{API}/books", json={"name": "Notes"}).json()["id"]
    signed_in.post(
        f"{API}/books/{book}/assets",
        json={"title": "A", "content": {"format": "text", "markdown": "hello world"}},
    )
    res = signed_in.get(f"{API}/progress/daily")
    assert res.status_code == 200
    panel = res.json()
    assert panel["on_date"] == today.isoformat()
    assert panel["minutes"] == 20 and panel["assets_made"] == 1
    assert panel["label"] in ("low", "normal", "good", "excellent")


def test_the_week_is_the_sum_of_its_days(signed_in: TestClient) -> None:
    _, task = _course_and_task(signed_in)
    day = _tomorrow()
    session = _mission(signed_in, task, day)
    signed_in.patch(f"{API}/sessions/{session}", json={"status": "done"})
    week = signed_in.get(f"{API}/progress/weekly?start={day}").json()
    assert len(week["days"]) == 7
    assert week["minutes"] == sum(d["minutes"] for d in week["days"]) == 60
    assert week["stars"] == round(sum(d["stars"] for d in week["days"]), 1)
    assert week["keep_rate"] in (None, 1.0)
    one = next(d for d in week["days"] if d["on_date"] == day.isoformat())
    assert [item["id"] for item in one["done"]] == [session]


def test_habits_need_data(signed_in: TestClient) -> None:
    assert signed_in.get(f"{API}/progress/habits").json()["confidence"] == 0
    with Session(engine) as db:
        user = db.query(UserRow).one()
        for n in range(1, 8):
            day = datetime.now(_zone()).date() - timedelta(days=n)
            start = datetime.combine(day, time(19, 0), _zone())
            study_time._add(db, user, study_time.StudyTimeSource.focus_timer, start, start + _m(40))
        db.commit()
    habits = signed_in.get(f"{API}/progress/habits").json()
    assert habits["usual_start"] == "19:00:00" and habits["usual_end"] == "19:40:00"
    assert habits["study_days"] == 7 and habits["confidence"] == 0.25
    assert habits["session_minutes"] == 40


def test_a_scheduled_asset_not_studied_for_two_weeks_needs_review(signed_in: TestClient) -> None:
    book = signed_in.post(f"{API}/books", json={"name": "Notes"}).json()["id"]
    body = {"title": "A", "content": {"format": "text", "markdown": "hello"}, "schedule": True}
    asset_id = signed_in.post(f"{API}/books/{book}/assets", json=body).json()["id"]
    with Session(engine) as db:
        user = db.query(UserRow).one()
        later = datetime.now(UTC) + timedelta(days=15)
        assert daily.refresh_asset_status(db, user, later) == 1
        db.commit()
        assert db.get(AssetRow, asset_id).needs_review
        db.get(AssetRow, asset_id).last_studied_at = later
        assert daily.refresh_asset_status(db, user, later) == 1
        assert not db.get(AssetRow, asset_id).needs_review
        db.commit()
    assert signed_in.get(f"{API}/progress/weekly").json()["flagged_book_ids"] == []


def test_one_low_day_reminder_after_eight(signed_in: TestClient) -> None:
    with Session(engine) as db:
        user = db.query(UserRow).one()
        evening = datetime.now(_zone()).replace(hour=20, minute=30)
        daily.low_day_job(db, user, evening)  # no star ever: a new student gets none
        assert db.query(NotificationRow).count() == 0
        db.add(StarEventRow(user_id=user.id, action="mission_done", amount=1,
                            created_at=evening - timedelta(days=3)))  # fmt: skip
        db.commit()
        daily.low_day_job(db, user, evening.replace(hour=19))
        assert db.query(NotificationRow).count() == 0
        daily.low_day_job(db, user, evening)
        daily.low_day_job(db, user, evening)
        rows = db.query(NotificationRow).all()
    assert [row.type for row in rows] == ["low_day"]
