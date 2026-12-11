"""Lesson-hour exams (R28–R30), the learned order (R57), the week's load (D16): pure rules."""

from datetime import datetime, time, timedelta

import pytest

from src.models.schemas import (
    OrderPair,
    OrderSide,
    Priority,
    StarLabel,
    StudyPreferences,
    TaskType,
)
from src.planner import lesson_hours, order, scheduler, work
from src.planner.load import week_load
from tests.planner.test_rules import ALL_DAY, NOW, TODAY, TZ, prefs, task
from tests.planner.test_scheduler import slot

WEDNESDAY = TODAY + timedelta(days=2)


def klass(id: int, start: int, end: int, course: int = 1, **when):
    when = when or {"weekday": 2}
    return slot(id, 2, start, end, kind="class").model_copy(
        update={"course_id": course, "weekday": None, "on_date": None} | when
    )


def exam(hour: int, minute: int = 0, **changes):
    due = datetime.combine(WEDNESDAY, time(hour, minute), TZ)
    return task(1, 4, 1, type=TaskType.exam, deadline=due, **changes)


# --- R28 - R30 ---------------------------------------------------------------------------------


def test_an_exam_inside_a_class_is_placed_on_it():
    place = lesson_hours.lesson_hour(exam(14), [klass(7, 13, 15), klass(8, 16, 18)], TZ)
    assert (place.slot_id, place.on_date, place.start) == (7, WEDNESDAY, time(13))
    assert place.exact


def test_an_exam_without_an_hour_takes_the_first_class():
    """23:59 is what quick add writes when the student names no hour."""
    slots = [klass(8, 16, 18), klass(7, 13, 15), klass(9, 7, 9, course=2)]
    place = lesson_hours.lesson_hour(exam(23, 59), slots, TZ)
    assert place.slot_id == 7 and not place.exact


def test_no_class_no_place():
    """Another hour, another Course, another day, another kind of work, or taken off by hand."""
    slots = [klass(7, 13, 15)]
    assert lesson_hours.lesson_hour(exam(10), slots, TZ) is None
    assert lesson_hours.lesson_hour(exam(14, course=2), slots, TZ) is None
    assert lesson_hours.lesson_hour(exam(14), [klass(7, 13, 15, weekday=3)], TZ) is None
    assert lesson_hours.lesson_hour(exam(14, on_lesson_hour=False), slots, TZ) is None
    lab = exam(14).model_copy(update={"type": TaskType.lab})
    assert lesson_hours.lesson_hour(lab, slots, TZ) is None


def test_one_off_classes_and_the_moment_between_two():
    """A class on one date counts too; at the bell the next class is meant."""
    slots = [klass(7, 13, 15), klass(8, 15, 17, on_date=WEDNESDAY)]
    assert lesson_hours.lesson_hour(exam(15), slots, TZ).slot_id == 8


def test_study_ends_before_the_class_starts():
    """R29: the planning deadline is the start of the class."""
    slots = [*ALL_DAY, klass(17, 13, 15)]
    due = exam(14, 30)
    when = lesson_hours.study_deadline(due, slots, TZ)
    assert when == datetime.combine(WEDNESDAY, time(13), TZ)
    items = work.work_items([due.model_copy(update={"deadline": when, "est_hours": 14})], [], [])
    sessions, _ = scheduler.plan_work(NOW, items, slots, prefs(), [], tz=TZ)
    last = [s for s in sessions if s.on_date == WEDNESDAY]
    assert last and all(s.end <= time(13) for s in last)


# --- R57 ---------------------------------------------------------------------------------------


def side(course: int, kind: TaskType, priority=Priority.normal) -> OrderSide:
    return OrderSide(course_id=course, type=kind, priority=priority, hours_left=100)


def pairs(number: int, chosen: OrderSide, over: OrderSide, start: int = 0) -> list[OrderPair]:
    return [
        OrderPair(
            chosen=chosen,
            over=over,
            part_of_day="morning",
            created_at=NOW + timedelta(minutes=start + n),
        )
        for n in range(number)
    ]


LAB, READING = side(1, TaskType.lab), side(2, TaskType.self_study)


def test_nothing_is_learned_from_a_few_choices():
    assert order.preference(pairs(order.MIN_PAIRS - 1, LAB, READING)) is None


def test_labs_first_moves_the_lab_forward():
    """Two tasks with the same deadline: the one the student always picks first is planned first."""
    reading = task(1, 2, 6, 2, type=TaskType.assignment)
    lab = task(2, 2, 6, 3, type=TaskType.lab)
    items = work.work_items([reading, lab], [], [])

    def first(prefer) -> int:
        chosen = prefs(spare_share=0.2)
        found, _ = scheduler.plan_work(NOW, items, ALL_DAY, chosen, [], tz=TZ, prefer=prefer)
        return found[0].task_id

    assert first(None) == 1
    liked = order.preference(pairs(20, LAB, side(9, TaskType.assignment)))
    by_id = {i.task_id: i for i in items}
    assert order.PREF_MIN <= liked(by_id[1], 9) < 1 < liked(by_id[2], 9) <= order.PREF_MAX
    assert first(liked) == 2


def test_the_learned_order_never_costs_a_deadline():
    """Even the strongest habit gives way to the safety guard (R16)."""
    tasks = [task(1, 4, 1.2, 2), task(2, 8, 6, 1, type=TaskType.lab)]
    items = work.work_items(tasks, [], [])
    liked = order.preference(pairs(50, LAB, side(2, TaskType.assignment)))
    found, shortfalls = scheduler.plan_work(NOW, items, ALL_DAY, prefs(), [], tz=TZ, prefer=liked)
    assert shortfalls == {}
    assert not any(s.rules_broken for s in found)


def test_learning_does_not_depend_on_the_order_of_the_rows():
    mixed = pairs(12, LAB, READING) + pairs(4, READING, LAB, 60)
    assert order.learn(mixed) == order.learn(mixed[::-1])


@pytest.mark.parametrize(("first", "asked"), [(6, False), (7, True)])
def test_suggest_after_seven_of_ten(first: int, asked: bool):
    found = order.often_first(
        pairs(first, LAB, READING) + pairs(10 - first, READING, LAB, 60), course_id=1
    )
    assert (found == (first, 10)) is asked


def test_no_suggestion_when_priority_explains_it():
    """The Course goes first because it already is the more important one."""
    urgent = side(1, TaskType.lab, Priority.high)
    assert order.often_first(pairs(10, urgent, READING), course_id=1) is None
    assert order.often_first(pairs(9, LAB, READING), course_id=1) is None


# --- D16 ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("labels", "keep", "expected"),
    [
        (["low", "low"], 0.2, 0.85),
        (["low", "normal"], 0.9, 1),
        (["excellent", "excellent"], 0.95, 1.1),
        (["excellent", "excellent"], 0.8, 1),
        (["excellent", "excellent"], None, 1),
        ([], None, 1),
    ],
)
def test_week_load(labels, keep, expected):
    assert week_load([StarLabel(one) for one in labels], keep) == expected


def test_old_preferences_have_no_refused_rules():
    """The column is NULL in a local database made before v2.10."""
    assert StudyPreferences(user_id=1, refused_rules=None).refused_rules == []
