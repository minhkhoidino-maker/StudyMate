"""Urgency is computed by code from the planner, never by the AI (framework section 4)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from src.models.schemas import (
    EffortEstimate,
    Priority,
    RiskLevel,
    StudyPreferences,
    Task,
    TaskStatus,
    TaskType,
    UrgencyLevel,
    UrgencySource,
    UrgencyWindow,
)
from src.orchestrator.protocols import (
    FAR_MAX_DAYS,
    LAST_HOURS,
    NEAR_HOURS,
    RED_NEAR_HOURS,
    compute_urgency,
    linked_task,
    stated_deadline,
    urgency_line,
)
from src.planner import scheduler

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 28, 9, 0, tzinfo=TZ)
SLOTS = scheduler.with_default_free([], 1)  # every day 06:00-23:59 free
PREFS = StudyPreferences(user_id=1)


def task(
    tid: int,
    title: str,
    hours: float,
    est: float = 3,
    priority: Priority = Priority.normal,
    optional: bool = False,
    course: int = 1,
    status: TaskStatus = TaskStatus.todo,
) -> Task:
    return Task(
        id=tid,
        user_id=1,
        course_id=course,
        title=title,
        type=TaskType.lab,
        deadline=NOW + timedelta(hours=hours),
        est_hours=est,
        priority=priority,
        optional=optional,
        status=status,
        created_at=NOW - timedelta(days=3),
    )


def urgency(text: str, *tasks: Task, **kw):
    return compute_urgency(text, NOW, list(tasks), SLOTS, PREFS, tz=TZ, **kw)


def test_the_constants_are_the_lead_approved_ones() -> None:
    assert (NEAR_HOURS, LAST_HOURS, RED_NEAR_HOURS, FAR_MAX_DAYS) == (36, 3, 72, 14)


def test_no_task_and_no_deadline_words_is_none() -> None:
    u = urgency("con trỏ là gì?", task(1, "OOP Lab 3", 30))
    assert u.level == UrgencyLevel.none and u.source == UrgencySource.none


def test_a_task_due_in_two_hours_is_near_hours() -> None:
    u = urgency("lab 3 khó quá", task(1, "OOP Lab 3", 2))
    assert (u.level, u.window, u.source, u.task_id) == (
        UrgencyLevel.near,
        UrgencyWindow.hours,
        UrgencySource.task,
        1,
    )
    assert u.minutes_available is not None and u.minutes_available <= 90


def test_tomorrow_is_near_day() -> None:
    u = urgency("ôn lab 3", task(1, "OOP Lab 3", 30))
    assert (u.level, u.window) == (UrgencyLevel.near, UrgencyWindow.day)


def test_due_by_the_end_of_tomorrow_is_near_even_after_36_hours() -> None:
    due = task(1, "OOP Lab 3", 38)  # tomorrow 23:00, 38 h after 09:00 today
    assert urgency("lab 3", due).level == UrgencyLevel.near


def test_an_impossible_deadline_within_three_days_is_near() -> None:
    u = urgency("ôn lab 3", task(1, "OOP Lab 3", 60, est=40))
    assert u.risk == RiskLevel.red and u.level == UrgencyLevel.near


def test_a_feasible_deadline_in_a_few_days_is_far() -> None:
    assert urgency("ôn lab 3", task(1, "OOP Lab 3", 60, est=2)).level == UrgencyLevel.far
    assert urgency("ôn lab 3", task(1, "OOP Lab 3", 24 * 6)).level == UrgencyLevel.far


def test_low_priority_optional_or_beyond_the_horizon_is_none() -> None:
    assert urgency("lab 3", task(1, "OOP Lab 3", 100, priority=Priority.low)).level == "none"
    assert urgency("lab 3", task(1, "OOP Lab 3", 100, optional=True)).level == "none"
    assert urgency("lab 3", task(1, "OOP Lab 3", 24 * 20)).level == UrgencyLevel.none


def test_done_or_past_tasks_are_ignored() -> None:
    assert urgency("lab 3", task(1, "OOP Lab 3", 2, status=TaskStatus.done)).level == "none"
    assert urgency("lab 3", task(1, "OOP Lab 3", -1)).level == UrgencyLevel.none


def test_a_stated_deadline_counts_without_a_task() -> None:
    assert stated_deadline("mai 8h thi giữa kỳ", NOW) is not None
    assert stated_deadline("con trỏ là gì", NOW) is None
    u = urgency("mai 8h thi giữa kỳ, ôn giúp mình")
    assert u.source == UrgencySource.stated and u.level == UrgencyLevel.near
    assert u.hours_left is None and u.risk is None


def test_an_ai_effort_estimate_is_an_input_only_with_enough_confidence() -> None:
    sure = urgency("mai 8h thi giữa kỳ", effort=EffortEstimate(minutes=600, confidence=0.8))
    assert sure.hours_left == 10 and sure.effort_from_ai and sure.risk is not None
    unsure = urgency("mai 8h thi giữa kỳ", effort=EffortEstimate(minutes=600, confidence=0.3))
    assert unsure.hours_left is None and not unsure.effort_from_ai


def test_which_task_is_linked() -> None:
    a, b = task(1, "OOP Lab 3", 30), task(2, "DSA Quiz 2", 50, course=2)
    assert linked_task("ôn lab 3 nhé", [a, b], NOW) == a
    assert linked_task("học bài", [a, b], NOW, page_context="task:2") == b
    assert linked_task("học file này", [a, b], NOW, attached_course_ids=[2]) == b
    twins = [task(1, "Lab 3 OOP", 30), task(3, "Lab 3 Mạng", 40)]
    assert linked_task("lab 3", twins, NOW) is None  # never a guess


def test_the_urgency_line_for_the_prompt() -> None:
    u = urgency("lab 3", task(1, "OOP Lab 3", 2))
    line = urgency_line(u, "OOP Lab 3")
    assert line.startswith("Urgency (from code): near, hours,") and 'task "OOP Lab 3"' in line
    assert urgency_line(urgency("hi")) == "Urgency (from code): none"
