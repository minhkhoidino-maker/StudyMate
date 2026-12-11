"""Exams on a lesson hour (A05, R28–R30). Pure functions only.

An exam is placed on the class of its Course that its deadline falls in. Nothing is stored: the
place follows from the deadline and the class slots, so it is always up to date. To move an exam the
student gives it another deadline; `Task.on_lesson_hour = False` takes it off."""

from datetime import date, datetime, time, tzinfo

from src.models.schemas import FreeSlot, LessonHour, SlotKind, Task, TaskType

LESSON_HOUR_TYPES = (TaskType.exam,)  # R30: more types can be added later
NO_TIME = time(23, 59)  # what quick add writes when the student names no hour


def lesson_hour(task: Task, slots: list[FreeSlot], tz: tzinfo) -> LessonHour | None:
    """The class a task takes place in, or None (R28). Without an hour in the deadline it is the
    day's first class of the Course."""
    if task.type not in LESSON_HOUR_TYPES or not task.on_lesson_hour:
        return None
    due = task.deadline.astimezone(tz)
    day, at = due.date(), due.time().replace(second=0, microsecond=0)
    classes = sorted(
        (
            slot
            for slot in slots
            if slot.kind == SlotKind.class_time
            and slot.course_id == task.course_id
            and (slot.on_date == day if slot.on_date else slot.weekday == day.weekday())
        ),
        key=lambda slot: (slot.start, slot.id),
    )
    inside = [slot for slot in classes if slot.start <= at <= slot.end]
    if inside:
        slot = inside[-1]  # an exam at the moment one class ends and the next begins: the next
    elif at == NO_TIME and classes:
        slot = classes[0]
    else:
        return None
    return LessonHour(
        task_id=task.id,
        course_id=task.course_id,
        title=task.title,
        type=task.type,
        slot_id=slot.id,
        label=slot.label,
        on_date=day,
        start=slot.start,
        end=slot.end,
        exact=bool(inside),
    )


def study_deadline(task: Task, slots: list[FreeSlot], tz: tzinfo) -> datetime:
    """When studying for the task has to be over: the start of the exam's class (R29), else the
    deadline."""
    place = lesson_hour(task, slots, tz)
    return datetime.combine(place.on_date, place.start, tz) if place else task.deadline


def lesson_hours(
    tasks: list[Task], slots: list[FreeSlot], start: date, end: date, tz: tzinfo
) -> list[LessonHour]:
    """The exams on lesson hours between two days, in time order (R28)."""
    near = [task for task in tasks if start <= task.deadline.astimezone(tz).date() <= end]
    places = [place for task in near if (place := lesson_hour(task, slots, tz))]
    return sorted(places, key=lambda p: (p.on_date, p.start, p.task_id))
