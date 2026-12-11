"""The v2 scheduling rules (A05 part 1, WP10): pure planner, no database."""

from datetime import date, datetime, time, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

from src.models.schemas import (
    FreeSlot,
    Priority,
    SessionKind,
    SessionStatus,
    StudyPreferences,
    StudySession,
    Task,
    TaskType,
    WorkItem,
    WorkPart,
)
from src.planner import work
from src.planner.scheduler import plan_confidence, plan_work, replan_work

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 2, 8, 0, tzinfo=TZ)  # a Monday, 08:00 local
TODAY = NOW.date()
ALL_DAY = [
    FreeSlot(id=d + 1, user_id=1, kind="free", weekday=d, start=time(8), end=time(22))
    for d in range(7)
]


def prefs(**changes) -> StudyPreferences:
    values = {"user_id": 1, "daily_rest_intervals": [], "spare_share": 0} | changes
    return StudyPreferences(**values)


def task(id: int, hours: float, days: float, course: int = 1, **changes) -> Task:
    values = {
        "id": id,
        "user_id": 1,
        "course_id": course,
        "title": f"T{id}",
        "type": TaskType.assignment,
        "deadline": NOW + timedelta(days=days),
        "est_hours": hours,
        "created_at": NOW,
    }
    return Task(**(values | changes))


def book(id: int, *minutes: float, days: float | None = None, complexity=0.0, course=9) -> WorkItem:
    parts = [
        WorkPart(asset_id=id * 100 + n, minutes=m, complexity=complexity)
        for n, m in enumerate(minutes)
    ]
    return WorkItem(
        key=f"book:{id}",
        kind=SessionKind.book,
        book_id=id,
        subject=f"course:{course}",
        title=f"B{id}",
        deadline=NOW + timedelta(days=days) if days is not None else None,
        minutes=round(sum(minutes)),
        parts=parts,
        confidence=0.8,
    )


def session(id: int, day: date, start: int, end: int, **changes) -> StudySession:
    values = {"id": id, "plan_id": 1, "on_date": day, "start": time(start), "end": time(end)}
    return StudySession(**(values | changes))


def plan(tasks=(), books=(), slots=ALL_DAY, fixed=(), first_day=None, **changes):
    items = work.work_items(list(tasks), list(books), list(fixed))
    return plan_work(
        NOW, items, list(slots), prefs(**changes), list(fixed), tz=TZ, first_day=first_day
    )


def length(s: StudySession) -> int:
    return work.length(s)


def by_day(sessions: list[StudySession]) -> dict[date, list[StudySession]]:
    days: dict[date, list[StudySession]] = {}
    for s in sessions:
        days.setdefault(s.on_date, []).append(s)
    return days


# --- R25 / R26: subjects -----------------------------------------------------------------------


def test_two_subjects_alternate():
    """Two courses with work: no two tasks of one course follow each other (R25)."""
    tasks = [task(1, 4, 6, 1), task(2, 4, 6, 1), task(3, 4, 6, 2), task(4, 4, 6, 2)]
    sessions, shortfalls = plan(tasks)
    assert shortfalls == {}
    course = {t.id: t.course_id for t in tasks}
    for missions in by_day(sessions).values():
        for one, two in pairwise(missions):
            assert one.task_id == two.task_id or course[one.task_id] != course[two.task_id]


def test_one_subject_is_still_planned():
    """With nothing else to study, the rule never leaves work out (R25 is soft)."""
    sessions, shortfalls = plan([task(1, 3, 2), task(2, 3, 2)])
    assert shortfalls == {}
    assert sum(map(length, sessions)) == 6 * 60


# --- R34: spare room ---------------------------------------------------------------------------


def test_spare_room_stays_free():
    """20 % of the daily maximum is left empty while every deadline fits (R34)."""
    sessions, shortfalls = plan([task(1, 12, 10), task(2, 8, 10, 2)], spare_share=0.2)
    assert shortfalls == {}
    for missions in by_day(sessions).values():
        assert sum(map(length, missions)) <= 0.8 * 4 * 60


def test_spare_room_saves_a_deadline():
    """A deadline that does not fit otherwise uses the spare room, up to the daily maximum."""
    tight = [task(1, 11.5, 2.9)]  # three days of 4 h; 9.6 h without the spare room
    sessions, shortfalls = plan(tight, spare_share=0.2)
    assert shortfalls == {}
    days = [sum(map(length, missions)) for missions in by_day(sessions).values()]
    assert max(days) > 0.8 * 4 * 60 and max(days) <= 4 * 60


def test_only_the_tight_deadline_uses_the_spare_room():
    """Another task does not profit from the room opened for the tight one (R34)."""
    tasks = [task(1, 11.5, 2.9), task(2, 10, 12, 2)]
    sessions, shortfalls = plan(tasks, spare_share=0.2)
    assert shortfalls == {}
    for day, missions in by_day(sessions).items():
        if day > TODAY + timedelta(days=3):
            assert sum(map(length, missions)) <= 0.8 * 4 * 60


# --- R6 / R7 / R31: rest days ------------------------------------------------------------------


def test_rest_days_get_no_missions():
    """Weekly rest days and single dates stay empty (R6)."""
    holiday = TODAY + timedelta(days=2)
    sessions, _ = plan([task(1, 20, 10)], rest_weekdays=[6], rest_dates=[holiday])
    assert sessions
    assert all(s.on_date.weekday() != 6 and s.on_date != holiday for s in sessions)


def test_study_today_opens_one_rest_day():
    """A date in `study_dates` is a normal day again (R7)."""
    sunday = TODAY + timedelta(days=6)
    sessions, _ = plan([task(1, 28, 10)], rest_weekdays=[6], study_dates=[sunday])
    assert any(s.on_date == sunday for s in sessions)


def test_deadline_on_a_rest_day_is_met_before_it():
    """Work due on a rest day is planned to end on the last normal day before it (R31)."""
    sunday = TODAY + timedelta(days=6)
    due = datetime.combine(sunday, time(20), tzinfo=TZ)
    sessions, shortfalls = plan([task(1, 6, 0, deadline=due)], rest_weekdays=[6])
    assert shortfalls == {}
    assert max(s.on_date for s in sessions) < sunday


# --- R13 / R14: length of study ----------------------------------------------------------------


def test_no_more_than_two_hours_in_a_row():
    """After 120 minutes of study comes a break of at least 20 minutes (R13)."""
    tasks = [task(1, 8, 3), task(2, 8, 3, 2)]
    sessions, _ = plan(tasks, max_hours_per_day=8, break_minutes=5)
    for missions in by_day(sessions).values():
        in_a_row, last = 0, None
        for s in sorted(missions, key=lambda s: s.start):
            start = s.start.hour * 60 + s.start.minute
            in_a_row = in_a_row + length(s) if last is not None and start - last < 20 else length(s)
            last = s.end.hour * 60 + s.end.minute
            assert in_a_row <= 120


def test_complex_material_gets_shorter_sessions():
    """Complexity 1 makes 60-minute sessions 42 → 30 minutes on the grid; 0 changes nothing."""
    easy, _ = plan(books=[book(1, 120, days=5)])
    hard, _ = plan(books=[book(1, 120, days=5, complexity=1)])
    assert {length(s) for s in easy} == {60}
    assert {length(s) for s in hard} == {30}
    assert sum(map(length, hard)) == sum(map(length, easy)) == 120


# --- R20–R23: Books ----------------------------------------------------------------------------


def test_a_book_with_a_deadline_is_planned_in_asset_order():
    """A Book's missions carry the Book and the asset to start with, in reading order (R20)."""
    sessions, shortfalls = plan(books=[book(1, 60, 60, 60, days=5)])
    assert shortfalls == {}
    assert [s.asset_id for s in sessions] == [100, 101, 102]
    assert {(s.kind, s.book_id, s.task_id) for s in sessions} == {(SessionKind.book, 1, None)}


def test_a_book_without_a_deadline_comes_after_timed_work():
    """It fills the room that is left, and never shows up as a shortfall (R23)."""
    sessions, shortfalls = plan([task(1, 4, 3)], [book(1, 3000)], max_hours_per_day=2)
    assert shortfalls == {}
    last_of_task = max((s.on_date, s.start) for s in sessions if s.task_id == 1)
    first_of_book = min((s.on_date, s.start) for s in sessions if s.book_id == 1)
    assert last_of_task < first_of_book


def test_a_linked_book_is_not_counted_twice():
    """One item: the earlier deadline and the larger amount of work (R22)."""
    linked = task(1, 2, 8, book_id=5)
    [item] = work.work_items([linked], [book(5, 100, 80, days=4)], [])
    assert (item.task_id, item.book_id, item.minutes) == (1, 5, 180)
    assert item.deadline == NOW + timedelta(days=4)
    sessions, _ = plan([linked], [book(5, 100, 80, days=4)])
    assert sum(map(length, sessions)) == 180
    assert {s.task_id for s in sessions} == {1}


def test_studied_minutes_come_off_the_book():
    """60 minutes done of 120: one hour is left, starting with the second asset."""
    done = session(
        7, TODAY - timedelta(days=1), 9, 10, book_id=1, asset_id=100, status=SessionStatus.done
    )
    sessions, _ = plan(books=[book(1, 60, 60, days=5)], fixed=[done])
    new = [s for s in sessions if s.id == 0]
    assert [(length(s), s.asset_id) for s in new] == [(60, 101)]


def test_an_empty_book_is_not_planned():
    """No asset left to study, no mission (R21)."""
    assert work.work_items([], [book(1, days=3)], []) == []


# --- R44 / R49 / R56: replans ------------------------------------------------------------------


def _replan(tasks, kept=(), todays=(), open_today=False, **changes):
    old = [*kept, *todays]
    items = work.work_items(list(tasks), [], old)
    return replan_work(
        NOW, items, ALL_DAY, prefs(**changes), list(kept), list(todays), open_today, TZ
    )


def test_a_replan_leaves_today_alone():
    """Today's mission stays and nothing is added to today (R44, R56)."""
    mission = session(5, TODAY, 14, 15, task_id=1)
    sessions, shortfalls = _replan([task(1, 4, 6), task(2, 4, 6, 2)], todays=[mission])
    assert shortfalls == {}
    assert [s for s in sessions if s.on_date == TODAY] == [mission]


def test_a_replan_may_open_today():
    """ "Study today" and an early finish add work to today (R7, R37)."""
    sessions, _ = _replan([task(1, 4, 6)], open_today=True)
    assert any(s.on_date == TODAY for s in sessions)


def test_a_deadline_tonight_is_planned_today():
    """Waiting for tomorrow would miss it, so today gets the work (R49)."""
    mission = session(5, TODAY, 9, 10, task_id=2)
    tasks = [task(1, 2, 0.5), task(2, 4, 6, 2)]
    sessions, shortfalls = _replan(tasks, todays=[mission])
    assert shortfalls == {}
    assert mission in sessions  # there was room around today's mission
    assert sum(length(s) for s in sessions if s.task_id == 1) == 120


def test_todays_missions_move_only_for_a_deadline():
    """No room left today: the mission that can wait makes place (R49)."""
    evening = datetime.combine(TODAY, time(13), tzinfo=TZ)
    missions = [session(5, TODAY, 8, 10, task_id=2), session(6, TODAY, 11, 13, task_id=2)]
    tasks = [task(1, 3, 0, deadline=evening), task(2, 4, 6, 2)]
    sessions, shortfalls = _replan(tasks, todays=missions, break_minutes=0)
    assert shortfalls == {}
    assert sum(length(s) for s in sessions if s.task_id == 1) == 180
    assert sum(length(s) for s in sessions if s.task_id == 2) == 240


def test_plan_changes_say_what_moved():
    """Same time: nothing to say. The rest is moved, resized, removed or added."""
    d1, d2 = TODAY + timedelta(days=1), TODAY + timedelta(days=2)
    old = [
        session(1, d1, 9, 10, task_id=1),
        session(2, d1, 11, 12, task_id=2),
        session(3, d2, 9, 10, task_id=3),
    ]
    new = [
        session(0, d1, 9, 10, task_id=1),
        session(0, d2, 11, 12, task_id=2),
        session(0, d2, 14, 15, book_id=4),
    ]
    titles = {"task:2": "Lab", "task:3": "Quiz", "book:4": "Graphs"}
    changes = work.plan_changes(old, new, titles, "task_changed")
    found = {(c.title, c.change, c.session_id, c.from_date, c.to_date) for c in changes}
    assert found == {
        ("Lab", "moved", 2, d1, d2),
        ("Quiz", "removed", 3, d2, None),
        ("Graphs", "added", None, None, d2),
    }


def test_confidence_falls_with_shortfalls_and_guesses():
    """Default hours are only a guess; work that does not fit lowers it further (R47)."""
    sure = work.work_items([task(1, 5, 5)], [], [])
    guess = work.work_items([task(1, 6, 5)], [], [])  # 6 h = the default of an assignment
    assert plan_confidence(sure, {}) == 1
    assert plan_confidence(guess, {}) == 0.5
    assert plan_confidence(sure, {"task:1": 2.5}) == 0.5
    assert plan_confidence([], {}) is None


def test_order_of_input_and_time_of_planning():
    """Same input, same plan, in any order (R46); and planning tomorrow's part again changes
    nothing, so an automatic replan never shuffles a plan that still fits."""
    tasks = [task(1, 6, 5), task(2, 5, 7, 2, priority=Priority.high), task(3, 3, 9, 3)]
    books = [book(1, 60, 45, 90, days=8), book(2, 400, course=8)]
    first, _ = plan(tasks, books, spare_share=0.2)
    assert plan(tasks[::-1], books[::-1], spare_share=0.2)[0] == first

    todays = [s.model_copy(update={"id": n + 1}) for n, s in enumerate(first) if s.on_date == TODAY]
    items = work.work_items(tasks, books, todays)
    again, _ = replan_work(NOW, items, ALL_DAY, prefs(spare_share=0.2), [], todays, tz=TZ)

    def places(sessions):
        return [(s.on_date, s.start, s.end, work.session_key(s)) for s in sessions]

    assert places(again) == places(first)
