"""Minutes really studied, never counted twice (A22, v2 WP12).

Signals: the focus timer (measured), missions marked done or partial (their planned length,
assumed), exams from start to submit (measured, at most 3 h). All intervals of a day are merged,
so a timer running during an exam counts once. Days are local days in APP_TIMEZONE.
Spec: docs/v2/04 Algorithms/A22 Study time counting.md.
"""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.errors import AppError
from src.models.schemas import (
    SessionStatus,
    StudyTimeCreate,
    StudyTimeDay,
    StudyTimeSource,
)
from src.models.tables import (
    AssetRow,
    AttemptRow,
    BookRow,
    ExamRow,
    StudySessionRow,
    StudyTimeEventRow,
    TaskRow,
    UserRow,
)

PARTIAL_SHARE = 0.5  # of the planned length, for a partial mission without minutes
SESSION_MAX_MIN = 180  # one exam or Quiz game session
IDLE_CUT_MIN = 10  # a gap without answers longer than this is cut out
MAX_DAYS = 62  # days in one GET /study-time
MEASURED = {StudyTimeSource.focus_timer.value, StudyTimeSource.exam.value}
MEASURED |= {StudyTimeSource.quiz_game.value}

Interval = tuple[datetime, datetime]
# (start, end, measured, course_id or 0) of one event
Event = tuple[datetime, datetime, bool, int]


def _zone() -> ZoneInfo:
    return ZoneInfo(get_settings().APP_TIMEZONE)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


# --- Pure parts --------------------------------------------------------------------------------


def session_intervals(
    start: datetime, end: datetime, answers: list[datetime] | None = None
) -> list[Interval]:
    """The studied parts of an exam or Quiz game session: gaps without an answer longer than
    IDLE_CUT_MIN are cut out (when answer times are known), and at most SESSION_MAX_MIN are kept
    (A22 step 3)."""
    if end <= start:
        return []
    points = [start, *sorted(t for t in answers or [] if start < t < end), end]
    idle = timedelta(minutes=IDLE_CUT_MIN)
    parts = [
        (a, b) for a, b in zip(points, points[1:], strict=False) if answers is None or b - a <= idle
    ]
    kept, left = [], timedelta(minutes=SESSION_MAX_MIN)
    for a, b in merge(parts):
        if left <= timedelta(0):
            break
        b = min(b, a + left)
        kept.append((a, b))
        left -= b - a
    return kept


def merge(intervals: list[Interval]) -> list[Interval]:
    """Overlapping or touching intervals become one."""
    out: list[Interval] = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def count(events: list[Event]) -> tuple[float, float, dict[int, float]]:
    """(minutes, measured minutes, minutes per Course) of a set of events, each minute once. A
    minute covered by a measured and an assumed event counts as measured, and for the Course of
    the event that started first (A22 step 4)."""
    cuts = sorted({t for a, b, _, _ in events for t in (a, b)})
    total = measured = 0.0
    by_course: dict[int, float] = {}
    for a, b in zip(cuts, cuts[1:], strict=False):
        cover = [e for e in events if e[0] <= a and b <= e[1]]
        if not cover:
            continue
        first = min(cover, key=lambda e: (not e[2], e[0]))
        minutes = (b - a).total_seconds() / 60
        total += minutes
        measured += minutes if first[2] else 0
        by_course[first[3]] = by_course.get(first[3], 0) + minutes
    return total, measured, by_course


# --- Writing events ----------------------------------------------------------------------------


def _local_date(moment: datetime) -> date:
    return _aware(moment).astimezone(_zone()).date()


def _add(
    db: Session,
    user: UserRow,
    source: StudyTimeSource,
    start: datetime,
    end: datetime,
    *,
    ref_id: int | None = None,
    book_id: int | None = None,
    asset_id: int | None = None,
    course_id: int | None = None,
) -> StudyTimeEventRow:
    end = min(end, start + timedelta(minutes=SESSION_MAX_MIN))
    row = StudyTimeEventRow(
        user_id=user.id,
        source=source.value,
        ref_id=ref_id,
        book_id=book_id,
        asset_id=asset_id,
        course_id=course_id,
        on_date=_local_date(start),
        started_at=start,
        ended_at=end,
        minutes=round((end - start).total_seconds() / 60, 2),
    )
    db.add(row)
    if asset_id is not None and (asset := db.get(AssetRow, asset_id)) is not None:
        if asset.last_studied_at is None or _aware(asset.last_studied_at) < end:
            asset.last_studied_at = end  # A18 asset status
    return row


def _where(db: Session, row: StudySessionRow) -> tuple[int | None, int | None]:
    """(book_id, course_id) of a mission."""
    task = db.get(TaskRow, row.task_id) if row.task_id is not None else None
    if task is not None:
        return row.book_id or task.book_id, task.course_id
    return row.book_id, _course_of_book(db, row.book_id)


def _course_of_book(db: Session, book_id: int | None) -> int | None:
    book = db.get(BookRow, book_id) if book_id is not None else None
    return book.course_id if book else None


def on_mission(db: Session, user: UserRow, row: StudySessionRow) -> None:
    """A mission was marked: done → its minutes, partial → the minutes told (half the planned
    length without them), missed or planned again → none. A focus-timer run for the mission
    already counts it (A22 step 2). Does not commit."""
    mine = (StudyTimeEventRow.user_id == user.id, StudyTimeEventRow.ref_id == row.id)
    db.execute(
        delete(StudyTimeEventRow).where(
            *mine, StudyTimeEventRow.source == StudyTimeSource.mission.value
        )
    )
    timed = select(StudyTimeEventRow.id).where(
        *mine, StudyTimeEventRow.source == StudyTimeSource.focus_timer.value
    )
    if row.status not in (SessionStatus.done.value, SessionStatus.partial.value):
        return
    if db.scalar(timed.limit(1)) is not None:
        return
    planned = (row.end.hour * 60 + row.end.minute) - (row.start.hour * 60 + row.start.minute)
    minutes = row.actual_minutes
    if minutes is None:
        minutes = planned if row.status == SessionStatus.done.value else planned * PARTIAL_SHARE
    if minutes <= 0:
        return
    start = datetime.combine(row.on_date, row.start, _zone())
    book_id, course_id = _where(db, row)
    _add(
        db,
        user,
        StudyTimeSource.mission,
        start,
        start + timedelta(minutes=minutes),
        ref_id=row.id,
        book_id=book_id,
        asset_id=row.asset_id,
        course_id=course_id,
    )


def record_timer(db: Session, user: UserRow, body: StudyTimeCreate) -> StudyTimeEventRow:
    """The focus timer stopped: its real minutes (A22 step 1). For a mission, they replace the
    mission's assumed minutes. Commits."""
    from src.books.assets import get_asset_for  # books import the planner
    from src.books.service import get_book_for

    book_id, asset_id, course_id = body.book_id, body.asset_id, None
    if body.session_id is not None:
        row = _owned_session(db, user, body.session_id)
        where = _where(db, row)
        book_id, course_id = book_id or where[0], where[1]
        asset_id = asset_id or row.asset_id
        db.execute(
            delete(StudyTimeEventRow).where(
                StudyTimeEventRow.user_id == user.id,
                StudyTimeEventRow.ref_id == row.id,
                StudyTimeEventRow.source == StudyTimeSource.mission.value,
            )
        )
    if asset_id is not None:
        book_id = book_id or get_asset_for(db, user, asset_id).book_id
    if book_id is not None:
        course_id = course_id or get_book_for(db, user, book_id).course_id
    event = _add(
        db,
        user,
        StudyTimeSource.focus_timer,
        body.started_at,
        body.ended_at,
        ref_id=body.session_id,
        book_id=book_id,
        asset_id=asset_id,
        course_id=course_id,
    )
    db.commit()
    return event


def _owned_session(db: Session, user: UserRow, session_id: int) -> StudySessionRow:
    from src.planner.service import _owned_session as owned  # the planner imports progress

    return owned(db, user, session_id)


def timer_started(db: Session, user: UserRow, session_id: int) -> None:
    """The timer started for a mission: starting it before missions planned earlier today is a
    "chose X over Y" choice too (R57). Commits."""
    from src.planner.service import _note_order

    row = _owned_session(db, user, session_id)
    if row.status == SessionStatus.planned.value:
        _note_order(db, user, row)
    db.commit()


def on_exam(db: Session, attempt: AttemptRow) -> None:
    """An exam was submitted: start to submit, at most 3 h (A22 step 3). The answers of an exam
    are saved together at the end, so no idle gap can be seen. Does not commit."""
    user = db.get(UserRow, attempt.user_id)
    if attempt.submitted_at is None or user is None:
        return
    exam = db.get(ExamRow, attempt.exam_id)
    book_ids = list((exam.source_book_ids if exam else None) or [])
    book_id = book_ids[0] if len(book_ids) == 1 else None
    course_id = (exam.course_id if exam else None) or _course_of_book(db, book_id)
    for start, end in session_intervals(_aware(attempt.started_at), _aware(attempt.submitted_at)):
        _add(
            db,
            user,
            StudyTimeSource.exam,
            start,
            end,
            ref_id=attempt.id,
            book_id=book_id,
            course_id=course_id,
        )


# --- Reading -----------------------------------------------------------------------------------


def _events(db: Session, user_id: int, start: date, end: date) -> list[StudyTimeEventRow]:
    return list(
        db.scalars(
            select(StudyTimeEventRow).where(
                StudyTimeEventRow.user_id == user_id,
                StudyTimeEventRow.on_date >= start,
                StudyTimeEventRow.on_date <= end,
            )
        )
    )


def days(db: Session, user: UserRow, start: date, end: date) -> list[StudyTimeDay]:
    """Minutes studied per local day from `start` to `end`, inclusive (A22)."""
    if end < start or (end - start).days >= MAX_DAYS:
        raise AppError("VALIDATION_ERROR", f"Ask for 1 to {MAX_DAYS} days", 422)
    by_day: dict[date, list[Event]] = {}
    for row in _events(db, user.id, start, end):
        by_day.setdefault(row.on_date, []).append(
            (
                _aware(row.started_at),
                _aware(row.ended_at),
                row.source in MEASURED,
                row.course_id or 0,
            )
        )
    result = []
    for n in range((end - start).days + 1):
        day = start + timedelta(days=n)
        total, measured, by_course = count(by_day.get(day, []))
        result.append(
            StudyTimeDay(
                on_date=day,
                minutes=round(total, 1),
                measured_minutes=round(measured, 1),
                confidence=round(measured / total, 3) if total else 0,
                by_course={k: round(v, 1) for k, v in by_course.items()},
            )
        )
    return result


def asset_minutes(db: Session, user_id: int) -> dict[int, float]:
    """Real minutes per asset, for A01's personal calibration (A22 → A01)."""
    found: dict[int, float] = {}
    rows = db.execute(
        select(StudyTimeEventRow.asset_id, StudyTimeEventRow.minutes).where(
            StudyTimeEventRow.user_id == user_id, StudyTimeEventRow.asset_id.is_not(None)
        )
    )
    for asset_id, minutes in rows:
        found[asset_id] = found.get(asset_id, 0) + minutes
    return found
