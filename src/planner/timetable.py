"""Import the class timetable: class slots in the free-time grid and the Courses they name (D18,
v2 WP12).

A row is weekday, start, end, Course ("CSC10014 Computational Thinking", a code or a name) and
an optional room. An active Course with the same code (or name), case and spaces ignored, is
reused; archived Courses are never touched. Free time under a class is cut out, rows already in
the grid are skipped, and a locked mission that a class would cover stops the import with 409
MOVE_REJECTED, like the free-slot endpoints.
"""

import csv
import io
import re
from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.errors import AppError
from src.models.schemas import (
    Course,
    FreeSlot,
    FreeSlotCreate,
    PlanReason,
    SlotKind,
    TimetableImport,
    TimetableImportResult,
    TimetableRow,
)
from src.models.tables import CourseRow, FreeSlotRow, UserRow
from src.planner import quick_add
from src.planner.scheduler import GRID_MIN
from src.retrieval.search import _fold

_CODE = re.compile(r"^[A-Za-z]{2,}[\w.\-]*\d[\w.\-]*$")  # CSC10014, MTH00003, IT-001
_SEPARATOR = re.compile(r"\s*[-–:|]\s*")
_HEADER = ("weekday", "thu", "thứ", "day", "ngày")
DEFAULT_CREDITS = 3
_DIGIT_DAYS = {str(n): n for n in range(7)}  # 0 = Monday, as in the API


def _key(text: str) -> str:
    """Code or name for comparing: folded, no spaces."""
    return re.sub(r"\s+", "", _fold(text))


def split_course(text: str) -> tuple[str, str]:
    """("CSC10014", "Computational Thinking") from "CSC10014 - Computational Thinking"; a text
    without a code gets a code made of its initials."""
    text = " ".join(text.split())
    first, _, rest = text.partition(" ")
    if _CODE.match(first):
        name = _SEPARATOR.sub("", rest, count=1) if rest[:2].strip() in "-–:|" else rest
        return first[:20], (name.strip() or first)[:120]
    initials = "".join(word[0] for word in re.findall(r"\w+", text)).upper()
    return (initials or text)[:20], text[:120]


def _weekday(value: str) -> int | None:
    low = value.strip().lower()
    if low in _DIGIT_DAYS:
        return _DIGIT_DAYS[low]
    for pattern, day in quick_add.WEEKDAYS.items():
        if re.fullmatch(pattern, low):
            return day
    return None


def _time(value: str) -> time | None:
    m = re.fullmatch(r"\s*(\d{1,2})[:h.](\d{2})\s*", value) or re.fullmatch(
        r"\s*(\d{1,2})\s*", value
    )
    if not m:
        return None
    hour, minute = int(m[1]), int(m[2]) if m.lastindex and m.lastindex > 1 else 0
    return time(hour, minute) if hour <= 23 and minute <= 59 else None


def _bad(line: int, why: str) -> AppError:
    return AppError("VALIDATION_ERROR", f"Row {line}: {why}", 422, {"row": line})


def parse_csv(text: str) -> list[tuple[int, TimetableRow]]:
    """Rows of a CSV timetable with their line numbers: weekday, start, end, course, room. The
    weekday is 0–6 (0 = Monday) or a day name (Mon, Thứ 2, T2). A header line is skipped.
    A bad row raises 422 with its line number."""
    rows = []
    for line, cells in enumerate(csv.reader(io.StringIO(text.strip())), start=1):
        cells = [cell.strip() for cell in cells]
        if not any(cells):
            continue
        if line == 1 and cells[0].lower() in _HEADER:
            continue
        if len(cells) < 4:
            raise _bad(line, "needs weekday, start, end and course")
        weekday, start, end = _weekday(cells[0]), _time(cells[1]), _time(cells[2])
        if weekday is None:
            raise _bad(line, f"unknown weekday '{cells[0]}'")
        if start is None or end is None:
            raise _bad(line, "times look like 07:30")
        if end <= start:
            raise _bad(line, "end must be after start")
        if not cells[3]:
            raise _bad(line, "the course is empty")
        room = cells[4] if len(cells) > 4 else None
        rows.append(
            (
                line,
                TimetableRow(
                    weekday=weekday,
                    start=start,
                    end=end,
                    course=cells[3][:140],
                    room=(room or None) and room[:120],
                ),
            )
        )
    if not rows:
        raise _bad(1, "no class rows")
    return rows


def _overlap(a: tuple[int, time, time], b: tuple[int, time, time]) -> bool:
    return a[0] == b[0] and a[1] < b[2] and b[1] < a[2]


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _cut_free(db: Session, user: UserRow, row: TimetableRow) -> None:
    """Free time under a class is no longer free: the weekly free slots are cut around it."""
    free = db.scalars(
        select(FreeSlotRow).where(
            FreeSlotRow.user_id == user.id,
            FreeSlotRow.kind == SlotKind.free.value,
            FreeSlotRow.weekday == row.weekday,
            FreeSlotRow.start < row.end,
            FreeSlotRow.end > row.start,
        )
    ).all()
    for slot in free:
        pieces = [(slot.start, row.start), (row.end, slot.end)]
        db.delete(slot)
        for start, end in pieces:
            if _minutes(end) - _minutes(start) >= GRID_MIN:
                db.add(
                    FreeSlotRow(
                        user_id=user.id,
                        kind=SlotKind.free.value,
                        weekday=row.weekday,
                        start=start,
                        end=end,
                    )
                )


def _course(
    db: Session, user: UserRow, text: str, made: dict[str, CourseRow]
) -> tuple[CourseRow, bool]:
    """The active Course a row names, or a new one (True)."""
    code, name = split_course(text)
    active = db.scalars(
        select(CourseRow).where(CourseRow.user_id == user.id, CourseRow.archived.is_(False))
    ).all()
    wanted = {_key(code), _key(name), _key(text)}
    for course in active:
        if not course.unsorted and ({_key(course.code), _key(course.name)} & wanted):
            return course, False
    if _key(code) in made:
        return made[_key(code)], False
    course = CourseRow(user_id=user.id, code=code, name=name, credits=DEFAULT_CREDITS)
    db.add(course)
    db.flush()
    made[_key(code)] = course
    return course, True


def import_timetable(db: Session, user: UserRow, body: TimetableImport) -> TimetableImportResult:
    """Put the timetable's classes in the free-time grid and create the Courses they name (D18).
    Nothing is saved when a row is bad (422) or a locked mission is in the way (409)."""
    from src.planner.service import (  # the service imports this module's callers
        _push_sessions_for_blocking_slots,
        planner_slots,
        replan,
    )

    numbered = parse_csv(body.csv) if body.csv else list(enumerate(body.rows, start=1))
    seen: list[tuple[int, tuple[int, time, time]]] = []
    for line, row in numbered:
        span = (row.weekday, row.start, row.end)
        for other_line, other in seen:
            if _overlap(span, other):
                raise _bad(line, f"overlaps row {other_line}")
        seen.append((line, span))
    existing = db.scalars(
        select(FreeSlotRow).where(
            FreeSlotRow.user_id == user.id,
            FreeSlotRow.kind == SlotKind.class_time.value,
            FreeSlotRow.weekday.is_not(None),
        )
    ).all()
    made: dict[str, CourseRow] = {}
    created, reused, new_rows, skipped = [], {}, [], 0
    for line, row in numbered:
        course, is_new = _course(db, user, row.course, made)
        if is_new:
            created.append(course)
        else:
            reused.setdefault(course.id, course)
        same = [
            slot
            for slot in existing
            if slot.weekday == row.weekday and slot.start == row.start and slot.end == row.end
        ]
        if any(slot.course_id in (course.id, None) for slot in same):
            for slot in same:  # the same class: fill in what was missing
                slot.course_id = slot.course_id or course.id
                slot.label = slot.label or row.room
            skipped += 1
            continue
        span = (row.weekday, row.start, row.end)
        clash = any(_overlap((s.weekday, s.start, s.end), span) for s in existing)
        if clash:
            raise _bad(line, "overlaps a class already in your timetable")
        slot = FreeSlotCreate(
            kind=SlotKind.class_time,
            weekday=row.weekday,
            start=row.start,
            end=row.end,
            course_id=course.id,
            label=row.room,
        )
        _cut_free(db, user, row)
        new = FreeSlotRow(
            user_id=user.id,
            kind=slot.kind.value,
            weekday=slot.weekday,
            start=slot.start,
            end=slot.end,
            course_id=slot.course_id,
            label=slot.label,
        )
        db.add(new)
        new_rows.append(new)
    db.flush()
    if new_rows:
        blocking = [FreeSlot.model_validate(row) for row in new_rows]
        _push_sessions_for_blocking_slots(db, user, blocking, planner_slots(db, user))
    db.commit()
    if new_rows or created:
        replan(db, user, PlanReason.free_time_changed)
    return TimetableImportResult(
        slots=[FreeSlot.model_validate(row) for row in new_rows],
        created_courses=[Course.model_validate(row) for row in created],
        reused_courses=[Course.model_validate(row) for row in reused.values()],
        skipped=skipped,
    )
