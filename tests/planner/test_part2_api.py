"""A05 part 2 through the API (v2 WP11): broken rules, lesson hours, reviews, learned order."""

from datetime import UTC, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai.stub import StubClient
from src.core import jobs
from src.db import SessionLocal
from src.models.schemas import PlanRule, RuleProposal
from src.models.tables import (
    MasteryStateRow,
    OrderPairRow,
    RefereeLogRow,
    StarEventRow,
    StudyPlanRow,
    UserRow,
)
from src.notifications import service as notifications
from src.planner import service as planner
from tests.planner import test_replan
from tests.planner.test_replan import (
    API,
    Clock,
    _asset,
    _book,
    _course,
    _current,
    _generate,
    _on,
    _task,
)

clock = test_replan.clock  # the fixture


def _set(client: TestClient, **changes) -> None:
    body = {"preferred_start": "08:00", "preferred_end": "22:00"} | changes
    res = client.patch(f"{API}/settings/study-preferences", json=body)
    assert res.status_code == 200, res.text


def _notes(client: TestClient, clock: Clock) -> list[str]:
    with SessionLocal() as db:
        user = db.scalars(select(UserRow)).first()
        notifications.refresh(db, user, clock.now)
    return [one["text"] for one in client.get(f"{API}/notifications").json()]


def _rules(plan: dict) -> set[str]:
    return {one["rule"] for one in plan["rules_broken"]}


# --- Broken rules (R49 – R54) ------------------------------------------------------------------


@pytest.fixture
def rest_tomorrow(signed_in: TestClient, clock: Clock) -> TestClient:
    """Tomorrow is a rest day, and a 14-hour lab is due at the end of it."""
    _set(signed_in, rest_dates=[(clock.today + timedelta(days=1)).isoformat()])
    _task(signed_in, clock, _course(signed_in, "OOP"), 1.6, 13, title="Lab 3")
    return signed_in


def test_the_plan_says_which_rules_it_broke(rest_tomorrow: TestClient, clock: Clock):
    """Do it and tell (R53): the rule, the work, the days, in the plan and as a notification."""
    plan = _generate(rest_tomorrow)
    assert plan["shortfalls"] == {}
    [day_off] = [one for one in plan["rules_broken"] if one["rule"] == "rest_day"]
    tomorrow = clock.today + timedelta(days=1)
    assert day_off["title"] == "Lab 3" and day_off["dates"] == [tomorrow.isoformat()]
    assert all("rest_day" in s["rules_broken"] for s in _on(plan, tomorrow))
    [risk] = plan["risks"]
    assert risk["state"] == "rules_broken" and risk["coefficient"] > 1
    told = [text for text in _notes(rest_tomorrow, clock) if "Lab 3" in text]
    assert any(f"{tomorrow:%d/%m}" in text and "ngày nghỉ" in text for text in told)
    assert len(_notes(rest_tomorrow, clock)) == len(set(_notes(rest_tomorrow, clock)))


def test_refusing_a_rule_replans_and_warns(rest_tomorrow: TestClient, clock: Clock):
    """ "Not my day off" (R36): the mission leaves that day, and the student is warned at once."""
    _generate(rest_tomorrow)
    _set(rest_tomorrow, refused_rules=["rest_day"])
    plan = _current(rest_tomorrow)
    assert _on(plan, clock.today + timedelta(days=1)) == []
    assert "rest_day" not in _rules(plan)
    assert plan["risks"][0]["state"] == "impossible" and plan["risks"][0]["missing_minutes"] > 0
    assert any("không kịp" in text for text in _notes(rest_tomorrow, clock))
    _set(rest_tomorrow, refused_rules=[])
    assert "rest_day" in _rules(_current(rest_tomorrow))


def test_a_refused_rule_also_clears_today(signed_in: TestClient, clock: Clock):
    """A mission of today that breaks the refused rule does not stay."""
    _task(signed_in, clock, _course(signed_in, "OOP"), 0.59, 8)
    plan = _generate(signed_in)
    assert "rest_time" in _rules(plan)
    _set(signed_in, refused_rules=["rest_time"])
    for s in _on(_current(signed_in), clock.today):
        assert s["end"] <= "11:00:00" or s["start"] >= "13:00:00"


def test_a_dragged_mission_is_the_students_choice(rest_tomorrow: TestClient, clock: Clock):
    """Once dragged, a mission is no broken rule of the planner any more."""
    plan = _generate(rest_tomorrow)
    tomorrow = clock.today + timedelta(days=1)
    for s in _on(plan, tomorrow):
        moved = {"on_date": s["on_date"], "start": s["start"], "end": s["end"]}
        assert rest_tomorrow.patch(f"{API}/sessions/{s['id']}", json=moved).status_code == 200
    assert "rest_day" not in _rules(_current(rest_tomorrow))


def test_impossible_is_told_however_far(signed_in: TestClient, clock: Clock):
    """20 days ahead, and already a warning (R54)."""
    _set(signed_in, rest_weekdays=[0, 1, 2, 3, 4, 5, 6], refused_rules=["rest_day"])
    _task(signed_in, clock, _course(signed_in, "OOP"), 20, 30, title="Project")
    plan = _generate(signed_in)
    assert plan["shortfalls"] == {} and plan["risks"][0]["state"] == "impossible"
    assert any("Project không kịp" in text for text in _notes(signed_in, clock))


def test_unknown_rules_are_refused(signed_in: TestClient):
    path = f"{API}/settings/study-preferences"
    assert signed_in.patch(path, json={"refused_rules": ["class_time"]}).status_code == 422
    assert signed_in.patch(path, json={"refused_rules": None}).status_code == 422


# --- Lesson hours (R28 – R30) ------------------------------------------------------------------


def test_an_exam_lands_on_its_class(signed_in: TestClient, clock: Clock):
    """Placed on its own, study ends before the class; taken off, and moved by its deadline."""
    course, day = _course(signed_in, "MTH"), clock.today + timedelta(days=2)
    for start, end, label in (("13:00", "15:00", "E201"), ("16:00", "18:00", "E202")):
        slot = {"kind": "class", "on_date": day.isoformat(), "start": start, "end": end}
        res = signed_in.post(f"{API}/free-slots", json=slot | {"course_id": course, "label": label})
        assert res.status_code == 201, res.text
    due = datetime.combine(day, time(14), clock.now.tzinfo)
    exam = _task(signed_in, clock, course, 1, 12, type="exam", deadline=due.isoformat())
    _set(signed_in, buffer_days_before_exam=0, class_buffer_hours=0)
    _generate(signed_in)

    def places() -> list[dict]:
        params = {"start": clock.today.isoformat(), "end": day.isoformat()}
        return signed_in.get(f"{API}/lesson-hours", params=params).json()

    [place] = places()
    assert (place["task_id"], place["label"], place["start"]) == (exam, "E201", "13:00:00")
    last = _on(_current(signed_in), day)
    assert last and all(s["end"] <= "13:00:00" for s in last)
    dragged = {"on_date": day.isoformat(), "start": "12:30:00", "end": "14:00:00"}
    assert signed_in.patch(f"{API}/sessions/{last[0]['id']}", json=dragged).status_code == 409

    signed_in.patch(f"{API}/tasks/{exam}", json={"on_lesson_hour": False})
    assert places() == []
    later = datetime.combine(day, time(16), clock.now.tzinfo).isoformat()
    signed_in.patch(f"{API}/tasks/{exam}", json={"on_lesson_hour": True, "deadline": later})
    assert [one["label"] for one in places()] == ["E202"]
    assert signed_in.get(f"{API}/dashboard/today").json()["lesson_hours"] == []
    clock.now += timedelta(days=2)
    [today] = signed_in.get(f"{API}/dashboard/today").json()["lesson_hours"]
    assert today["task_id"] == exam


# --- Weak topics (R39, R40) --------------------------------------------------------------------


def _weak(asset: dict, clock: Clock, known: float = 0.2, weak: bool = True) -> None:
    with SessionLocal() as db:
        user = db.scalars(select(UserRow)).first()
        db.add(
            MasteryStateRow(
                user_id=user.id,
                asset_id=asset["id"],
                book_id=asset["book_id"],
                p_mastered=known,
                answers=5,
                weak=weak,
                weak_since=clock.now.astimezone(UTC) if weak else None,
                last_seen_at=clock.now.astimezone(UTC),
            )
        )
        db.commit()


def test_a_weak_topic_gets_one_review(signed_in: TestClient, clock: Clock):
    """30 minutes within 3 days; once done, not again for a week."""
    book = _book(signed_in, _course(signed_in, "CS1"))
    asset = _asset(signed_in, book, title="Pointers")
    assert signed_in.patch(f"{API}/assets/{asset['id']}", json={"done": True}).status_code == 200
    _weak(asset, clock)
    plan = _generate(signed_in)
    [found] = [s for s in plan["sessions"] if s["kind"] == "weak_review"]
    assert found["asset_id"] == asset["id"] and found["book_id"] == book
    assert found["on_date"] <= (clock.today + timedelta(days=3)).isoformat()
    again = _generate(signed_in)
    [found] = [s for s in again["sessions"] if s["kind"] == "weak_review"]
    signed_in.patch(f"{API}/sessions/{found['id']}", json={"status": "done"})
    plan = _generate(signed_in)
    assert [s["status"] for s in plan["sessions"] if s["kind"] == "weak_review"] == ["done"]


def test_no_review_for_a_book_that_is_not_scheduled(signed_in: TestClient, clock: Clock):
    """Automatic missions only for what the student chose (R21d)."""
    asset = _asset(signed_in, _book(signed_in, _course(signed_in, "CS1"), schedule=False))
    _weak(asset, clock)
    _task(signed_in, clock, _course(signed_in, "CS2"), 5, 2)
    assert {s["kind"] for s in _generate(signed_in)["sessions"]} == {"task"}


def test_weak_assets_get_more_time_strong_ones_less(signed_in: TestClient, clock: Clock):
    from src.books.service import schedulable_work

    book = _book(signed_in, _course(signed_in, "CS1"))
    one, two = _asset(signed_in, book, "One"), _asset(signed_in, book, "Two")

    def minutes() -> list[float]:
        with SessionLocal() as db:
            [item] = schedulable_work(db, db.scalars(select(UserRow)).first())
            return [part.minutes for part in item.parts]

    usual = minutes()
    _weak(one, clock)
    _weak(two, clock, known=0.95, weak=False)
    assert minutes() == [pytest.approx(usual[0] * 1.25), pytest.approx(usual[1] * 0.8)]


# --- The order the student likes (R57) ---------------------------------------------------------


def test_doing_a_later_mission_first_is_remembered(signed_in: TestClient, clock: Clock):
    """ "Chose X over Y": only missions planned earlier today, not the one after."""
    for code in ("AAA", "BBB", "CCC"):
        _task(signed_in, clock, _course(signed_in, code), 2, 2)
    missions = _on(_generate(signed_in), clock.today)
    others = [s for s in missions[1:] if s["task_id"] != missions[0]["task_id"]]
    signed_in.patch(f"{API}/sessions/{others[0]['id']}", json={"status": "done"})
    with SessionLocal() as db:
        [pair] = db.scalars(select(OrderPairRow)).all()
        assert pair.chosen["course_id"] != pair.over["course_id"]
        assert pair.part_of_day == "morning"
    signed_in.patch(f"{API}/sessions/{missions[0]['id']}", json={"status": "done"})
    with SessionLocal() as db:
        assert len(db.scalars(select(OrderPairRow)).all()) == 1


def test_suggest_a_higher_priority(signed_in: TestClient, clock: Clock):
    """Asked after a clear habit; "no" is quiet for 14 days, "yes" changes the open tasks."""
    liked, other = _course(signed_in, "OOP"), _course(signed_in, "MTH")
    tasks = [_task(signed_in, clock, liked, days, 2) for days in (5, 40)]
    path = f"{API}/plans/priority-suggestion"
    assert signed_in.get(path).json() is None
    with SessionLocal() as db:
        user = db.scalars(select(UserRow)).first()
        for _ in range(10):
            sides = {"chosen": {"course_id": liked}, "over": {"course_id": other}}
            db.add(OrderPairRow(user_id=user.id, part_of_day="morning", **sides))
        db.commit()
    found = signed_in.get(path).json()
    assert (found["course_code"], found["task_ids"], found["first"]) == ("OOP", tasks, 10)
    body = {"course_id": liked, "accept": False}
    assert signed_in.post(path, json=body).status_code == 204
    assert signed_in.get(path).json() is None
    clock.now += timedelta(days=13)
    assert signed_in.get(path).json() is None
    clock.now += timedelta(days=1)
    assert signed_in.get(path).json()["course_id"] == liked
    signed_in.post(path, json=body | {"accept": True})
    assert {t["priority"] for t in signed_in.get(f"{API}/tasks").json()} == {"high"}
    assert signed_in.get(path).json() is None
    assert signed_in.post(path, json={"course_id": 999, "accept": True}).status_code == 404


# --- D16: the week's load ----------------------------------------------------------------------


def test_two_low_weeks_make_a_smaller_plan(signed_in: TestClient, clock: Clock):
    """Only for a student who had started by then; a new one gets a normal plan."""
    _task(signed_in, clock, _course(signed_in, "OOP"), 10, 10)
    assert _generate(signed_in)["load"] == 1
    with SessionLocal() as db:
        user = db.scalars(select(UserRow)).first()
        started = clock.now.astimezone(UTC) - timedelta(days=30)
        db.add(StarEventRow(user_id=user.id, action="answer_correct", amount=1, created_at=started))
        db.commit()
    assert _generate(signed_in)["load"] == 0.85
    assert _current(signed_in)["load"] == 0.85


# --- R47: the check by AI ----------------------------------------------------------------------


def _check(clock: Clock) -> list[RefereeLogRow]:
    with SessionLocal() as db:
        user = db.scalars(select(UserRow)).first()
        jobs._last_run.clear()
        jobs.run_one(db, user, planner.CHECK_RULES)
        return list(db.scalars(select(RefereeLogRow).where(RefereeLogRow.algorithm == "A05")))


def test_ai_is_asked_once_and_cannot_lose_a_deadline(rest_tomorrow: TestClient, clock: Clock):
    """A proposal that would miss the deadline is never used."""
    StubClient.register(
        RuleProposal, lambda system, user: RuleProposal(keep=[PlanRule.rest_day], reason="no")
    )
    with SessionLocal() as db:
        assert db.scalars(select(StudyPlanRow)).all() == []
    _set(rest_tomorrow)
    before = _generate(rest_tomorrow)
    if before["confidence"] >= 0.6:  # the lab has hours of its own: make the plan unsure
        with SessionLocal() as db:
            db.scalars(select(StudyPlanRow)).first().confidence = 0.3
            db.commit()
    [log] = _check(clock)
    assert log.outcome == "kept_algorithm"
    assert "Lab 3" not in str(log.algo_result)
    assert len(_check(clock)) == 1
    assert _current(rest_tomorrow)["sessions"] == before["sessions"]


def test_a_milder_plan_from_ai_is_used_while_it_is_better(
    rest_tomorrow: TestClient, clock: Clock, monkeypatch: pytest.MonkeyPatch
):
    """The planner plans again with the rule kept; the proposal is dropped once it loses."""
    StubClient.register(
        RuleProposal, lambda system, user: RuleProposal(keep=[PlanRule.rest_day], reason="ok")
    )
    _generate(rest_tomorrow)
    with SessionLocal() as db:
        db.scalars(select(StudyPlanRow)).first().confidence = 0.3
        db.commit()
    with monkeypatch.context() as patched:  # say that only rest days hurt, and nothing is lost
        patched.setattr(
            planner.scheduler,
            "cost",
            lambda items, found: (0, sum(PlanRule.rest_day in s.rules_broken for s in found[0])),
        )
        [log] = _check(clock)
        assert log.outcome != "kept_algorithm"
        assert "rest_day" not in _rules(_current(rest_tomorrow))
    _set(rest_tomorrow, session_minutes=45)  # any change: planned again, the real cost counts
    assert "rest_day" in _rules(_current(rest_tomorrow))
