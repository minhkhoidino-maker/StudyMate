"""Progress views: planned vs actual, topic mastery, course progress (PRG-01..03, DSH-06)."""

from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db import utcnow
from src.models.schemas import (
    CourseProgress,
    DayProgress,
    SessionStatus,
    TaskStatus,
    TopicMastery,
    WeekProgress,
)
from src.models.tables import (
    AttemptRow,
    CourseRow,
    QuestionRow,
    StudySessionRow,
    TaskRow,
    UserRow,
)

MIN_ANSWERS = 3  # PRG-02: a topic needs this many answered questions before it gets a color
MASTERY_DAYS = 30  # "recent accuracy" window
CREDITED = (SessionStatus.done.value, SessionStatus.partial.value)


def _minutes(s: StudySessionRow) -> int:
    return (s.end.hour * 60 + s.end.minute) - (s.start.hour * 60 + s.start.minute)


def _plan_sessions(db: Session, user: UserRow) -> list[StudySessionRow]:
    from src.planner.service import current_plan_row

    plan = current_plan_row(db, user)
    if plan is None:
        return []
    return list(db.scalars(select(StudySessionRow).where(StudySessionRow.plan_id == plan.id)))


def streak_days(sessions: list[StudySessionRow], today: date) -> int:
    """Days in a row, ending today (or yesterday), with a finished session (DSH-06)."""
    done_days = {s.on_date for s in sessions if s.status in CREDITED}
    day = today if today in done_days else today - timedelta(days=1)
    count = 0
    while day in done_days:
        count += 1
        day -= timedelta(days=1)
    return count


def week_progress(db: Session, user: UserRow, start: date | None = None) -> WeekProgress:
    """Planned vs actual minutes per day for one week, Monday first (PRG-01, DSH-06)."""
    from src.planner.service import local_now

    today = local_now().date()
    start = start or today
    start = start - timedelta(days=start.weekday())
    sessions = _plan_sessions(db, user)
    planned: dict[date, int] = defaultdict(int)
    actual: dict[date, int] = defaultdict(int)
    for s in sessions:
        planned[s.on_date] += _minutes(s)
        if s.status in CREDITED:
            actual[s.on_date] += s.actual_minutes or _minutes(s)
    days = [
        DayProgress(on_date=d, planned_minutes=planned[d], actual_minutes=actual[d])
        for d in (start + timedelta(days=i) for i in range(7))
    ]
    has_data = any(d.planned_minutes or d.actual_minutes for d in days)
    return WeekProgress(
        start=start, days=days, has_data=has_data, streak_days=streak_days(sessions, today)
    )


def topic_mastery(db: Session, user: UserRow) -> list[TopicMastery]:
    """Accuracy per topic over recent submitted attempts; None below 3 answers (PRG-02)."""
    since = utcnow() - timedelta(days=MASTERY_DAYS)
    attempts = db.scalars(
        select(AttemptRow).where(
            AttemptRow.user_id == user.id,
            AttemptRow.submitted_at.is_not(None),
            AttemptRow.submitted_at >= since,
        )
    )
    correct: dict[str, float] = defaultdict(float)
    total: dict[str, int] = defaultdict(int)
    topics: dict[int, str] = {}
    for attempt in attempts:
        for answer in attempt.answers:
            qid = answer["question_id"]
            if qid not in topics:
                question = db.get(QuestionRow, qid)
                topics[qid] = (question.topic if question else "") or "General"
            correct[topics[qid]] += answer.get("credit", 0)
            total[topics[qid]] += 1
    return [
        TopicMastery(
            topic=topic,
            correct=correct[topic],
            total=total[topic],
            accuracy=round(correct[topic] / total[topic], 3)
            if total[topic] >= MIN_ANSWERS
            else None,
        )
        for topic in sorted(total)
    ]


def course_progress(db: Session, user: UserRow) -> list[CourseProgress]:
    """Tasks and hours per active course, with the next deadline (PRG-03)."""
    now: datetime = utcnow()
    courses = db.scalars(
        select(CourseRow)
        .where(CourseRow.user_id == user.id, CourseRow.archived.is_(False))
        .order_by(CourseRow.code)
    )
    tasks = list(db.scalars(select(TaskRow).where(TaskRow.user_id == user.id)))
    result = []
    for course in courses:
        own = [t for t in tasks if t.course_id == course.id]
        upcoming = [
            t.deadline for t in own if t.status != TaskStatus.done.value and t.deadline > now
        ]
        result.append(
            CourseProgress(
                course_id=course.id,
                code=course.code,
                name=course.name,
                color=course.color,
                tasks_done=sum(t.status == TaskStatus.done.value for t in own),
                tasks_total=len(own),
                hours_done=round(sum(t.hours_done for t in own), 2),
                hours_planned=round(sum(t.est_hours for t in own), 2),
                next_deadline=min(upcoming, default=None),
            )
        )
    return result
