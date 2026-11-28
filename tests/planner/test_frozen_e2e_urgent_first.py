"""E2E-01: urgent work (lab tonight, exam tomorrow) must not be starved by a far assignment."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.models.schemas import FreeSlot, Priority, StudyPreferences, Task, TaskType
from src.planner.scheduler import build_plan

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 28, 20, 0, tzinfo=TZ)


def _task(i, hours, deadline, type_, priority=Priority.normal):
    return Task(
        id=i, user_id=1, course_id=i, title=f"T{i}", type=type_, deadline=deadline,
        est_hours=hours, priority=priority, created_at=NOW,
    )


def _plan(slot_end=23):
    tasks = [
        _task(1, 1, NOW + timedelta(hours=1), TaskType.lab),
        _task(2, 5, NOW + timedelta(hours=20), TaskType.exam, Priority.high),
        _task(3, 6, NOW + timedelta(days=13), TaskType.assignment),
    ]
    slots = [
        FreeSlot(id=d + 1, user_id=1, kind="free", weekday=d, start=time(7), end=time(slot_end))
        for d in range(7)
    ]
    return build_plan(NOW, tasks, slots, StudyPreferences(user_id=1), [], tz=TZ)


def _minutes(sessions, tid):
    return sum(
        (s.end.hour * 60 + s.end.minute) - (s.start.hour * 60 + s.start.minute)
        for s in sessions
        if s.task_id == tid
    )


def test_urgent_tasks_get_earliest_free_time():
    sessions, shortfalls = _plan()
    assert _minutes(sessions, 1) == 60
    assert _minutes(sessions, 2) == 300
    assert not shortfalls
    first_assignment = min(
        (s.on_date, s.start) for s in sessions if s.task_id == 3
    )
    last_exam = max((s.on_date, s.end) for s in sessions if s.task_id == 2)
    assert last_exam[0] < first_assignment[0] or last_exam[1] <= first_assignment[1]
