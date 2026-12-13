"""Seam S8 (v2 WP09): the one door that gives stars. It looks up what the A15 rules need, applies
the daily caps and writes one StarEvent per reward. Events are never deleted (stars are effort).
It also reads stars back per day for the milestones and the streak (A04)."""

import hashlib
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from src.core import jobs
from src.core.config import get_settings
from src.db import utcnow
from src.exams.grading import normalize
from src.models.schemas import (
    AnswerFlag,
    AnswerSource,
    StarAction,
    StarDay,
    StarLabel,
    StarLevels,
    StarProgress,
)
from src.models.tables import (
    AnswerLogRow,
    AssetRow,
    AttemptRow,
    BookRow,
    ExamRow,
    QuestionRow,
    StarEventRow,
    StudyPreferencesRow,
    StudySessionRow,
    TaskRow,
    UserRow,
)
from src.progress import milestones as a04
from src.progress import star_rules as a15

Found = tuple[float, dict[str, Any]]  # stars before the daily cap, and the event's links


def _zone() -> ZoneInfo:
    return ZoneInfo(get_settings().APP_TIMEZONE)


def _today() -> date:
    return utcnow().astimezone(_zone()).date()


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time(), _zone()).astimezone(UTC)


# --- What each action is worth -----------------------------------------------------------------


def _of_book(db: Session, user: UserRow, book_id: int | None) -> dict[str, Any]:
    """The Book, and its Course when both are the student's own."""
    book = db.get(BookRow, book_id) if book_id else None
    if book is None:
        return {}
    return {"book_id": book.id, "course_id": book.course_id if book.user_id == user.id else None}


def _asset(db: Session, user: UserRow, inputs: dict[str, Any]) -> Found:
    asset = db.get(AssetRow, inputs["asset_id"])
    now, before = asset.measure or {}, inputs.get("before") or {}
    given = db.scalar(
        select(func.coalesce(func.sum(StarEventRow.amount), 0)).where(
            StarEventRow.user_id == user.id,
            StarEventRow.asset_id == asset.id,
            StarEventRow.action.in_([StarAction.asset_created.value, StarAction.asset_grown.value]),
        )
    )
    amount = a15.growth_stars(
        now.get("completion_minutes", 0),
        now.get("length_words", 0),
        before.get("completion_minutes", 0),
        before.get("length_words", 0),
        now.get("effort_factor", 1),
        float(given),
    )
    return amount, {"asset_id": asset.id, **_of_book(db, user, asset.book_id)}


def question_key(db: Session, log: AnswerLogRow) -> str | None:
    """Names the question an answer was about. It is its text: the same question in a copy of the
    exam, or in an exam made again after deleting the first, is still the same question."""
    question = db.get(QuestionRow, log.question_id) if log.question_id else None
    if question is not None:
        said = f"{normalize(question.text)}|{normalize(question.correct_answer or '')}"
        return f"question:{hashlib.sha256(said.encode()).hexdigest()[:24]}"
    if log.source == AnswerSource.comparison.value and log.asset_id:
        return f"compare:{log.asset_id}"
    return None


def _seen_lately(db: Session, user: UserRow, log: AnswerLogRow, key: str | None) -> bool:
    """Answered before within the cooldown, right or wrong (an answer of the same attempt is not
    "again")."""
    if key is None:
        return False
    since = utcnow() - timedelta(hours=a15.REPEAT_COOLDOWN_H)
    other = log.attempt_id if log.attempt_id is not None else -1
    rewarded = db.scalar(
        select(StarEventRow.id).where(
            StarEventRow.user_id == user.id,
            StarEventRow.ref == key,
            StarEventRow.created_at >= since,
            or_(StarEventRow.attempt_id.is_(None), StarEventRow.attempt_id != other),
        )
    )
    if rewarded is not None:
        return True
    earlier = (
        select(AnswerLogRow)
        .outerjoin(QuestionRow, QuestionRow.id == AnswerLogRow.question_id)
        .where(
            AnswerLogRow.user_id == user.id,
            AnswerLogRow.id != log.id,
            AnswerLogRow.created_at >= since,
            or_(AnswerLogRow.attempt_id.is_(None), AnswerLogRow.attempt_id != other),
        )
    )
    question = db.get(QuestionRow, log.question_id) if log.question_id else None
    if question is not None:
        earlier = earlier.where(QuestionRow.text == question.text)
    else:
        earlier = earlier.where(
            AnswerLogRow.source == log.source, AnswerLogRow.asset_id == log.asset_id
        )
    return any(question_key(db, row) == key for row in db.scalars(earlier))


def _answer(db: Session, user: UserRow, inputs: dict[str, Any]) -> Found:
    log = db.get(AnswerLogRow, inputs["answer_id"])
    key = question_key(db, log)
    if _seen_lately(db, user, log, key):
        return 0, {}
    links = {
        "ref": key,
        "asset_id": log.asset_id,
        "attempt_id": log.attempt_id,
        "book_id": log.book_id,
        "course_id": log.course_id,
    }
    return a15.answer_stars(inputs["level"], log.credit, log.credit_weight), links


def _exam(db: Session, user: UserRow, inputs: dict[str, Any]) -> Found:
    """Only questions that are new today count as answered, and an attempt that asked a part of
    the exam (three lives, only the mistakes) is worth that part."""
    attempt = db.get(AttemptRow, inputs["attempt_id"])
    exam = db.get(ExamRow, attempt.exam_id)
    logs = db.scalars(select(AnswerLogRow).where(AnswerLogRow.attempt_id == attempt.id)).all()
    real = [
        log
        for log in logs
        if log.answer.strip()
        and AnswerFlag.rapid_guess.value not in log.flags
        and not _seen_lately(db, user, log, question_key(db, log))
    ]
    share = min(1.0, inputs["asked"] / max(1, inputs["questions"]))
    amount = a15.exam_stars(exam.star_value, (attempt.score or 0) * share, len(real))
    books = {log.book_id for log in logs}
    one = _of_book(db, user, books.pop()) if len(books) == 1 else {}
    return amount, {"attempt_id": attempt.id, "course_id": exam.course_id, **one}


def _mission(db: Session, user: UserRow, inputs: dict[str, Any]) -> Found:
    """A replan copies the sessions, so a mission is known by its task and time, not by its id."""
    row = db.get(StudySessionRow, inputs["session_id"])
    if row.on_date > _today():
        return 0, {}
    task = db.get(TaskRow, row.task_id) if row.task_id else None
    links = {"course_id": task.course_id} if task else {}
    links |= _of_book(db, user, row.book_id or (task.book_id if task else None))
    what = task.id if task else f"{row.kind}-{row.asset_id or row.lesson_id or row.book_id}"
    return a15.SESSION_BASE, {**links, "ref": f"mission:{what}:{row.on_date}:{row.start:%H%M}"}


def _weak(db: Session, user: UserRow, inputs: dict[str, Any]) -> Found:
    asset = db.get(AssetRow, inputs["asset_id"])
    links = {"asset_id": asset.id, **_of_book(db, user, asset.book_id)}
    return a15.WEAK_CLEARED, {**links, "ref": f"topic:{asset.id}"}


def _lesson(db: Session, user: UserRow, inputs: dict[str, Any]) -> Found:
    """A lesson: `words`, `prerequisite_links`, `other_links`, `ref` ("lesson:12"), its Book."""
    amount = a15.lesson_stars(
        inputs["words"], inputs.get("prerequisite_links", 0), inputs.get("other_links", 0)
    )
    return amount, {"ref": inputs["ref"], **_of_book(db, user, inputs.get("book_id"))}


def _unit(db: Session, user: UserRow, inputs: dict[str, Any]) -> Found:
    """A unit: `lesson_stars` (its lessons' stars together), `ref` ("unit:3"), its Book."""
    amount = a15.unit_bonus(inputs.get("lesson_stars", 0))
    return amount, {"ref": inputs["ref"], **_of_book(db, user, inputs.get("book_id"))}


_WORTH = {
    StarAction.asset_created: _asset,
    StarAction.asset_grown: _asset,
    StarAction.answer_correct: _answer,
    StarAction.exam_finished: _exam,
    StarAction.mission_done: _mission,
    StarAction.weak_cleared: _weak,
    StarAction.lesson_done: _lesson,
    StarAction.unit_done: _unit,
}
# The same `ref` earns again after this many days (None = once ever)
_AGAIN_DAYS = {
    StarAction.mission_done: None,
    StarAction.lesson_done: None,
    StarAction.unit_done: None,
    StarAction.weak_cleared: a15.WEAK_CLEARED_DAYS,
}


def _had(db: Session, user: UserRow, action: StarAction, ref: str | None) -> bool:
    if action not in _AGAIN_DAYS or ref is None:
        return False
    query = select(StarEventRow.id).where(
        StarEventRow.user_id == user.id,
        StarEventRow.action == action.value,
        StarEventRow.ref == ref,
    )
    days = _AGAIN_DAYS[action]
    if days is not None:
        query = query.where(StarEventRow.created_at >= utcnow() - timedelta(days=days))
    return db.scalar(query.limit(1)) is not None


def award(
    db: Session, user: UserRow, action: StarAction, inputs: dict[str, Any] | None = None
) -> StarEventRow | None:
    """Give stars for one learning action (A15, S8); None when it earns nothing. Does not commit.

    `inputs`: assets `asset_id`, `before` (the old measure); answers `answer_id`, `level`; exams
    `attempt_id`, `asked`, `questions`; missions `session_id`; weak_cleared `asset_id`; lessons and
    units: see `_lesson` and `_unit`."""
    db.flush()
    amount, links = _WORTH[action](db, user, inputs or {})
    if amount <= 0 or _had(db, user, action, links.get("ref")):
        return None
    earned = db.execute(
        select(StarEventRow.action, func.sum(StarEventRow.amount))
        .where(StarEventRow.user_id == user.id, StarEventRow.created_at >= _midnight(_today()))
        .group_by(StarEventRow.action)
    )
    amount = a15.capped(action, amount, {StarAction(name): total for name, total in earned})
    if amount <= 0:
        return None
    event = StarEventRow(user_id=user.id, action=action.value, amount=amount, **links)
    db.add(event)
    db.flush()
    return event


# --- Days, levels, streak (A04) ----------------------------------------------------------------


def day_totals(db: Session, user_id: int | None = None) -> dict[int, dict[date, float]]:
    """Stars per student and local day; only days with stars."""
    query = select(StarEventRow.user_id, StarEventRow.created_at, StarEventRow.amount)
    if user_id is not None:
        query = query.where(StarEventRow.user_id == user_id)
    zone = _zone()
    found: dict[int, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    for owner, at, amount in db.execute(query):
        found[owner][at.astimezone(zone).date()] += amount
    return found


def week_totals(days: dict[date, float]) -> dict[date, float]:
    """Stars per week, by its Monday."""
    found: dict[date, float] = defaultdict(float)
    for day, amount in days.items():
        found[day - timedelta(days=day.weekday())] += amount
    return found


def _general(db: Session) -> tuple[a04.Levels, a04.Levels]:
    """Levels for everybody: from real days once there are enough, until then simulated ones."""
    everyone = day_totals(db).values()
    days = [amount for one in everyone for amount in one.values()]
    if len(days) < a04.MIN_REAL_DAYS:
        return a04.BASE_DAY, a04.BASE_WEEK
    weeks = [amount for one in everyone for amount in week_totals(one).values()]
    return (
        tuple(a04.percentile(days, cut) for cut in a04.CUTS),
        tuple(a04.percentile(weeks, cut) for cut in a04.CUTS),
    )


def _prefs(db: Session, user: UserRow) -> StudyPreferencesRow | None:
    return db.get(StudyPreferencesRow, user.id)


def _saved_levels(db: Session, user: UserRow) -> list[StarLevels]:
    prefs = _prefs(db, user)
    return [StarLevels.model_validate(one) for one in (prefs.star_levels if prefs else None) or []]


def _levels_on(saved: list[StarLevels], day: date) -> StarLevels:
    """The levels that were in force that day: new ones never change a label already earned."""
    past = [one for one in saved if one.since <= day]
    return past[-1] if past else StarLevels(since=day, day=a04.BASE_DAY, week=a04.BASE_WEEK)


@jobs.register("a04_levels", every=timedelta(hours=12))
def renew_levels(db: Session, user: UserRow, now: datetime) -> None:
    """Once a month: the student's levels from their last 28 days, moved by at most 15 %."""
    prefs = _prefs(db, user)
    totals = day_totals(db, user.id)[user.id]
    if prefs is None or not totals:
        return
    saved = _saved_levels(db, user)
    today = now.astimezone(_zone()).date()
    since = saved[-1].since if saved else min(totals)
    if today - since < timedelta(days=a04.WINDOW_DAYS):
        return
    window = {
        day: amount
        for day, amount in totals.items()
        if today - timedelta(days=a04.WINDOW_DAYS) <= day < today
    }
    general_day, general_week = _general(db)
    last = _levels_on(saved, today)
    fresh = StarLevels(
        since=today,
        day=a04.levels(list(window.values()), general_day, last.day),
        week=a04.levels(
            list(week_totals(window).values()), general_week, last.week, trust=a04.TRUST / 7
        ),
    )
    prefs.star_levels = [one.model_dump(mode="json") for one in [*saved, fresh]]
    db.commit()


def progress(db: Session, user: UserRow, start: date | None = None) -> StarProgress:
    """Stars of one week (Monday first) with their labels, and the streak up to today (A04)."""
    today = _today()
    monday = start or today
    monday -= timedelta(days=monday.weekday())
    totals = day_totals(db, user.id)[user.id]
    saved = _saved_levels(db, user)
    prefs = _prefs(db, user)
    weekdays = set((prefs.rest_weekdays if prefs else None) or [])
    dates = {date.fromisoformat(str(one)) for one in (prefs.rest_dates if prefs else None) or []}

    def rests(day: date) -> bool:
        return day.weekday() in weekdays or day in dates

    def shown(day: date) -> StarDay:
        amount = totals.get(day, 0)
        return StarDay(
            on_date=day,
            stars=round(amount, 1),
            label=a04.label(amount, _levels_on(saved, day).day),
            rest_day=rests(day),
        )

    week = [monday + timedelta(days=n) for n in range(7)]
    week_stars = sum(totals.get(day, 0) for day in week)
    levels = _levels_on(saved, today)
    return StarProgress(
        start=monday,
        days=[shown(day) for day in week],
        week_stars=round(week_stars, 1),
        week_label=a04.label(week_stars, _levels_on(saved, monday).week),
        today=shown(today),
        total=round(sum(totals.values()), 1),
        streak=a04.streak(totals, lambda day: _levels_on(saved, day).day[0], rests, today),
        day_levels=levels.day,
        week_levels=levels.week,
    )


def last_weeks(db: Session, user: UserRow, today: date, weeks: int = 2) -> list[StarLabel]:
    """Labels of the last full weeks, oldest first; empty when the student earned their first star
    later than the first of them (D16: a new student is not a lazy one)."""
    days = day_totals(db, user.id)[user.id]
    monday = today - timedelta(days=today.weekday())
    mondays = [monday - timedelta(weeks=n) for n in range(weeks, 0, -1)]
    if not days or min(days) >= mondays[0] + timedelta(weeks=1):
        return []
    saved, totals = _saved_levels(db, user), week_totals(days)
    return [a04.label(totals.get(one, 0), _levels_on(saved, one).week) for one in mondays]
