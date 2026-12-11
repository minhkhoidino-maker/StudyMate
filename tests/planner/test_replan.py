"""Automatic replans (seam S10, v2 WP10): what starts one, what stays, what moves (R44, R56)."""

from datetime import date, time, timedelta

import pytest
from fastapi.testclient import TestClient

from src.core import jobs
from src.db import SessionLocal
from src.main import app
from src.models.tables import UserRow
from src.planner import service as planner

API = "/api/v1"
TEXT = "Recursion calls itself on a smaller input until the base case. " * 120


class Clock:
    """The planner's wall clock, set to 08:00 tomorrow (deadlines must be in the real future)."""

    def __init__(self) -> None:
        self.now = (planner.local_now() + timedelta(days=1)).replace(
            hour=8, minute=0, second=0, microsecond=0
        )

    @property
    def today(self) -> date:
        return self.now.date()

    def next_day(self) -> None:
        self.now += timedelta(days=1)
        jobs._last_run.clear()


@pytest.fixture
def clock(monkeypatch) -> Clock:
    found = Clock()
    monkeypatch.setattr(planner, "local_now", lambda: found.now)
    return found


def _course(client: TestClient, code: str) -> int:
    return client.post(f"{API}/courses", json={"code": code, "name": code}).json()["id"]


def _task(client: TestClient, clock: Clock, course: int, days: float, hours: float, **more) -> int:
    body = {
        "course_id": course,
        "title": f"Task due in {days}",
        "type": "lab",
        "deadline": (clock.now + timedelta(days=days)).isoformat(),
        "est_hours": hours,
    }
    res = client.post(f"{API}/tasks", json=body | more)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _book(client: TestClient, course: int, schedule: bool = True, **more) -> int:
    body = {"name": "Recursion", "course_id": course, "schedule": schedule} | more
    return client.post(f"{API}/books", json=body).json()["id"]


def _asset(client: TestClient, book: int, title: str = "Notes", **more) -> dict:
    body = {"title": title, "content": {"format": "text", "markdown": f"{title}. {TEXT}"}} | more
    res = client.post(f"{API}/books/{book}/assets", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def _generate(client: TestClient) -> dict:
    res = client.post(f"{API}/plans/generate")
    assert res.status_code == 200, res.text
    return res.json()


def _current(client: TestClient) -> dict:
    return client.get(f"{API}/plans/current").json()


def _minutes(sessions: list[dict], **match) -> int:
    def length(s: dict) -> int:
        start, end = time.fromisoformat(s["start"]), time.fromisoformat(s["end"])
        return (end.hour - start.hour) * 60 + end.minute - start.minute

    return sum(length(s) for s in sessions if all(s[k] == v for k, v in match.items()))


def _on(plan: dict, day: date) -> list[dict]:
    return [s for s in plan["sessions"] if s["on_date"] == day.isoformat()]


# --- The plan is saved, no preview -------------------------------------------------------------


def test_generate_saves_the_plan(signed_in: TestClient, clock: Clock):
    """There is no "accept" step any more (R44)."""
    _task(signed_in, clock, _course(signed_in, "CS1"), 5, 3)
    plan = _generate(signed_in)
    assert plan["accepted"] is True
    assert plan["changes"] == [] and plan["confidence"] is not None
    assert _current(signed_in)["id"] == plan["id"]


def test_nothing_is_planned_before_the_first_plan(signed_in: TestClient, clock: Clock):
    """Adding work alone makes no plan; "Study today" makes the first one."""
    _task(signed_in, clock, _course(signed_in, "CS1"), 5, 3)
    assert signed_in.get(f"{API}/plans/current").status_code == 404
    plan = signed_in.post(f"{API}/plans/study-today").json()
    assert _on(plan, clock.today)


# --- Tasks -------------------------------------------------------------------------------------


def test_a_new_task_is_planned_from_tomorrow(signed_in: TestClient, clock: Clock):
    """Same plan, same version; today stays as it was, and the student reads what was added."""
    course = _course(signed_in, "CS1")
    _task(signed_in, clock, course, 6, 4)
    before = _generate(signed_in)
    new = _task(signed_in, clock, _course(signed_in, "CS2"), 6, 2)
    after = _current(signed_in)
    assert (after["id"], after["version"]) == (before["id"], before["version"])
    assert _on(after, clock.today) == _on(before, clock.today)
    assert _minutes(after["sessions"], task_id=new) == 120
    added = [c for c in after["changes"] if c["change"] == "added"]
    assert added and {c["reason"] for c in after["changes"]} == {"task_changed"}
    assert after["changed_at"] is not None


def test_another_title_changes_no_plan(signed_in: TestClient, clock: Clock):
    """Only what the planner reads starts a replan."""
    task = _task(signed_in, clock, _course(signed_in, "CS1"), 6, 4)
    before = _generate(signed_in)
    assert signed_in.patch(f"{API}/tasks/{task}", json={"title": "New"}).status_code == 200
    assert _current(signed_in) == before


def test_a_finished_task_leaves_the_plan(signed_in: TestClient, clock: Clock):
    """Its sessions go, also today's: there is nothing left to do in them."""
    task = _task(signed_in, clock, _course(signed_in, "CS1"), 6, 4)
    _generate(signed_in)
    signed_in.patch(f"{API}/tasks/{task}", json={"status": "done"})
    plan = _current(signed_in)
    assert plan["sessions"] == []
    assert {c["change"] for c in plan["changes"]} == {"removed"}
    assert {c["title"] for c in plan["changes"]} == {"Task due in 6"}


def test_a_shortfall_updates_with_the_task(signed_in: TestClient, clock: Clock):
    """Work that does not fit is shown (R45), and the number follows the task."""
    task = _task(signed_in, clock, _course(signed_in, "CS1"), 2, 40)
    plan = _generate(signed_in)
    assert plan["shortfalls"][str(task)] > 0
    signed_in.patch(f"{API}/tasks/{task}", json={"est_hours": 3})
    assert _current(signed_in)["shortfalls"] == {}


# --- Free time and settings --------------------------------------------------------------------


def test_busy_time_moves_future_sessions(signed_in: TestClient, clock: Clock):
    """A whole day becomes busy: its missions go to other days."""
    task = _task(signed_in, clock, _course(signed_in, "CS1"), 8, 12)
    plan = _generate(signed_in)
    day = clock.today + timedelta(days=2)
    assert _on(plan, day)
    busy = {"kind": "busy", "on_date": day.isoformat(), "start": "06:00", "end": "23:45"}
    assert signed_in.post(f"{API}/free-slots", json=busy).status_code == 201
    plan = _current(signed_in)
    assert _on(plan, day) == []
    assert _minutes(plan["sessions"], task_id=task) == 12 * 60
    assert {c["reason"] for c in plan["changes"]} == {"free_time_changed"}


def test_a_rest_day_empties_and_study_today_fills_it(signed_in: TestClient, clock: Clock):
    """Rest days get no missions (R6); "Study today" pulls some in and replans the rest (R7)."""
    task = _task(signed_in, clock, _course(signed_in, "CS1"), 8, 12)
    _generate(signed_in)
    clock.next_day()
    today = clock.today.isoformat()
    tomorrow = clock.today + timedelta(days=1)
    rest = {"rest_dates": [today, tomorrow.isoformat()]}
    saved = signed_in.patch(f"{API}/settings/study-preferences", json=rest)
    assert saved.status_code == 200 and saved.json()["rest_dates"] == rest["rest_dates"]
    assert _on(_current(signed_in), tomorrow) == []
    for session in _on(_current(signed_in), clock.today):
        assert signed_in.delete(f"{API}/sessions/{session['id']}").status_code == 204
    view = signed_in.get(f"{API}/dashboard/today").json()
    assert view["rest_day"] is True and view["sessions"] == []

    plan = signed_in.post(f"{API}/plans/study-today").json()
    assert _on(plan, clock.today)
    assert _on(plan, tomorrow) == []  # only today was opened
    ahead = [s for s in plan["sessions"] if s["on_date"] >= today]  # yesterday was not marked
    assert _minutes(ahead, task_id=task) == 12 * 60
    assert signed_in.get(f"{API}/dashboard/today").json()["rest_day"] is False


def test_a_theme_change_keeps_the_plan(signed_in: TestClient, clock: Clock):
    """The aquarium scene is a study preference too, but says nothing about time."""
    _task(signed_in, clock, _course(signed_in, "CS1"), 6, 4)
    before = _generate(signed_in)
    res = signed_in.patch(f"{API}/settings/study-preferences", json={"chat_backdrop": False})
    assert res.status_code == 200
    assert _current(signed_in) == before


def test_an_archived_course_leaves_the_plan(signed_in: TestClient, clock: Clock):
    """R19, and it comes back when the Course is opened again."""
    course = _course(signed_in, "CS1")
    _task(signed_in, clock, course, 6, 4)
    _generate(signed_in)
    signed_in.patch(f"{API}/courses/{course}", json={"archived": True})
    assert _current(signed_in)["sessions"] == []
    signed_in.patch(f"{API}/courses/{course}", json={"archived": False})
    assert _minutes(_current(signed_in)["sessions"]) == 240


# --- Sessions ----------------------------------------------------------------------------------


def test_a_missed_session_is_planned_again(signed_in: TestClient, clock: Clock):
    """The work comes back from tomorrow on; the missed session stays as it is (R41)."""
    task = _task(signed_in, clock, _course(signed_in, "CS1"), 6, 4)
    plan = _generate(signed_in)
    first = _on(plan, clock.today)[0]
    signed_in.patch(f"{API}/sessions/{first['id']}", json={"status": "missed"})
    plan = _current(signed_in)
    planned = [s for s in plan["sessions"] if s["status"] == "planned"]
    assert _minutes(planned, task_id=task) == 240
    assert first["id"] in {s["id"] for s in plan["sessions"] if s["status"] == "missed"}
    assert {c["reason"] for c in plan["changes"]} == {"session_marked"}


def test_finishing_today_early_brings_more(signed_in: TestClient, clock: Clock):
    """All of today's missions done: the next ones come forward (R37)."""
    _task(signed_in, clock, _course(signed_in, "CS1"), 9, 14)
    prefs = {"max_hours_per_day": 4, "spare_share": 0}
    signed_in.patch(f"{API}/settings/study-preferences", json=prefs)
    plan = _generate(signed_in)
    todays = _on(plan, clock.today)
    for session in todays[1:]:  # a short day
        signed_in.delete(f"{API}/sessions/{session['id']}")
    signed_in.patch(f"{API}/sessions/{todays[0]['id']}", json={"status": "done"})
    plan = _current(signed_in)
    more = [s for s in _on(plan, clock.today) if s["status"] == "planned"]
    assert more
    assert {c["reason"] for c in plan["changes"]} == {"day_done"}


def test_a_dragged_session_stays(signed_in: TestClient, clock: Clock):
    """No automatic replan takes back what the student moved by hand (R36)."""
    course = _course(signed_in, "CS1")
    _task(signed_in, clock, course, 8, 6)
    plan = _generate(signed_in)
    last = plan["sessions"][-1]
    day = clock.today + timedelta(days=6)
    body = {"on_date": day.isoformat(), "start": "12:00", "end": "13:00"}  # in the rest time
    moved = signed_in.patch(f"{API}/sessions/{last['id']}", json=body)
    assert moved.status_code == 200, moved.text
    assert moved.json()["by_hand"] is True
    _task(signed_in, clock, course, 3, 5)
    stays = next(s for s in _current(signed_in)["sessions"] if s["id"] == last["id"])
    assert (stays["on_date"], stays["start"]) == (day.isoformat(), "12:00:00")


def test_a_dragged_session_gives_way_to_its_deadline(signed_in: TestClient, clock: Clock):
    """By hand, but after the new deadline: it cannot stay there (R17)."""
    task = _task(signed_in, clock, _course(signed_in, "CS1"), 8, 2)
    plan = _generate(signed_in)
    last = plan["sessions"][-1]
    day = (clock.today + timedelta(days=6)).isoformat()
    body = {"on_date": day, "start": "09:00", "end": "10:00"}
    assert signed_in.patch(f"{API}/sessions/{last['id']}", json=body).status_code == 200
    due = clock.now + timedelta(days=3)
    signed_in.patch(f"{API}/tasks/{task}", json={"deadline": due.isoformat()})
    plan = _current(signed_in)
    assert _minutes(plan["sessions"], task_id=task) == 120
    assert max(s["on_date"] for s in plan["sessions"]) <= due.date().isoformat()


# --- Books (S5) --------------------------------------------------------------------------------


def test_a_scheduled_book_gets_missions(signed_in: TestClient, clock: Clock):
    """Its unfinished assets are the work (R20); done assets and a deleted Book take it away."""
    course = _course(signed_in, "CS1")
    _task(signed_in, clock, course, 6, 2)
    _generate(signed_in)
    due = (clock.now + timedelta(days=7)).isoformat()
    book = _book(signed_in, course, deadline=due)
    assert not any(s["book_id"] for s in _current(signed_in)["sessions"])  # empty Book (R21)
    asset = _asset(signed_in, book)
    plan = _current(signed_in)
    assert _minutes(plan["sessions"], book_id=book) >= asset["measure"]["completion_minutes"] - 1
    mission = next(s for s in plan["sessions"] if s["book_id"] == book)
    assert (mission["kind"], mission["asset_id"], mission["task_id"]) == ("book", asset["id"], None)
    assert {(c["title"], c["reason"]) for c in plan["changes"]} >= {("Recursion", "book_changed")}

    signed_in.patch(f"{API}/assets/{asset['id']}", json={"done": True})
    assert not any(s["book_id"] for s in _current(signed_in)["sessions"])
    signed_in.patch(f"{API}/assets/{asset['id']}", json={"done": False})
    assert any(s["book_id"] for s in _current(signed_in)["sessions"])
    assert signed_in.delete(f"{API}/books/{book}").status_code == 204
    assert not any(s["book_id"] for s in _current(signed_in)["sessions"])


def test_only_chosen_books_are_planned(signed_in: TestClient, clock: Clock):
    """Nothing is scheduled unless asked; one asset can be chosen alone (R21b)."""
    course = _course(signed_in, "CS1")
    book = _book(signed_in, course, schedule=False)
    _asset(signed_in, book, "Trees")
    assert _generate(signed_in)["sessions"] == []
    one = _asset(signed_in, book, "Graphs", schedule=True)
    sessions = _current(signed_in)["sessions"]
    assert {(s["kind"], s["asset_id"]) for s in sessions} == {("asset", one["id"])}
    signed_in.patch(f"{API}/assets/{one['id']}", json={"schedule": False})
    assert _current(signed_in)["sessions"] == []


def test_book_missions_can_be_moved_and_done(signed_in: TestClient, clock: Clock):
    """Drag, mark and delete work without a task, and studied time comes off the Book."""
    course = _course(signed_in, "CS1")
    book = _book(signed_in, course)
    for title in ("Trees", "Graphs", "Heaps", "Tries", "Sorting", "Hashing"):
        _asset(signed_in, book, title)
    plan = _generate(signed_in)
    total = _minutes(plan["sessions"], book_id=book)
    first, *_, last = plan["sessions"]
    day = (clock.today + timedelta(days=9)).isoformat()
    body = {"on_date": day, "start": "09:00", "end": "09:30"}
    moved = signed_in.patch(f"{API}/sessions/{last['id']}", json=body)
    assert moved.status_code == 200, moved.text
    done = signed_in.patch(f"{API}/sessions/{first['id']}", json={"status": "done"})
    assert done.status_code == 200, done.text
    clock.next_day()
    assert signed_in.get(f"{API}/dashboard/today").status_code == 200
    left = [s for s in _current(signed_in)["sessions"] if s["status"] == "planned"]
    assert 0 < _minutes(left, book_id=book) < total
    assert signed_in.delete(f"{API}/sessions/{last['id']}").status_code == 204


def test_a_task_links_only_to_an_own_book(signed_in: TestClient, clock: Clock):
    """Someone else's Book is "not found", like everywhere (AGENTS.md 5.2)."""
    other = TestClient(app)
    body = {
        "name": "An",
        "email": "other@example.com",
        "password": "secret123",
        "confirm_password": "secret123",
    }
    assert other.post(f"{API}/auth/signup", json=body).status_code == 201
    book = _book(other, _course(other, "CS9"))
    course = _course(signed_in, "CS1")
    task = _task(signed_in, clock, course, 5, 2)
    assert signed_in.patch(f"{API}/tasks/{task}", json={"book_id": book}).status_code == 404
    due = (clock.now + timedelta(days=3)).isoformat()
    new = {"course_id": course, "title": "x", "type": "lab", "deadline": due, "book_id": book}
    assert signed_in.post(f"{API}/tasks", json=new).status_code == 404


# --- A new day ---------------------------------------------------------------------------------


def test_a_new_day_plans_what_was_not_done(signed_in: TestClient, clock: Clock):
    """Yesterday's unmarked missions go back into the plan on the first visit (R44)."""
    task = _task(signed_in, clock, _course(signed_in, "CS1"), 9, 10)
    plan = _generate(signed_in)
    assert _on(plan, clock.today)
    clock.next_day()
    assert signed_in.get(f"{API}/dashboard/today").json()["sessions"]
    plan = _current(signed_in)
    ahead = [s for s in plan["sessions"] if s["on_date"] >= clock.today.isoformat()]
    assert _minutes(ahead, task_id=task) == 600
    again = signed_in.get(f"{API}/dashboard/today")
    assert again.status_code == 200 and _current(signed_in) == plan  # once a day


def test_an_empty_day_takes_missions_from_the_next_days(signed_in: TestClient, clock: Clock):
    """A day with nothing planned, not a rest day, is filled on its own (R38)."""
    _task(signed_in, clock, _course(signed_in, "CS1"), 9, 10)
    plan = _generate(signed_in)
    tomorrow = clock.today + timedelta(days=1)
    for session in _on(plan, tomorrow):
        signed_in.delete(f"{API}/sessions/{session['id']}")
    clock.next_day()
    assert signed_in.get(f"{API}/dashboard/today").json()["sessions"]


def test_replans_settle(signed_in: TestClient, clock: Clock):
    """Replanning without news changes nothing: no message, same ids, same times."""
    for n, code in enumerate(("CS1", "CS2", "CS3")):
        _task(signed_in, clock, _course(signed_in, code), 5 + n, 5)
    _generate(signed_in)
    before = _current(signed_in)
    with SessionLocal() as db:
        planner.replan(db, db.get(UserRow, before["user_id"]), planner.PlanReason.new_day)
    assert _current(signed_in) == before


def test_old_drafts_do_not_undo_a_replan(signed_in: TestClient, clock: Clock):
    """A chat draft made before an automatic replan answers PLAN_REPLACED (BUG-22, R44)."""
    course = _course(signed_in, "CS1")
    _task(signed_in, clock, course, 6, 4)
    _generate(signed_in)
    chat = signed_in.post(f"{API}/chat", json={"text": "plan my week"}).json()
    draft = chat["action"]["payload"]["plan"]
    _task(signed_in, clock, course, 6, 2)
    res = signed_in.post(f"{API}/plans/{draft['id']}/accept")
    assert (res.status_code, res.json()["error"]["code"]) == (409, "PLAN_REPLACED")


def test_a_draft_can_be_added_to_the_schedule(signed_in: TestClient, clock: Clock):
    """Nothing happened since: the card's button puts it in the schedule (CHT-02)."""
    _task(signed_in, clock, _course(signed_in, "CS1"), 6, 4)
    chat = signed_in.post(f"{API}/chat", json={"text": "plan my week"}).json()
    draft = chat["action"]["payload"]["plan"]
    assert signed_in.get(f"{API}/plans/current").status_code == 404
    assert signed_in.post(f"{API}/plans/{draft['id']}/accept").status_code == 200
    assert _minutes(_current(signed_in)["sessions"]) == 240
