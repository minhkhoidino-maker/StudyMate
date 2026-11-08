import random
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.models.schemas import (
    FreeSlot,
    Priority,
    RestInterval,
    SessionStatus,
    StudyPreferences,
    StudySession,
    Task,
    TaskType,
)
from src.planner.scheduler import (
    AUTO_REST_INTERVALS,
    CLASS_BUFFER_MIN,
    build_plan,
    check_move,
)

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 2, 8, 0, tzinfo=TZ)  # a Monday, 08:00 local
PREFS = StudyPreferences(user_id=1)  # session 60 min, max 4 h/day, break 10, exam buffer 1 day


def task(id, hours, days, type=TaskType.assignment, priority=Priority.normal, optional=False):
    return Task(
        id=id,
        user_id=1,
        course_id=1,
        title=f"T{id}",
        type=type,
        deadline=NOW + timedelta(days=days),
        est_hours=hours,
        priority=priority,
        optional=optional,
        created_at=NOW,
    )


def slot(id, weekday, start, end, kind="free"):
    return FreeSlot(id=id, user_id=1, kind=kind, weekday=weekday, start=time(start), end=time(end))


SLOTS = [slot(i + 1, d, 18, 22) for i, d in enumerate(range(7))] + [slot(20, 2, 19, 20, "class")]
TASKS = [task(1, 6, 3), task(2, 4, 5, TaskType.lab, Priority.high), task(3, 10, 8, TaskType.exam)]


def plan(tasks=TASKS, slots=SLOTS, prefs=PREFS, fixed=()):
    return build_plan(NOW, list(tasks), list(slots), prefs, list(fixed), tz=TZ)


def minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def test_no_overlaps():
    sessions, _ = plan()
    grouped = {}
    for s in sessions:
        if s.on_date not in grouped:
            grouped[s.on_date] = []
        grouped[s.on_date].append(s)
    for sessions_in_date in grouped.values():
        for i in range(len(sessions_in_date) - 1):
            current = sessions_in_date[i]
            next_session = sessions_in_date[i + 1]
            assert current.end <= next_session.start, "Overlapping sessions on the same date"


def test_sessions_inside_free_time_not_class():
    sessions, _ = plan()
    for s in sessions:
        if s.on_date.weekday() == 2:
            assert not (s.start < time(20) and s.end > time(19)), (
                "Session overlaps with class time on Wednesday"
            )
        assert s.start >= time(18) and s.end <= time(22), "Session outside of 18:00-22:00"


def test_sessions_end_before_deadline():
    sessions, _ = plan()
    for s in sessions:
        task = next(t for t in TASKS if t.id == s.task_id)
        session_end = datetime.combine(s.on_date, s.end, tzinfo=TZ)
        assert session_end <= task.deadline, "Session ends after task deadline"


def test_length_and_grid():
    sessions, _ = plan()
    for s in sessions:
        start_min = minutes(s.start)
        end_min = minutes(s.end)
        duration = end_min - start_min
        assert 30 <= duration <= 120, "Session duration not between 30 and 120 minutes"
        assert start_min % 15 == 0 and end_min % 15 == 0, (
            "Session start or end not on 15-minute grid"
        )


def test_daily_cap():
    prefs = StudyPreferences(user_id=1, max_hours_per_day=1.5)
    sessions, _ = plan(prefs=prefs)
    grouped = {}
    for s in sessions:
        if s.on_date not in grouped:
            grouped[s.on_date] = 0
        grouped[s.on_date] += minutes(s.end) - minutes(s.start)
    for total_minutes in grouped.values():
        assert total_minutes <= 90, "Daily session minutes exceed 90"


def test_fixed_sessions_unchanged():
    fixed = [
        StudySession(
            id=99,
            plan_id=1,
            task_id=1,
            on_date=date(2026, 11, 2),
            start=time(18),
            end=time(19),
            status=SessionStatus.done,
        )
    ]
    sessions, _ = plan(fixed=fixed)
    found = next((s for s in sessions if s.id == 99), None)
    assert found == fixed[0], "Fixed session not preserved"
    for s in sessions:
        if s.on_date == date(2026, 11, 2) and s.start < time(19) and s.end > time(18):
            assert s.id == 99, "New session overlaps with fixed session"


def test_planned_plus_shortfall_equals_remaining():
    sessions, shortfalls = plan()
    for task in TASKS:
        planned_minutes = sum(
            minutes(s.end) - minutes(s.start)
            for s in sessions
            if s.task_id == task.id and s.id == 0
        )
        shortfall_minutes = shortfalls.get(task.id, 0) * 60
        assert round(planned_minutes + shortfall_minutes) == round(task.est_hours * 60), (
            "Planned + shortfall != remaining"
        )


def test_same_input_same_output():
    sessions1, shortfalls1 = plan()
    sessions2, shortfalls2 = plan()
    assert [s.model_dump() for s in sessions1] == [s.model_dump() for s in sessions2]
    assert shortfalls1 == shortfalls2, "Different shortfalls for same input"


def test_exam_buffer_day_kept_when_possible():
    tasks = [task(3, 2, 8, TaskType.exam)]
    sessions, _ = plan(tasks=tasks)
    for s in sessions:
        assert s.on_date != (NOW + timedelta(days=7)).date(), "Exam session scheduled on buffer day"


def test_input_order_does_not_matter():
    rng = random.Random(1)
    shuffled_tasks = list(TASKS)
    rng.shuffle(shuffled_tasks)
    shuffled_slots = list(SLOTS)
    rng.shuffle(shuffled_slots)
    sessions1, _ = plan()
    sessions2, _ = plan(tasks=shuffled_tasks, slots=shuffled_slots)
    assert [s.model_dump() for s in sessions1] == [s.model_dump() for s in sessions2]


def test_impossible_plan_reports_shortfall():
    tasks = [task(1, 30, 1)]
    sessions, shortfalls = plan(tasks=tasks)
    planned = sum(minutes(s.end) - minutes(s.start) for s in sessions)
    assert shortfalls[1] > 0
    assert planned + round(shortfalls[1] * 60) == 30 * 60


def test_no_sessions_during_auto_rest_hours():
    # Day-long free slots from 06:00 to 23:59
    all_day_slots = [slot(i + 1, d, 6, 23) for i, d in enumerate(range(7))]
    test_tasks = [task(1, 12, 4)]
    sessions, _ = plan(tasks=test_tasks, slots=all_day_slots)
    assert len(sessions) > 0
    for s in sessions:
        s_start, s_end = minutes(s.start), minutes(s.end)
        for r_start, r_end in AUTO_REST_INTERVALS:
            overlap = max(0, min(s_end, r_end) - max(s_start, r_start))
            assert overlap == 0, f"Session {s.start}-{s.end} overlaps rest window {r_start}-{r_end}"


def test_class_buffer_two_hours():
    # Tuesday has class from 09:00 to 11:00
    all_day_slots = [
        slot(1, 1, 6, 23),
        slot(2, 1, 9, 11, kind="class"),
    ]
    test_tasks = [task(1, 8, 3)]
    sessions, _ = plan(tasks=test_tasks, slots=all_day_slots)
    tuesday_sessions = [s for s in sessions if s.on_date.weekday() == 1]
    assert len(tuesday_sessions) > 0
    for s in tuesday_sessions:
        s_start, s_end = minutes(s.start), minutes(s.end)
        # Class 9:00-11:00 with 2h (120m) buffer: 07:00 (420) to 13:00 (780) is blocked.
        buf_start = 9 * 60 - CLASS_BUFFER_MIN  # 420 (07:00)
        buf_end = 11 * 60 + CLASS_BUFFER_MIN   # 780 (13:00)
        overlap = max(0, min(s_end, buf_end) - max(s_start, buf_start))
        assert overlap == 0, f"Session {s.start}-{s.end} overlaps buffer {buf_start}-{buf_end}"


def test_user_can_manually_move_into_rest_hours():
    # Free slot covers all unblocked day, class from 09:00 to 11:00
    slots = [
        slot(1, 1, 6, 23),
        slot(2, 1, 9, 11, kind="class"),
    ]
    t = task(1, 4, 3)
    # Moving into lunch rest hours (11:30 - 12:30) is permitted for the user!
    move_lunch = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=NOW.date() + timedelta(days=1),
        start=time(11, 30),
        end=time(12, 30),
        status=SessionStatus.planned,
    )
    assert check_move(move_lunch, t, slots, others=[]) is None

    # Moving directly overlapping the class time (09:00 - 11:00) is rejected
    move_on_class = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=NOW.date() + timedelta(days=1),
        start=time(9, 30),
        end=time(10, 30),
        status=SessionStatus.planned,
    )
    assert check_move(move_on_class, t, slots, others=[]) == "Outside your free time"


def test_preferred_start_and_end_applied():
    all_day_slots = [slot(i + 1, d, 6, 23) for i, d in enumerate(range(7))]
    prefs = StudyPreferences(
        user_id=1,
        preferred_start=time(8, 0),
        preferred_end=time(21, 0),
    )
    test_tasks = [task(1, 10, 3)]
    sessions, _ = plan(tasks=test_tasks, slots=all_day_slots, prefs=prefs)
    assert len(sessions) > 0
    for s in sessions:
        assert s.start >= time(8, 0), f"Session {s.start} starts before preferred_start 08:00"
        assert s.end <= time(21, 0), f"Session {s.end} ends after preferred_end 21:00"


def test_user_can_still_manually_move_outside_preferred_window():
    slots = [slot(1, 1, 6, 23)]
    t = task(1, 4, 3)
    # Moving to 07:00 - 08:00 is allowed by check_move (user agency)
    move_early = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=NOW.date() + timedelta(days=1),
        start=time(7, 0),
        end=time(8, 0),
        status=SessionStatus.planned,
    )
    assert check_move(move_early, t, slots, others=[]) is None


def test_custom_class_buffer_hours():
    # Slot with class from 14:00 to 16:00
    slots = [
        slot(1, 1, 8, 22),  # free Tuesday 08:00 - 22:00
        slot(2, 1, 14, 16, "class"),  # class Tuesday 14:00 - 16:00
    ]
    t = task(1, 2, 2)  # 2 hours needed

    # With 0h buffer, sessions can be placed right up against the class
    # (e.g. 13:00-14:00 or 16:00-17:00)
    prefs_0_buffer = StudyPreferences(user_id=1, class_buffer_hours=0.0)
    sessions_0, _ = plan(tasks=[t], slots=slots, prefs=prefs_0_buffer)
    assert len(sessions_0) > 0
    for s in sessions_0:
        # Should not overlap with class itself
        assert not (s.start < time(16, 0) and s.end > time(14, 0))

    # With default 2h buffer, 12:00 to 18:00 is blocked
    prefs_default = StudyPreferences(user_id=1, class_buffer_hours=2.0)
    sessions_default, _ = plan(tasks=[t], slots=slots, prefs=prefs_default)
    assert len(sessions_default) > 0
    for s in sessions_default:
        assert not (s.start < time(18, 0) and s.end > time(12, 0))


def test_custom_daily_rest_intervals():
    # Free slot covering 10:00 to 14:00
    slots = [slot(1, 1, 10, 14)]
    t = task(1, 2, 2)

    # By default, 11:00-13:00 is rest interval, leaving only 10:00-11:00 and 13:00-14:00 (1h each)
    # If custom rest interval is changed to 12:00-13:00 only:
    prefs_custom = StudyPreferences(
        user_id=1,
        daily_rest_intervals=[RestInterval(start=time(12, 0), end=time(13, 0))],
    )
    sessions, _ = plan(tasks=[t], slots=slots, prefs=prefs_custom)
    assert len(sessions) > 0
    for s in sessions:
        # None should overlap with custom rest 12:00 - 13:00
        assert not (s.start < time(13, 0) and s.end > time(12, 0))
    # With default rest (11-13), 11:00-12:00 is completely blocked.
    # With custom rest (12-13), a session can be scheduled between 11:00 and 12:00.
    has_during_11_to_12 = any(s.start >= time(11, 0) and s.end <= time(12, 0) for s in sessions)
    assert has_during_11_to_12
