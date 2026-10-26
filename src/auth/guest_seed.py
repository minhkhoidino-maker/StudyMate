"""Sample data for guest accounts (ACC-11)."""

from datetime import time, timedelta

from sqlalchemy.orm import Session

from src.db import utcnow
from src.models.schemas import Priority, SlotKind, TaskType
from src.models.tables import CourseRow, FreeSlotRow, TaskRow, UserRow

# (code, name, credits, color)
COURSES = [
    ("CSC10014", "Computational Thinking", 4, "#4C6FFF"),
    ("MTH00003", "Calculus 1B", 3, "#16A34A"),
    ("CSC10002", "Programming Techniques", 4, "#EA580C"),
]

# (kind, weekday 0 = Monday, start hour, end hour)
SLOTS = [
    (SlotKind.class_time, 0, 7, 11),
    (SlotKind.class_time, 2, 13, 17),
    (SlotKind.class_time, 4, 7, 11),
    (SlotKind.free, 0, 19, 21),
    (SlotKind.free, 1, 18, 21),
    (SlotKind.free, 3, 19, 22),
    (SlotKind.free, 5, 8, 11),
    (SlotKind.free, 5, 14, 17),
    (SlotKind.free, 6, 9, 12),
]

# (course index, title, type, days from now, estimated hours, priority)
TASKS = [
    (0, "Week 4 problem set", TaskType.assignment, 3, 4, Priority.high),
    (0, "Midterm exam", TaskType.exam, 12, 8, Priority.high),
    (1, "Integration quiz", TaskType.quiz, 5, 2, Priority.normal),
    (1, "Review limits chapter", TaskType.self_study, 9, 3, Priority.low),
    (2, "Lab 3: pointers", TaskType.lab, 4, 3, Priority.normal),
    (2, "Project milestone 1", TaskType.assignment, 15, 10, Priority.high),
]


def seed_guest_data(db: Session, user: UserRow) -> None:
    """Fill a new guest account with sample courses, weekly slots and tasks (ACC-11)."""
    courses = [
        CourseRow(user_id=user.id, code=code, name=name, credits=credits, color=color)
        for code, name, credits, color in COURSES
    ]
    db.add_all(courses)
    db.flush()
    for kind, weekday, start, end in SLOTS:
        db.add(
            FreeSlotRow(
                user_id=user.id,
                kind=kind.value,
                weekday=weekday,
                start=time(start, 0),
                end=time(end, 0),
            )
        )
    now = utcnow()
    for index, title, task_type, days, hours, priority in TASKS:
        db.add(
            TaskRow(
                user_id=user.id,
                course_id=courses[index].id,
                title=title,
                type=task_type.value,
                deadline=now + timedelta(days=days, hours=6),
                est_hours=hours,
                priority=priority.value,
            )
        )
    db.flush()
