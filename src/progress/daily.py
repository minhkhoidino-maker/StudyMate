"""Daily and Weekly panels, habit profile, asset status and the low-day reminder (A18, v2 WP12).

Counts are exact sums over the learning events of a local day (APP_TIMEZONE); hours come from A22,
stars, labels and the streak from A15 / A04. Spec: docs/v2/04 Algorithms/A18 Progress
aggregation.md, D16 (feedback loop).
"""

from datetime import UTC, date, datetime, time, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.core import jobs
from src.core.config import get_settings
from src.db import utcnow
from src.models.schemas import (
    DailyItem,
    DailyProgress,
    HabitProfile,
    NotificationType,
    SessionStatus,
    StarDay,
    StarLabel,
    WeeklyProgress,
)
from src.models.tables import (
    AnswerLogRow,
    AssetRow,
    AttemptRow,
    BookRow,
    CourseRow,
    StudySessionRow,
    StudyTimeEventRow,
    TaskRow,
    UserRow,
)
from src.progress import mastery, stars, study_time

HABIT_DAYS = 28  # habit window
REVIEW_GAP_DAYS = 14  # a scheduled asset not studied for this long needs review
LOW_DAY_HOUR = 20  # the low-day reminder comes after 20:00 (D16)
MARKED = (SessionStatus.done.value, SessionStatus.partial.value, SessionStatus.missed.value)


def _zone() -> ZoneInfo:
    return ZoneInfo(get_settings().APP_TIMEZONE)


def _today() -> date:
    return utcnow().astimezone(_zone()).date()


def _bounds(first: date, last: date) -> tuple[datetime, datetime]:
    """Local midnight of `first` to the midnight after `last`, in UTC."""
    start = datetime.combine(first, time(0), _zone())
    end = datetime.combine(last + timedelta(days=1), time(0), _zone())
    return start.astimezone(UTC), end.astimezone(UTC)


def _local_day(moment: datetime) -> date:
    aware = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    return aware.astimezone(_zone()).date()


def _per_day(moments: list[datetime]) -> dict[date, int]:
    found: dict[date, int] = {}
    for moment in moments:
        day = _local_day(moment)
        found[day] = found.get(day, 0) + 1
    return found


def _missions(db: Session, user: UserRow, first: date, last: date) -> list[StudySessionRow]:
    """The missions of the current plan in those days."""
    from src.planner.service import current_plan_row  # the planner imports progress

    plan = current_plan_row(db, user)
    if plan is None:
        return []
    return list(
        db.scalars(
            select(StudySessionRow)
            .where(
                StudySessionRow.plan_id == plan.id,
                StudySessionRow.on_date >= first,
                StudySessionRow.on_date <= last,
            )
            .order_by(StudySessionRow.on_date, StudySessionRow.start, StudySessionRow.id)
        )
    )


def _title(db: Session, row: StudySessionRow) -> str:
    for kind, ref in ((TaskRow, row.task_id), (AssetRow, row.asset_id), (BookRow, row.book_id)):
        if ref is not None and (found := db.get(kind, ref)) is not None:
            return found.title
    return ""


def _counts(db: Session, user: UserRow, first: date, last: date) -> dict[str, dict[date, int]]:
    """Answers, finished tests and assets made per local day."""
    start, end = _bounds(first, last)
    answers = db.scalars(
        select(AnswerLogRow.created_at).where(
            AnswerLogRow.user_id == user.id,
            AnswerLogRow.created_at >= start,
            AnswerLogRow.created_at < end,
        )
    ).all()
    tests = db.scalars(
        select(AttemptRow.submitted_at).where(
            AttemptRow.user_id == user.id,
            AttemptRow.submitted_at >= start,
            AttemptRow.submitted_at < end,
        )
    ).all()
    assets = db.scalars(
        select(AssetRow.created_at).where(
            AssetRow.user_id == user.id,
            AssetRow.deleted_at.is_(None),
            AssetRow.created_at >= start,
            AssetRow.created_at < end,
        )
    ).all()
    return {"questions": _per_day(answers), "tests": _per_day(tests), "assets": _per_day(assets)}


def _star_days(db: Session, user: UserRow, first: date, last: date) -> tuple[dict, int]:
    """StarDay per day (every week that touches the range) and today's streak."""
    found: dict[date, StarDay] = {}
    monday = first - timedelta(days=first.weekday())
    streak = 0
    while monday <= last:
        week = stars.progress(db, user, monday)
        found |= {one.on_date: one for one in week.days}
        streak = week.streak
        monday += timedelta(weeks=1)
    return found, streak


def _days(db: Session, user: UserRow, first: date, last: date) -> list[DailyProgress]:
    minutes = {one.on_date: one for one in study_time.days(db, user, first, last)}
    counts = _counts(db, user, first, last)
    star_days, streak = _star_days(db, user, first, last)
    missions: dict[date, list[StudySessionRow]] = {}
    for row in _missions(db, user, first, last):
        missions.setdefault(row.on_date, []).append(row)
    result = []
    for n in range((last - first).days + 1):
        day = first + timedelta(days=n)
        star = star_days[day]
        rows = missions.get(day, [])
        items = [
            DailyItem(
                kind="mission",
                id=row.id,
                title=_title(db, row),
                done=row.status in (SessionStatus.done.value, SessionStatus.partial.value),
            )
            for row in rows
        ]
        result.append(
            DailyProgress(
                on_date=day,
                minutes=minutes[day].minutes,
                minutes_confidence=minutes[day].confidence,
                stars=star.stars,
                label=star.label,
                rest_day=star.rest_day,
                streak=streak,
                questions=counts["questions"].get(day, 0),
                tests_done=counts["tests"].get(day, 0),
                assets_made=counts["assets"].get(day, 0),
                done=[item for item in items if item.done],
                left=[
                    item
                    for item, row in zip(items, rows, strict=True)
                    if row.status == SessionStatus.planned.value
                ],
            )
        )
    return result


def daily(db: Session, user: UserRow, day: date | None = None) -> DailyProgress:
    """The Daily panel of one local day, today by default (A18 step 1–3)."""
    day = day or _today()
    return _days(db, user, day, day)[0]


def _keep_rate(rows: list[StudySessionRow]) -> float | None:
    """Share of the marked missions done as planned."""
    marked = [row for row in rows if row.status in MARKED]
    if not marked:
        return None
    planned = [
        row
        for row in marked
        if row.status == SessionStatus.done.value and row.actual_minutes in (None, _length(row))
    ]
    return round(len(planned) / len(marked), 3)


def _length(row: StudySessionRow) -> int:
    return (row.end.hour * 60 + row.end.minute) - (row.start.hour * 60 + row.start.minute)


def weekly(db: Session, user: UserRow, start: date | None = None) -> WeeklyProgress:
    """The Weekly view: the 7 dailies summed, the week's label, the change against the week
    before, the 3 weakest topics, Books flagged for review and the plan keep rate (A18 step 4)."""
    monday = start or _today()
    monday -= timedelta(days=monday.weekday())
    sunday = monday + timedelta(days=6)
    days = _days(db, user, monday, sunday)
    week = stars.progress(db, user, monday)
    before = study_time.days(db, user, monday - timedelta(weeks=1), monday - timedelta(days=1))
    minutes_before = sum(one.minutes for one in before)
    stars_before = stars.progress(db, user, monday - timedelta(weeks=1)).week_stars
    had_before = minutes_before > 0 or stars_before > 0
    rows = _missions(db, user, monday, sunday)
    done_tasks = {
        row.task_id
        for row in rows
        if row.task_id is not None and row.status == SessionStatus.done.value
    }
    tasks_done = 0
    if done_tasks:
        tasks_done = db.scalar(
            select(func.count())
            .select_from(TaskRow)
            .where(TaskRow.id.in_(done_tasks), TaskRow.status == "done")
        )
    minutes = round(sum(one.minutes for one in days), 1)
    return WeeklyProgress(
        start=monday,
        days=days,
        minutes=minutes,
        stars=week.week_stars,
        label=week.week_label,
        questions=sum(one.questions for one in days),
        tests_done=sum(one.tests_done for one in days),
        assets_made=sum(one.assets_made for one in days),
        tasks_done=tasks_done or 0,
        minutes_change=round(minutes - minutes_before, 1) if had_before else None,
        stars_change=round(week.week_stars - stars_before, 1) if had_before else None,
        weak_topics=mastery.weak_topics(db, user)[:3],
        flagged_book_ids=flagged_books(db, user),
        keep_rate=_keep_rate([row for row in rows if row.on_date <= _today()]),
    )


def flagged_books(db: Session, user: UserRow) -> list[int]:
    """Books with at least one asset that needs review."""
    return sorted(
        set(
            db.scalars(
                select(AssetRow.book_id).where(
                    AssetRow.user_id == user.id,
                    AssetRow.deleted_at.is_(None),
                    AssetRow.needs_review.is_(True),
                )
            )
        )
    )


def habits(db: Session, user: UserRow) -> HabitProfile:
    """When and how long the student usually studies, and how often a mission goes as planned,
    over the last 28 days (A18 step 5). Confidence = days with data / 28."""
    today = _today()
    first = today - timedelta(days=HABIT_DAYS)
    events = db.scalars(
        select(StudyTimeEventRow).where(
            StudyTimeEventRow.user_id == user.id,
            StudyTimeEventRow.on_date >= first,
            StudyTimeEventRow.on_date < today,
        )
    ).all()
    rows = [row for row in _missions(db, user, first, today - timedelta(days=1))]
    days = {event.on_date for event in events}
    if not events:
        return HabitProfile(keep_rate=_keep_rate(rows))

    def minute(moment: datetime) -> int:
        local = (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).astimezone(_zone())
        return local.hour * 60 + local.minute

    first_starts, last_ends = {}, {}
    for event in events:
        start, end = minute(event.started_at), minute(event.ended_at)
        first_starts[event.on_date] = min(first_starts.get(event.on_date, start), start)
        last_ends[event.on_date] = max(last_ends.get(event.on_date, end), end)

    def clock(value: float) -> time:
        whole = int(round(value)) % (24 * 60)
        return time(whole // 60, whole % 60)

    return HabitProfile(
        usual_start=clock(median(first_starts.values())),
        usual_end=clock(median(last_ends.values())),
        session_minutes=round(sum(event.minutes for event in events) / len(events), 1),
        keep_rate=_keep_rate(rows),
        study_days=len(days),
        confidence=round(min(1.0, len(days) / HABIT_DAYS), 3),
    )


# --- Feedback loop (D16) -----------------------------------------------------------------------


def refresh_asset_status(db: Session, user: UserRow, now: datetime | None = None) -> int:
    """Set `needs_review` on the student's assets: weak in A08, or a scheduled asset not studied
    for REVIEW_GAP_DAYS; it clears when neither holds any more (a review studies it again).
    Returns how many flags changed. Does not commit."""
    now = now or utcnow()
    weak = {topic.asset_id for topic in mastery.weak_topics(db, user)}
    gap = now - timedelta(days=REVIEW_GAP_DAYS)
    rows = db.execute(
        select(AssetRow, BookRow.schedule)
        .join(BookRow, BookRow.id == AssetRow.book_id)
        .join(CourseRow, CourseRow.id == BookRow.course_id)
        .where(
            AssetRow.user_id == user.id,
            AssetRow.deleted_at.is_(None),
            BookRow.deleted_at.is_(None),
            CourseRow.archived.is_(False),
        )
    ).all()
    changed = 0
    for asset, book_scheduled in rows:
        seen = asset.last_studied_at or asset.created_at
        seen = seen if seen.tzinfo else seen.replace(tzinfo=UTC)
        stale = (book_scheduled or asset.schedule) and not asset.done and seen < gap
        flag = asset.id in weak or bool(stale)
        if asset.needs_review != flag:
            asset.needs_review = flag
            changed += 1
    return changed


@jobs.register("a18_asset_status", every=timedelta(hours=6))
def asset_status_job(db: Session, user: UserRow, now: datetime) -> None:
    """Keep the needs-review flags fresh; the planner turns them into review missions (R39)."""
    from src.models.schemas import PlanReason
    from src.planner.service import replan  # the planner imports progress

    if refresh_asset_status(db, user, now):
        db.commit()
        replan(db, user, PlanReason.book_changed)


LOW_DAY_TEXT = {
    "en": "Today is a quiet day so far. A short session now keeps your week on track.",
    "vi": "Hôm nay bạn học còn ít. Một buổi ngắn bây giờ giúp tuần này đúng hướng.",
}


@jobs.register("a18_low_day", every=timedelta(minutes=30))
def low_day_job(db: Session, user: UserRow, now: datetime) -> None:
    """One reminder after 20:00 on a low day that is not a rest day (D16). A student without any
    star yet is new, not lazy, and gets none."""
    from src.notifications.service import _add  # notifications import the planner

    local = (now if now.tzinfo else now.replace(tzinfo=UTC)).astimezone(_zone())
    if local.hour < LOW_DAY_HOUR:
        return
    week = stars.progress(db, user, local.date())
    today = week.today
    if today.rest_day or today.label != StarLabel.low or week.total <= 0:
        return
    text = LOW_DAY_TEXT.get(user.language, LOW_DAY_TEXT["en"])
    _add(db, user, NotificationType.low_day, text, "/today", f"low_day:{local.date()}")
    db.commit()
