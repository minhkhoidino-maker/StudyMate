"""Schedule logic: tasks, free time, plans, sessions, today view (SCH-02..10, DSH-01, DSH-02).

Loads rows, calls the pure planner in scheduler.py, saves the result. After the first plan every
replan is automatic (seam S10, `replan`).
"""

import re
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, LLMError, get_llm, load_prompt
from src.ai.mode import ai_available
from src.core import jobs
from src.core.config import get_settings
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import (
    ActionCard,
    ActionType,
    DeadlineInfo,
    FreeSlot,
    FreeSlotCreate,
    FreeSlotUpdate,
    LessonHour,
    OrderPair,
    OrderSide,
    ParsedTasks,
    PlanReason,
    PlanRule,
    Priority,
    PrioritySuggestion,
    RestInterval,
    RuleProposal,
    SessionCreate,
    SessionKind,
    SessionStatus,
    SessionUpdate,
    SlotKind,
    StarAction,
    StudyPlan,
    StudyPreferences,
    StudySession,
    StudySuggestion,
    Task,
    TaskCreate,
    TaskLinkStatus,
    TaskStatus,
    TaskType,
    TaskUpdate,
    TodayView,
    WorkItem,
    WorkPart,
)
from src.models.tables import (
    AssetRow,
    BookRow,
    CourseRow,
    FreeSlotRow,
    OrderPairRow,
    RefereeLogRow,
    StudyPlanRow,
    StudyPreferencesRow,
    StudySessionRow,
    TaskRow,
    UserRow,
)
from src.orchestrator.messages import msg
from src.planner import lesson_hours, order, quick_add, scheduler, work
from src.planner.load import week_load
from src.referee import review
from src.referee.service import input_hash, needs_ai
from src.retrieval.search import _fold
from src.safeguards.policy import detect_language

CREDITED = (SessionStatus.done.value, SessionStatus.partial.value)
NEW_DAY = "planner.new_day"
CHECK_RULES = "planner.check_rules"
Found = tuple[list[StudySession], dict[str, float]]  # sessions, shortfall hours by work key
_PLANNED_FIELDS = (  # what a replan may change in a session it keeps
    *("kind", "task_id", "book_id", "asset_id", "lesson_id", "rules_broken", "by_hand"),
    *("on_date", "start", "end", "reason", "score"),
)


def local_now() -> datetime:
    """Current wall-clock time in APP_TIMEZONE."""
    return utcnow().astimezone(_zone())


def _zone() -> ZoneInfo:
    return ZoneInfo(get_settings().APP_TIMEZONE)


# --- Free time (SCH-03) ---


def list_slots(db: Session, user: UserRow) -> list[FreeSlotRow]:
    """List the user's free, class and busy slots (SCH-03)."""
    query = select(FreeSlotRow).where(FreeSlotRow.user_id == user.id)
    order = (FreeSlotRow.weekday, FreeSlotRow.on_date, FreeSlotRow.start, FreeSlotRow.id)
    return list(db.scalars(query.order_by(*order)))


def planner_slots(db: Session, user: UserRow) -> list[FreeSlot]:
    """Slots the planner works with: the saved ones, plus the default week (every day
    06:00–23:59 free) until the student saves a grid, so a first plan is never empty (ACC-06)."""
    saved = [FreeSlot.model_validate(s) for s in list_slots(db, user)]
    return scheduler.with_default_free(saved, user.id)


def _overlaps(a: FreeSlotCreate, b: FreeSlotCreate) -> bool:
    same_day = a.weekday == b.weekday and a.on_date == b.on_date
    return same_day and a.start < b.end and b.start < a.end


def _validate_slot_courses(db: Session, user: UserRow, course_ids: set[int]) -> None:
    if not course_ids:
        return
    owned = set(
        db.scalars(
            select(CourseRow.id).where(CourseRow.user_id == user.id, CourseRow.id.in_(course_ids))
        )
    )
    if owned != course_ids:
        raise AppError("NOT_FOUND", "Course not found", 404)


def _slot_row(user: UserRow, body: FreeSlotCreate) -> FreeSlotRow:
    return FreeSlotRow(
        user_id=user.id,
        kind=body.kind.value,
        weekday=body.weekday,
        on_date=body.on_date,
        start=body.start,
        end=body.end,
        course_id=body.course_id,
        label=body.label,
    )


def _push_sessions_for_blocking_slots(
    db: Session,
    user: UserRow,
    blocking_slots: list[FreeSlot],
    all_slots: list[FreeSlot],
) -> None:
    """Push future planned sessions displaced by newly added busy/class slots."""
    if not blocking_slots:
        return
    plan = current_plan_row(db, user)
    if plan is None:
        return

    now = local_now()
    now_naive = now.replace(tzinfo=None)
    all_sessions = _session_rows(db, plan.id)
    prefs = _prefs(db, user)
    buffer_min = round(prefs.class_buffer_hours * 60) if prefs.class_buffer_hours is not None else 0

    future_planned = [
        s
        for s in all_sessions
        if s.status == SessionStatus.planned.value
        and datetime.combine(s.on_date, s.end) > now_naive
    ]
    if not future_planned:
        return

    by_day: dict[date, list[StudySessionRow]] = {}
    for s in future_planned:
        s_start = scheduler._tod(s.start)
        s_end = scheduler._tod(s.end)
        for bs in blocking_slots:
            if not scheduler._slot_on(bs, s.on_date):
                continue
            b_start = scheduler._tod(bs.start)
            b_end = scheduler._tod(bs.end)
            if bs.kind == SlotKind.class_time:
                b_start = max(0, b_start - buffer_min)
                b_end = min(scheduler.DAY_MIN, b_end + buffer_min)
            if s_start < b_end and b_start < s_end:
                by_day.setdefault(s.on_date, []).append(s)
                break

    if not by_day:
        return

    all_tasks = _targets(db, future_planned)
    row_map = {s.id: s for s in all_sessions}

    for day, day_overlapping in sorted(by_day.items()):
        earliest = min(day_overlapping, key=lambda s: scheduler._tod(s.start))
        dummy_modified = StudySession(
            id=-1,
            plan_id=plan.id,
            task_id=earliest.task_id,
            book_id=earliest.book_id,
            on_date=day,
            start=earliest.start,
            end=earliest.start,
        )
        updates, push_err = scheduler.shift_overlapping_sessions(
            modified=dummy_modified,
            overlapping=[StudySession.model_validate(s) for s in day_overlapping],
            all_sessions=[StudySession.model_validate(s) for s in all_sessions],
            slots=all_slots,
            tasks=all_tasks,
            prefs=prefs,
            now=now,
            after_study_session=False,
        )
        if push_err and day > now.date() and not any(s.locked for s in day_overlapping):
            for s in day_overlapping:  # no room left that day: the replan moves them elsewhere
                s.by_hand = False
            continue
        if push_err:
            db.rollback()
            raise AppError("MOVE_REJECTED", push_err, 409, {"reason": push_err})
        if updates:
            for pushed_session, new_s, new_e in updates:
                pushed_row = row_map.get(pushed_session.id)
                if pushed_row:
                    pushed_row.start, pushed_row.end = new_s, new_e


def replace_weekly_slots(
    db: Session, user: UserRow, body: list[FreeSlotCreate]
) -> list[FreeSlotRow]:
    """Replace every weekly slot at once, as painted on the grid (SCH-03, ACC-06)."""
    if any(slot.weekday is None for slot in body):
        raise AppError("VALIDATION_ERROR", "Weekly slots need a weekday", 422)
    classes = [s for s in body if s.kind == SlotKind.class_time]
    for slot in body:
        if slot.kind == SlotKind.free and any(_overlaps(slot, c) for c in classes):
            raise AppError("SLOT_CONFLICT", "Class time can't be marked free", 409)
    _validate_slot_courses(db, user, {s.course_id for s in body if s.course_id is not None})
    db.execute(
        delete(FreeSlotRow).where(FreeSlotRow.user_id == user.id, FreeSlotRow.weekday.is_not(None))
    )
    new_rows = [_slot_row(user, slot) for slot in body]
    db.add_all(new_rows)
    db.flush()

    all_slots = planner_slots(db, user)
    blocking = [
        FreeSlot.model_validate(r)
        for r in new_rows
        if r.kind in (SlotKind.busy.value, SlotKind.class_time.value)
    ]
    _push_sessions_for_blocking_slots(db, user, blocking, all_slots)

    db.commit()
    replan(db, user, PlanReason.free_time_changed)
    return list_slots(db, user)


def create_slot(db: Session, user: UserRow, body: FreeSlotCreate) -> FreeSlotRow:
    """Add one slot, usually a one-off exception by date (SCH-03)."""
    if body.course_id is not None:
        _validate_slot_courses(db, user, {body.course_id})
    row = _slot_row(user, body)
    db.add(row)
    db.flush()

    if row.kind in (SlotKind.busy.value, SlotKind.class_time.value):
        all_slots = planner_slots(db, user)
        _push_sessions_for_blocking_slots(db, user, [FreeSlot.model_validate(row)], all_slots)

    db.commit()
    replan(db, user, PlanReason.free_time_changed)
    return row


def update_slot(db: Session, user: UserRow, slot_id: int, body: FreeSlotUpdate) -> FreeSlotRow:
    """Update course or label of a class/busy slot (SCH-03)."""
    row = db.get(FreeSlotRow, slot_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "Slot not found", 404)
    changes = body.model_dump(exclude_unset=True)
    if "course_id" in changes:
        if row.kind == SlotKind.class_time.value:
            if changes["course_id"] is not None:
                _validate_slot_courses(db, user, {changes["course_id"]})
            row.course_id = changes["course_id"]
        else:
            row.course_id = None
    if "label" in changes and row.kind != SlotKind.free.value:
        row.label = changes["label"]
    db.commit()
    return row


def delete_slot(db: Session, user: UserRow, slot_id: int) -> None:
    """Delete one of the user's slots (SCH-03)."""
    row = db.get(FreeSlotRow, slot_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "Slot not found", 404)
    db.delete(row)
    db.commit()
    replan(db, user, PlanReason.free_time_changed)


# --- Tasks (SCH-02, SCH-08) ---


def get_owned_task(db: Session, user: UserRow, task_id: int) -> TaskRow:
    """Return the user's task or raise 404 (SCH-08)."""
    task = db.get(TaskRow, task_id)
    if task is None or task.user_id != user.id:
        raise AppError("NOT_FOUND", "Task not found", 404)
    return task


def list_tasks(
    db: Session, user: UserRow, status: TaskStatus | None = None, course_id: int | None = None
) -> list[TaskRow]:
    """List the user's tasks, soonest deadline first (SCH-02)."""
    query = select(TaskRow).where(TaskRow.user_id == user.id)
    if status is not None:
        query = query.where(TaskRow.status == status.value)
    if course_id is not None:
        query = query.where(TaskRow.course_id == course_id)
    return list(db.scalars(query.order_by(TaskRow.deadline, TaskRow.id)))


def create_task(db: Session, user: UserRow, body: TaskCreate) -> TaskRow:
    """Add a task; empty est_hours gets the default for its type (SCH-02, DSH-05)."""
    course = db.get(CourseRow, body.course_id)
    if course is None or course.user_id != user.id:
        raise AppError("NOT_FOUND", "Course not found", 404)
    _check_book(db, user, body.book_id)
    data = body.model_dump(mode="json", exclude={"deadline", "est_hours"})
    task = TaskRow(
        user_id=user.id,
        deadline=body.deadline,
        est_hours=body.est_hours or scheduler.default_hours(body.type),
        **data,
    )
    db.add(task)
    db.flush()
    _link_new(db, user, task, guessed=body.est_hours is None)
    db.commit()
    replan(db, user, PlanReason.task_changed)
    return task


def _link_new(db: Session, user: UserRow, task: TaskRow, guessed: bool) -> None:
    """A Book chosen by the student is their link; otherwise A06 looks for one."""
    from src.books import task_link  # the books import the planner

    if task.book_id is not None:
        task.link_status, task.link_confidence = TaskLinkStatus.user.value, 1.0
        return
    task_link.link(db, user, task, guessed=guessed)


FIRST_PLAN = "planner.first_plan"


@jobs.register(FIRST_PLAN, every=timedelta(minutes=1))
def first_plan(db: Session, user: UserRow, now: datetime | None = None) -> StudyPlan | None:
    """The first plan appears on its own at the next request once there is work to plan: a task
    or a chosen Book (D21). Later changes replan (`replan`)."""
    if current_plan_row(db, user) is not None or not _work(db, user, []):
        return None
    return generate_plan(db, user)


def _check_book(db: Session, user: UserRow, book_id: int | None) -> None:
    """A task links only to a Book the student may see (404 otherwise, AGENTS.md 5.2)."""
    from src.books.service import get_book_for  # books import the planner

    if book_id is not None:
        get_book_for(db, user, book_id)


def _planned_fields(task: TaskRow) -> tuple:
    """What the planner reads of a task: another title changes no plan."""
    done = task.status == TaskStatus.done.value
    when = task.deadline, task.est_hours, task.hours_done, task.priority, task.type
    link = task.book_id, tuple(task.asset_ids or [])
    return *when, task.optional, *link, task.on_lesson_hour, done


def update_task(db: Session, user: UserRow, task_id: int, body: TaskUpdate) -> TaskRow:
    """Edit a task (SCH-08)."""
    task = get_owned_task(db, user, task_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("deadline") is not None and changes["deadline"] <= utcnow():
        raise AppError("VALIDATION_ERROR", "Deadline must be in the future", 422)
    _check_book(db, user, changes.get("book_id"))
    before = _planned_fields(task)
    linked = {k: changes.pop(k) for k in ("book_id", "asset_ids", "unlink") if k in changes}
    for field, value in changes.items():
        if value is not None:
            setattr(task, field, getattr(value, "value", value))
    _relink(db, user, task, linked, text_changed=bool({"title", "description"} & set(changes)))
    db.commit()
    if _planned_fields(task) != before:
        replan(db, user, PlanReason.task_changed)
    return task


def _relink(db: Session, user: UserRow, task: TaskRow, linked: dict, text_changed: bool) -> None:
    """The student's own link wins and stays (A06): `unlink` removes it, a Book or assets set it.
    A new title or description lets A06 look again at a link it made itself."""
    from src.books import task_link  # the books import the planner

    if linked.get("unlink"):
        task.book_id, task.asset_ids = None, []
        task.link_status, task.link_confidence = TaskLinkStatus.user.value, None
        return
    book_id, asset_ids = linked.get("book_id"), linked.get("asset_ids")
    if book_id is not None or asset_ids is not None:
        books = _assets_books(db, user, asset_ids or [])
        if book_id is None:
            book_id = books[0] if books else task.book_id
        if any(one != book_id for one in books):
            raise AppError("VALIDATION_ERROR", "The assets must belong to the task's Book", 422)
        _check_book(db, user, book_id)
        task.book_id, task.asset_ids = book_id, sorted(set(asset_ids or []))
        task.link_status, task.link_confidence = TaskLinkStatus.user.value, 1.0
        return
    if text_changed:
        task_link.link(db, user, task)


def _assets_books(db: Session, user: UserRow, asset_ids: list[int]) -> list[int]:
    """The Book of each asset; 404 when one is not the student's (AGENTS.md 5.2)."""
    from src.books.assets import get_asset_for  # the books import the planner

    return [get_asset_for(db, user, asset_id).book_id for asset_id in asset_ids]


def delete_task(db: Session, user: UserRow, task_id: int) -> None:
    """Delete a task and its future planned sessions (SCH-08)."""
    task = get_owned_task(db, user, task_id)
    drop_planned(db, StudySessionRow.task_id == task.id)
    db.delete(task)
    db.commit()
    replan(db, user, PlanReason.task_changed)


def drop_planned(db: Session, which) -> None:
    """Delete the sessions still planned from today on of a deleted task or Book (SCH-08)."""
    db.execute(
        delete(StudySessionRow).where(
            which,
            StudySessionRow.status == SessionStatus.planned.value,
            StudySessionRow.on_date >= local_now().date(),
        )
    )


# --- Plans (SCH-04, SCH-05, SCH-07) ---


def current_plan_row(db: Session, user: UserRow) -> StudyPlanRow | None:
    """Latest accepted plan (SCH-01)."""
    query = select(StudyPlanRow).where(
        StudyPlanRow.user_id == user.id, StudyPlanRow.accepted.is_(True)
    )
    return db.scalar(query.order_by(StudyPlanRow.version.desc()))


def _session_rows(db: Session, plan_id: int) -> list[StudySessionRow]:
    query = select(StudySessionRow).where(StudySessionRow.plan_id == plan_id)
    order = (StudySessionRow.on_date, StudySessionRow.start, StudySessionRow.id)
    return list(db.scalars(query.order_by(*order)))


def plan_model(db: Session, plan: StudyPlanRow) -> StudyPlan:
    """Plan row + its sessions as the API shape."""
    sessions = [StudySession.model_validate(s) for s in _session_rows(db, plan.id)]
    # a mission that is done, dragged or deleted since the replan breaks no rule any more
    titles = {
        f"task:{one['task_id']}" if one["task_id"] else f"book:{one['book_id']}": one["title"]
        for one in plan.rules_broken or []
    }
    ahead = [s for s in sessions if s.on_date >= local_now().date()]
    return StudyPlan(
        id=plan.id,
        user_id=plan.user_id,
        version=plan.version,
        created_at=plan.created_at,
        accepted=plan.accepted,
        sessions=sessions,
        shortfalls={int(k): v for k, v in (plan.shortfalls or {}).items()},
        changes=plan.changes or [],
        rules_broken=work.broken_rules(ahead, titles),
        book_shortfalls={int(k): v for k, v in (plan.book_shortfalls or {}).items()},
        confidence=plan.confidence,
        changed_at=plan.changed_at,
        risks=plan.risks or [],
        load=plan.load,
    )


def _is_fixed(s: StudySessionRow | StudySession, now: datetime) -> bool:
    """Past, locked or already marked sessions never move (SCH-07, SCH-10)."""
    past = datetime.combine(s.on_date, s.end) <= now.replace(tzinfo=None)
    return past or s.locked or s.status != SessionStatus.planned.value


def _prefs(db: Session, user: UserRow) -> StudyPreferences:
    return StudyPreferences.model_validate(db.get(StudyPreferencesRow, user.id))


def _open_tasks(db: Session, user: UserRow) -> list[Task]:
    """Tasks not done. Tasks of an archived course are not planned or suggested (SET-01,
    BUG-25)."""
    query = select(TaskRow).where(
        TaskRow.user_id == user.id,
        TaskRow.status != TaskStatus.done.value,
        TaskRow.course_id.in_(active_course_ids(user)),
    )
    return [Task.model_validate(r) for r in db.scalars(query)]


def active_course_ids(user: UserRow):
    """Subquery of the user's courses that are not archived (SET-01)."""
    return select(CourseRow.id).where(CourseRow.user_id == user.id, CourseRow.archived.is_(False))


def _copy_session(plan_id: int, s: StudySession) -> StudySessionRow:
    return StudySessionRow(
        plan_id=plan_id,
        **s.model_dump(mode="json", exclude={"id", "plan_id", "on_date", "start", "end"}),
        on_date=s.on_date,
        start=s.start,
        end=s.end,
    )


def _planning_task(db: Session, user_id: int, task: Task) -> Task:
    """The task as the planner sees it: an exam on a lesson hour is due when that class starts
    (R29)."""
    if task.type not in lesson_hours.LESSON_HOUR_TYPES:
        return task
    rows = db.scalars(select(FreeSlotRow).where(FreeSlotRow.user_id == user_id))
    slots = [FreeSlot.model_validate(row) for row in rows]
    return task.model_copy(update={"deadline": lesson_hours.study_deadline(task, slots, _zone())})


def _work(db: Session, user: UserRow, sessions: list[StudySession]) -> list[WorkItem]:
    """Open tasks, the Books the student chose (A05, seam S5) and reviews of weak topics (R39)."""
    from src.books.service import schedulable_work  # books import the planner

    tasks = [_planning_task(db, user.id, task) for task in _open_tasks(db, user)]
    items = work.work_items(tasks, schedulable_work(db, user), sessions)
    return items + _reviews(db, user, tasks, sessions) + _card_reviews(db, user, sessions)


def _card_reviews(db: Session, user: UserRow, sessions: list[StudySession]) -> list[WorkItem]:
    """Quiz game cards due by tomorrow come back as one short review mission per Book the
    student chose to schedule, even when the game is not opened (A14, Quiz game)."""
    from src.practice.quiz import due_cards  # practice imports the planner

    now = local_now()
    until = datetime.combine(now.date() + timedelta(days=1), time(23, 59), now.tzinfo)
    found = []
    for book_id, count in sorted(due_cards(db, user, until).items()):
        book = db.get(BookRow, book_id)
        minutes = max(work.CARD_REVIEW_MIN, min(work.CARD_REVIEW_MAX, count))
        found.append(
            WorkItem(
                key=f"cards:{book_id}",
                kind=SessionKind.review,
                book_id=book_id,
                subject=f"course:{book.course_id}",
                title=book.name,
                deadline=until,
                minutes=work.ceil_grid(minutes),
            )
        )
    return found


def _reviews(
    db: Session, user: UserRow, tasks: list[Task], sessions: list[StudySession]
) -> list[WorkItem]:
    """A short review for each weak topic of a Book or asset the student chose to schedule (R21d),
    before the next exam of its Course and within 3 days of becoming weak (A08, R39); then for
    the assets A18 flagged as needing review (D16)."""
    from src.books.sharing import scheduled_for
    from src.progress.mastery import weak_topics as weak_assets  # progress imports the planner

    now = local_now()
    recent = now.date() - timedelta(days=work.REVIEW_AGAIN_DAYS)
    found: dict[int, WorkItem] = {}
    reviewed = {
        s.asset_id
        for s in sessions
        if s.kind == SessionKind.weak_review and s.status.value in CREDITED and s.on_date > recent
    }
    flagged = db.scalars(  # A18: not studied for 14 days while scheduled (D16)
        select(AssetRow)
        .where(
            AssetRow.user_id == user.id,
            AssetRow.needs_review.is_(True),
            AssetRow.deleted_at.is_(None),
        )
        .order_by(AssetRow.last_studied_at, AssetRow.id)
    ).all()
    stale = [(None, asset) for asset in flagged]
    for topic, flagged_asset in [*((t, None) for t in weak_assets(db, user)), *stale]:
        if len(found) == work.MAX_REVIEWS:
            break
        if topic is None:
            asset = flagged_asset
        else:
            asset = db.get(AssetRow, topic.review_first or topic.asset_id)
        book = db.get(BookRow, asset.book_id) if asset else None
        course = db.get(CourseRow, book.course_id) if book else None
        if (
            course is None
            or course.archived
            or book.deleted_at is not None
            or asset.deleted_at is not None
            or asset.id in reviewed
            or asset.id in found
            or not scheduled_for(db, user, book, asset)
        ):
            continue
        since = ((topic and topic.weak_since) or now).astimezone(now.tzinfo).date()
        day = max(since + timedelta(days=work.REVIEW_WITHIN_DAYS), now.date() + timedelta(days=1))
        exams = [
            task.deadline
            for task in tasks
            if task.type == TaskType.exam and task.course_id == course.id and task.deadline > now
        ]
        found[asset.id] = WorkItem(
            key=f"review:{asset.id}",
            kind=SessionKind.weak_review,
            book_id=book.id,
            subject=f"book:{book.id}" if course.unsorted else f"course:{course.id}",
            title=asset.title,
            priority=Priority.high,
            deadline=min([datetime.combine(day, time(23, 59), now.tzinfo), *exams]),
            minutes=work.REVIEW_MIN,
            parts=[
                WorkPart(
                    asset_id=asset.id,
                    minutes=work.REVIEW_MIN,
                    complexity=(asset.measure or {}).get("complexity") or 0,
                )
            ],
            confidence=topic.confidence if topic else 0.5,
        )
    return list(found.values())


def _habits(db: Session, user: UserRow, sessions: list[StudySession]) -> dict:
    """What the planner learned about this student: the order they like (R57) and how much to plan
    this week (D16)."""
    from src.progress import stars  # progress imports the planner

    today = local_now().date()
    monday = today - timedelta(days=today.weekday())
    last = [s for s in sessions if monday - timedelta(weeks=2) <= s.on_date < monday]
    done = sum(s.status == SessionStatus.done for s in last)
    load = week_load(stars.last_weeks(db, user, today), done / len(last) if last else None)
    return {"prefer": order.preference(_order_pairs(db, user)), "load": load}


def _kept(sessions: list[StudySession], items: list[WorkItem], now: datetime) -> list[StudySession]:
    """Sessions no replan moves: past, marked or locked ones (R41), and those the student placed
    by hand (R36) as long as their work is still open and due later."""
    useful = _still_useful(sessions, items, now)
    return [s for s in sessions if _is_fixed(s, now) or (s.by_hand and s.id in useful)]


def _still_useful(sessions: list[StudySession], items: list[WorkItem], now: datetime) -> set[int]:
    """Ids of the sessions whose work is still open and that end before its deadline."""
    far = datetime.max.replace(tzinfo=UTC)
    deadlines = {item.key: item.deadline or far for item in items}
    return {
        s.id
        for s in sessions
        if (deadline := deadlines.get(work.session_key(s))) is not None
        and datetime.combine(s.on_date, s.end, now.tzinfo) <= deadline
    }


def _sessions_of(db: Session, plan: StudyPlanRow | None) -> list[StudySession]:
    rows = _session_rows(db, plan.id) if plan else []
    return [StudySession.model_validate(s) for s in rows]


def _titles(db: Session, sessions: list[StudySession], items: list[WorkItem]) -> dict[str, str]:
    """Names for "what moved"; a session's work may be finished, so not only the open items."""
    titles = {key: target.title for key, target in _targets(db, sessions, by_key=True).items()}
    return titles | {item.key: item.title for item in items}


def _save_result(
    plan: StudyPlanRow,
    items: list[WorkItem],
    found: Found,
    slots: list[FreeSlot],
    prefs: StudyPreferences,
    titles: dict[str, str],
    load: float,
) -> None:
    """Store what did not fit (R45), every deadline's risk (R35), the rules broken (R53) and how
    sure the plan is (R47)."""
    sessions, shortfalls = found
    now = local_now()
    ahead = [s for s in sessions if s.on_date >= now.date()]
    plan.rules_broken = [one.model_dump(mode="json") for one in work.broken_rules(ahead, titles)]
    risks = scheduler.deadline_risks(now, items, slots, prefs, sessions, shortfalls)
    plan.risks = [one.model_dump(mode="json") for one in risks]
    plan.load = load
    by_key = {item.key: item for item in items}
    plan.shortfalls, plan.book_shortfalls = {}, {}
    for key, hours in shortfalls.items():
        item = by_key[key]
        if item.task_id is not None:
            plan.shortfalls = {**plan.shortfalls, str(item.task_id): hours}
        else:
            plan.book_shortfalls = {**plan.book_shortfalls, str(item.book_id): hours}
    plan.confidence = scheduler.plan_confidence(items, shortfalls)


def _new_version(db: Session, user: UserRow, accepted: bool) -> StudyPlan:
    """Plan from now on and save it as the next version; the sessions of older versions stay."""
    owned = select(func.count()).select_from(CourseRow).where(CourseRow.user_id == user.id)
    if db.scalar(owned) == 0:
        raise AppError("NO_COURSE", "Add a course before planning", 409)
    now = local_now()
    old_plan = current_plan_row(db, user)
    old = _sessions_of(db, old_plan)
    items = _work(db, user, old)
    kept = _kept(old, items, now)
    slots, prefs, habits = planner_slots(db, user), _prefs(db, user), _habits(db, user, old)
    found = scheduler.plan_work(now, items, slots, prefs, kept, **habits)
    sessions = found[0]
    titles = _titles(db, old, items)

    # Only the newest draft keeps its sessions (BUG-22). The older draft rows stay, empty, so
    # their ids are never given to a new plan and their buttons answer PLAN_REPLACED.
    older = select(StudyPlanRow.id).where(
        StudyPlanRow.user_id == user.id, StudyPlanRow.accepted.is_(False)
    )
    db.execute(delete(StudySessionRow).where(StudySessionRow.plan_id.in_(older)))
    last = db.scalar(select(func.max(StudyPlanRow.version)).where(StudyPlanRow.user_id == user.id))
    plan = StudyPlanRow(user_id=user.id, version=(last or 0) + 1, accepted=accepted)
    _save_result(plan, items, found, slots, prefs, titles, habits["load"])
    if old_plan is not None:
        kept_ids = {s.id for s in kept}
        changes = work.plan_changes(
            [s for s in old if s.id not in kept_ids],
            [s for s in sessions if s.id == 0],
            titles,
            PlanReason.new_plan.value,
        )
        # the old ids belong to the old version
        plan.changes = [c.model_dump(mode="json") | {"session_id": None} for c in changes]
        plan.changed_at = utcnow() if changes else None
    db.add(plan)
    db.flush()
    db.add_all(_copy_session(plan.id, s) for s in sessions)
    db.commit()
    if accepted:
        jobs.mark_day(user.id, NEW_DAY, now.date())
    return plan_model(db, plan)


def generate_plan(db: Session, user: UserRow) -> StudyPlan:
    """Make a plan from now on and save it: the first plan, or a fresh start the student asked
    for (SCH-04, SCH-05, SCH-07, R44)."""
    return _new_version(db, user, accepted=True)


def draft_plan(db: Session, user: UserRow) -> StudyPlan:
    """The same plan, not saved as the schedule yet: the chat's card needs the student's yes
    (CHT-02, AGENTS.md 6.9)."""
    return _new_version(db, user, accepted=False)


def accept_plan(db: Session, user: UserRow, plan_id: int) -> StudyPlan:
    """Put a draft from the chat in the schedule; a plan that already is stays as it is
    (SCH-04, SCH-07, CHT-02)."""
    plan = db.get(StudyPlanRow, plan_id)
    if plan is None or plan.user_id != user.id:
        raise AppError("NOT_FOUND", "Plan not found", 404)
    if plan.accepted:
        return plan_model(db, plan)
    newer = db.scalar(
        select(StudyPlanRow.id).where(
            StudyPlanRow.user_id == user.id, StudyPlanRow.version > plan.version
        )
    )
    current = current_plan_row(db, user)
    moved = current is not None and current.changed_at and current.changed_at > plan.created_at
    if newer is not None or moved:  # BUG-22, and an automatic replan since the draft (R44)
        raise AppError("PLAN_REPLACED", "A newer plan replaced this preview; make a new one", 409)
    now = local_now()
    now_fixed = _sessions_of(db, current)
    kept = _kept(now_fixed, _work(db, user, now_fixed), now)
    # Sessions marked, locked or placed since the draft was made win over the draft's copies.
    for row in _session_rows(db, plan.id):
        clash = any(
            s.on_date == row.on_date and s.start < row.end and row.start < s.end for s in kept
        )
        if _is_fixed(row, now) or row.by_hand or clash:
            db.delete(row)
    db.add_all(_copy_session(plan.id, s) for s in kept)
    plan.accepted = True
    db.commit()
    return plan_model(db, plan)


def replan(
    db: Session,
    user: UserRow,
    reason: PlanReason,
    start: Literal["tomorrow", "today"] = "tomorrow",
) -> StudyPlan | None:
    """Seam S10: fit the current plan to what changed and say what moved (A05, R44, R56).

    Call it after the commit of the change. Today's missions stay; new sessions start tomorrow
    (`start="today"`: also today, R7, R37, R38), unless a deadline needs today. Sessions that
    stay or move keep their ids. Returns None when the student has no plan yet: the first one is
    made on request."""
    if current_plan_row(db, user) is None:
        return None
    db.flush()
    # Take the write lock first, so two requests never change one plan at the same time.
    mine = update(StudyPlanRow).where(StudyPlanRow.user_id == user.id)
    db.execute(
        mine.values(version=StudyPlanRow.version), execution_options={"synchronize_session": False}
    )
    db.expire_all()
    plan = current_plan_row(db, user)
    rows = {row.id: row for row in _session_rows(db, plan.id)}
    old = [StudySession.model_validate(row) for row in rows.values()]
    items, kept_ids, solve, habits = _solver(db, user, old, open_today=start == "today")
    found = solve([])
    if plan.kept_rules:  # AI's proposal stays as long as it is better (R47)
        other = solve([PlanRule(rule) for rule in plan.kept_rules])
        if scheduler.cost(items, other) < scheduler.cost(items, found):
            found = other
        else:
            plan.kept_rules = []
    free = [s for s in old if s.id not in kept_ids]
    new = [s for s in found[0] if s.id not in kept_ids]
    titles = _titles(db, old, items)
    pairs, removed, added = work.match_sessions(free, new)
    changes = work.plan_changes(free, new, titles, reason.value)
    for before, after in pairs:
        if after.id == 0:
            for field in _PLANNED_FIELDS:
                value = getattr(after, field)
                setattr(rows[before.id], field, getattr(value, "value", value))
    for session in removed:
        db.delete(rows[session.id])
    db.add_all(_copy_session(plan.id, s) for s in added)
    slots, prefs = planner_slots(db, user), _prefs(db, user)
    _save_result(plan, items, found, slots, prefs, titles, habits["load"])
    if changes:
        plan.changes = [c.model_dump(mode="json") for c in changes]
        plan.changed_at = utcnow()
    db.commit()
    return plan_model(db, plan)


def _solver(
    db: Session, user: UserRow, old: list[StudySession], open_today: bool = False
) -> tuple[list[WorkItem], set[int], Callable[[list[PlanRule]], Found], dict]:
    """What a replan of these sessions has to plan, the ids it never moves, the planner itself
    (call it with more rules to keep), and what was learned about the student."""
    now = local_now()
    items = _work(db, user, old)
    kept = _kept(old, items, now)
    kept_ids = {s.id for s in kept}
    slots, prefs, habits = planner_slots(db, user), _prefs(db, user), _habits(db, user, old)
    free = [s for s in old if s.id not in kept_ids]
    useful = _still_useful(free, items, now)
    refused = set(prefs.refused_rules)
    todays = [
        s
        for s in free
        if s.on_date == now.date() and s.id in useful and not refused & set(s.rules_broken)
    ]

    def solve(keep: list[PlanRule]) -> Found:
        strict = prefs.model_copy(update={"refused_rules": [*prefs.refused_rules, *keep]})
        return scheduler.replan_work(
            now, items, slots, strict, kept, todays, open_today=open_today, **habits
        )

    return items, kept_ids, solve, habits


@jobs.register(CHECK_RULES, every=timedelta(minutes=30))
def check_rules(db: Session, user: UserRow, now: datetime) -> None:
    """When an unsure plan breaks rules, ask AI which of them need not be broken (A17, R47). AI
    never writes a mission: the planner plans again with those rules kept, and the referee takes
    that plan only when no deadline loses time and it asks less of the student."""
    plan = current_plan_row(db, user)
    if plan is None or not ai_available(user) or not needs_ai(plan.confidence or 0):
        return
    old = _sessions_of(db, plan)
    broken = plan_model(db, plan).rules_broken
    table = {
        "rules_broken": [one.model_dump(mode="json", exclude={"title"}) for one in broken],
        "deadlines": [
            {k: v for k, v in one.items() if k not in ("title", "targets")} for one in plan.risks
        ],
    }
    asked = select(RefereeLogRow.id).where(
        RefereeLogRow.user_id == user.id,
        RefereeLogRow.algorithm == "A05",
        RefereeLogRow.input_hash == input_hash(table),
    )
    if not broken or db.scalar(asked.limit(1)) is not None:
        return
    items, _, solve, _ = _solver(db, user, old)
    usual = scheduler.cost(items, solve([]))
    decision = review(
        db,
        user,
        "A05",
        table,
        RuleProposal(),
        plan.confidence or 0,
        lambda client: client.generate_json(
            load_prompt("check_broken_rules"), str(table), RuleProposal
        ),
        hard_checks=lambda found: scheduler.cost(items, solve(found.keep))[0] <= usual[0],
        metric=lambda found: -scheduler.cost(items, solve(found.keep))[1],
        same=lambda _, found: not set(found.keep) & {one.rule for one in broken},
    )
    if decision.used_ai:
        plan.kept_rules = [rule.value for rule in decision.result.keep]
    db.commit()
    if decision.used_ai:
        replan(db, user, PlanReason.rules_checked)


def study_today(db: Session, user: UserRow) -> StudyPlan:
    """ "Study today": a rest day gets missions from the next days, the other days are planned
    again (A05, R7)."""
    today = local_now().date()
    prefs = db.get(StudyPreferencesRow, user.id)
    if scheduler.is_rest_day(_prefs(db, user), today):
        later = [day for day in prefs.study_dates or [] if day >= today.isoformat()]
        prefs.study_dates = [*later, today.isoformat()]
        db.commit()
    return replan(db, user, PlanReason.study_today, start="today") or generate_plan(db, user)


@jobs.register(NEW_DAY, every=timedelta(minutes=10))
def new_day(db: Session, user: UserRow, now: datetime) -> None:
    """Once a day: what was not done yesterday goes back into the plan, the 14 days move on by
    one, and a day without missions takes some from the next days (R38, R44)."""
    today = local_now().date()
    if jobs.done_today(user.id, NEW_DAY, today):
        return
    plan = current_plan_row(db, user)
    if plan is None:
        return
    empty = not any(s.on_date == today for s in _session_rows(db, plan.id))
    replan(db, user, PlanReason.new_day, start="today" if empty else "tomorrow")
    jobs.mark_day(user.id, NEW_DAY, today)


def current_plan(db: Session, user: UserRow) -> StudyPlan:
    """Latest accepted plan or 404 (SCH-01)."""
    plan = current_plan_row(db, user)
    if plan is None:
        raise AppError("NOT_FOUND", "No plan yet", 404)
    return plan_model(db, plan)


# --- Sessions (SCH-01, SCH-06, SCH-09, SCH-10) ---


def list_sessions(db: Session, user: UserRow, start: date, end: date) -> list[StudySessionRow]:
    """Sessions of the current plan between two dates, inclusive (SCH-01)."""
    plan = current_plan_row(db, user)
    if plan is None:
        return []
    return [s for s in _session_rows(db, plan.id) if start <= s.on_date <= end]


def _targets(
    db: Session, sessions: list[StudySessionRow] | list[StudySession], by_key: bool = False
) -> dict[int | str, Task | WorkItem]:
    """What the sessions are for: tasks by id (by session key with `by_key`), Books by key."""
    found: dict[int | str, Task | WorkItem] = {}
    for s in sessions:
        key = work.session_key(s)
        name = key if by_key or s.task_id is None else s.task_id
        if name not in found:
            found[name] = _target(db, s)
    return found


def _target(db: Session, s: StudySessionRow | StudySession) -> Task | WorkItem:
    """The task of a session, or its Book as a work item: both have a title and a deadline."""
    task = db.get(TaskRow, s.task_id) if s.task_id is not None else None
    if task is not None:
        return _planning_task(db, task.user_id, Task.model_validate(task))
    if s.kind == SessionKind.weak_review:
        asset = db.get(AssetRow, s.asset_id)
        title = asset.title if asset else ""
        return WorkItem(key=work.session_key(s), kind=s.kind, book_id=s.book_id, title=title)
    book = db.get(BookRow, s.book_id) if s.book_id is not None else None
    return WorkItem(
        key=work.session_key(s),
        kind=s.kind,
        book_id=s.book_id,
        title=book.name if book else "",
        deadline=book.deadline if book else None,
    )


def _owned_session(db: Session, user: UserRow, session_id: int) -> StudySessionRow:
    row = db.get(StudySessionRow, session_id)
    plan = db.get(StudyPlanRow, row.plan_id) if row else None
    if row is None or plan is None or plan.user_id != user.id:
        raise AppError("NOT_FOUND", "Session not found", 404)
    return row


def _credit(status: str, minutes: int | None) -> int:
    return (minutes or 0) if status in CREDITED else 0


def update_session(
    db: Session, user: UserRow, session_id: int, body: SessionUpdate
) -> StudySessionRow:
    """Mark done/partial/missed, lock, or move a session (SCH-06, SCH-09, SCH-10)."""
    row = _owned_session(db, user, session_id)
    task = db.get(TaskRow, row.task_id) if row.task_id is not None else None  # None: a Book
    changes = body.model_dump(exclude_unset=True)

    if any(k in changes for k in ("on_date", "start", "end")):
        target = _target(db, row)
        now = local_now()
        past_self = (
            datetime.combine(row.on_date, row.end) <= now.replace(tzinfo=None)
            or row.status != SessionStatus.planned.value
        )
        if past_self:
            raise AppError("MOVE_REJECTED", "Cannot move a past or completed session", 409)

        moved = StudySession.model_validate(row).model_copy(
            update={k: changes[k] for k in ("on_date", "start", "end") if changes.get(k)}
        )
        now_naive = now.replace(tzinfo=None)
        is_moved_slot = (moved.on_date != row.on_date) or (moved.start != row.start)
        if (is_moved_slot and datetime.combine(moved.on_date, moved.start) < now_naive) or (
            datetime.combine(moved.on_date, moved.end) <= now_naive
        ):
            raise AppError("MOVE_REJECTED", "Cannot move a session into the past", 409)

        all_plan_sessions = _session_rows(db, row.plan_id)
        others = [StudySession.model_validate(s) for s in all_plan_sessions if s.id != row.id]
        slots = planner_slots(db, user)

        # Check overlapping sessions with the target move slot
        overlapping = [
            s
            for s in all_plan_sessions
            if s.id != row.id
            and s.on_date == moved.on_date
            and scheduler._tod(s.start) < scheduler._tod(moved.end)
            and scheduler._tod(moved.start) < scheduler._tod(s.end)
        ]

        dur_before = scheduler.minutes_between(row.start, row.end)
        dur_after = scheduler.minutes_between(moved.start, moved.end)
        is_resize = dur_after != dur_before
        is_moved_slot = (moved.on_date != row.on_date) or (moved.start != row.start)

        # 1) If exactly one overlapping session, same duration, and user moved start/date -> Swap
        if len(overlapping) == 1 and not is_resize and is_moved_slot:
            target_row = overlapping[0]
            target_past = (
                datetime.combine(target_row.on_date, target_row.end) <= now.replace(tzinfo=None)
                or target_row.status != SessionStatus.planned.value
            )
            if target_past:
                raise AppError(
                    "MOVE_REJECTED",
                    "Cannot swap with a past or completed session",
                    409,
                    {"reason": "Cannot swap with a past or completed session"},
                )

            dur_a = scheduler.minutes_between(row.start, row.end)
            dur_b = scheduler.minutes_between(target_row.start, target_row.end)

            target_start_min = scheduler._tod(target_row.start)
            orig_start_min = scheduler._tod(row.start)

            moved_a_end_min = target_start_min + dur_a
            moved_b_end_min = orig_start_min + dur_b

            if moved_a_end_min >= scheduler.DAY_MIN or moved_b_end_min >= scheduler.DAY_MIN:
                raise AppError("MOVE_REJECTED", "Session exceeds day bounds", 409)

            moved_a = moved.model_copy(
                update={
                    "on_date": target_row.on_date,
                    "start": target_row.start,
                    "end": time(moved_a_end_min // 60, moved_a_end_min % 60),
                }
            )
            moved_b = StudySession.model_validate(target_row).model_copy(
                update={
                    "on_date": row.on_date,
                    "start": row.start,
                    "end": time(moved_b_end_min // 60, moved_b_end_min % 60),
                }
            )

            others_clean = [s for s in others if s.id != target_row.id]

            # Validate moved_a
            reason_a = scheduler.check_move(moved_a, target, slots, others_clean)
            if reason_a:
                raise AppError(
                    "MOVE_REJECTED", f"Cannot swap: {reason_a}", 409, {"reason": reason_a}
                )

            # Validate moved_b
            reason_b = scheduler.check_move(
                moved_b, _target(db, target_row), slots, others_clean + [moved_a]
            )
            if reason_b:
                raise AppError(
                    "MOVE_REJECTED", f"Cannot swap: {reason_b}", 409, {"reason": reason_b}
                )

            # Both valid! Update both sessions
            row.on_date, row.start, row.end = moved_a.on_date, moved_a.start, moved_a.end
            target_row.on_date, target_row.start, target_row.end = (
                moved_b.on_date,
                moved_b.start,
                moved_b.end,
            )
            target_row.by_hand, target_row.rules_broken = True, []
        # 2) If overlapping sessions exist when resizing (or moving without swap), push them down!
        elif overlapping:
            # Check if modified session itself fits in free time (ignoring overlapping ones)
            overlap_ids = {o.id for o in overlapping}
            others_without_overlap = [s for s in others if s.id not in overlap_ids]
            reason = scheduler.check_move(moved, target, slots, others_without_overlap)
            if reason:
                raise AppError("MOVE_REJECTED", reason, 409, {"reason": reason})

            all_tasks = _targets(db, all_plan_sessions)
            prefs = _prefs(db, user)
            updates, push_err = scheduler.shift_overlapping_sessions(
                modified=moved,
                overlapping=[StudySession.model_validate(s) for s in overlapping],
                all_sessions=[StudySession.model_validate(s) for s in all_plan_sessions],
                slots=slots,
                tasks=all_tasks,
                prefs=prefs,
                now=now,
            )
            if push_err:
                raise AppError("MOVE_REJECTED", push_err, 409, {"reason": push_err})

            # Apply shift updates to database rows
            row_map = {s.id: s for s in all_plan_sessions}
            if updates:
                for pushed_session, new_s, new_e in updates:
                    pushed_row = row_map.get(pushed_session.id)
                    if pushed_row:
                        pushed_row.start, pushed_row.end = new_s, new_e
                        pushed_row.rules_broken = []

            row.on_date, row.start, row.end = moved.on_date, moved.start, moved.end
        else:
            reason = scheduler.check_move(moved, target, slots, others)
            if reason:
                raise AppError("MOVE_REJECTED", reason, 409, {"reason": reason})
            row.on_date, row.start, row.end = moved.on_date, moved.start, moved.end
        row.by_hand = True  # R36: it stays where the student put it
        row.rules_broken = []  # and that was the student's own choice

    if "locked" in changes and changes["locked"] is not None:
        row.locked = changes["locked"]

    if changes.get("status") is not None:
        status = changes["status"]
        minutes = changes.get("actual_minutes")
        if status == SessionStatus.partial and not minutes:
            raise AppError("VALIDATION_ERROR", "Tell us how many minutes you studied", 422)
        if status == SessionStatus.done and minutes is None:
            minutes = scheduler.minutes_between(row.start, row.end)
        if status in (SessionStatus.missed, SessionStatus.planned):
            minutes = None
        before = _credit(row.status, row.actual_minutes)
        row.status, row.actual_minutes = status.value, minutes
        after = _credit(row.status, minutes)
        if task is not None:
            task.hours_done = round(max(task.hours_done + (after - before) / 60, 0), 2)
            if task.status == TaskStatus.todo.value and task.hours_done > 0:
                task.status = TaskStatus.in_progress.value
        if status == SessionStatus.done:
            from src.progress import stars  # progress imports the planner

            stars.award(db, user, StarAction.mission_done, {"session_id": row.id})
            _note_order(db, user, row)
        from src.progress import study_time  # progress imports the planner

        study_time.on_mission(db, user, row)  # A22
    db.commit()
    if changes.get("status") is not None:
        _replan_after_mark(db, user, row)
    return row


# --- The order the student likes (R57) ---


def _order_pairs(db: Session, user: UserRow) -> list[OrderPair]:
    rows = db.scalars(
        select(OrderPairRow)
        .where(OrderPairRow.user_id == user.id)
        .order_by(OrderPairRow.created_at.desc(), OrderPairRow.id.desc())
        .limit(order.LAST_PAIRS)
    )
    return [OrderPair.model_validate(row) for row in rows][::-1]


def _order_side(db: Session, s: StudySessionRow) -> OrderSide:
    """What we know of a mission's work when it was chosen, or passed over."""
    target, now = _target(db, s), local_now()
    left = None
    if target.deadline is not None:
        left = round((target.deadline - now).total_seconds() / 3600, 1)
    book = db.get(BookRow, s.book_id) if s.task_id is None and s.book_id is not None else None
    course = db.get(CourseRow, book.course_id) if book else None
    return OrderSide(
        course_id=target.course_id if isinstance(target, Task) else course and course.id,
        type=target.type if isinstance(target, Task) else None,
        priority=target.priority,
        hours_left=left,
    )


def _note_order(db: Session, user: UserRow, row: StudySessionRow) -> None:
    """Remember "chose X over Y" when a mission is done before others planned earlier today."""
    now = local_now()
    if row.on_date != now.date():
        return
    chosen = _order_side(db, row)
    earlier = {
        work.session_key(s): s
        for s in _session_rows(db, row.plan_id)
        if s.on_date == row.on_date
        and s.start < row.start
        and s.status == SessionStatus.planned.value
        and work.session_key(s) != work.session_key(row)
    }
    for s in earlier.values():
        db.add(
            OrderPairRow(
                user_id=user.id,
                chosen=chosen.model_dump(mode="json"),
                over=_order_side(db, s).model_dump(mode="json"),
                part_of_day=order.part_of_day(now.hour),
            )
        )


def priority_suggestion(db: Session, user: UserRow) -> PrioritySuggestion | None:
    """ "You usually do OOP first: make it high priority?" The strongest habit, or None (R57)."""
    pairs = _order_pairs(db, user)
    quiet = db.get(StudyPreferencesRow, user.id).quiet_suggestions or {}
    today = local_now().date()
    tasks = [task for task in _open_tasks(db, user) if task.priority != Priority.high]
    found = []
    for course_id in sorted({task.course_id for task in tasks}):
        answered = quiet.get(str(course_id))
        if answered and (today - date.fromisoformat(answered)).days < order.SUGGEST_COOLDOWN_DAYS:
            continue
        habit = order.often_first(pairs, course_id)
        if habit:
            found.append((habit[0], -course_id, habit))
    if not found:
        return None
    _, negative_id, (first, chances) = max(found)
    course = db.get(CourseRow, -negative_id)
    return PrioritySuggestion(
        course_id=course.id,
        course_code=course.code,
        course_name=course.name,
        task_ids=[task.id for task in tasks if task.course_id == course.id],
        first=first,
        chances=chances,
    )


def answer_suggestion(db: Session, user: UserRow, course_id: int, accept: bool) -> None:
    """Yes: the Course's open tasks get high priority and the plan follows from tomorrow. Either
    way the question does not come back for 14 days (R56, R57)."""
    course = db.get(CourseRow, course_id)
    if course is None or course.user_id != user.id:
        raise AppError("NOT_FOUND", "Course not found", 404)
    prefs = db.get(StudyPreferencesRow, user.id)
    prefs.quiet_suggestions = {
        **(prefs.quiet_suggestions or {}),
        str(course_id): local_now().date().isoformat(),
    }
    if accept:
        for row in db.scalars(
            select(TaskRow).where(
                TaskRow.user_id == user.id,
                TaskRow.course_id == course_id,
                TaskRow.status != TaskStatus.done.value,
            )
        ):
            row.priority = Priority.high.value
    db.commit()
    if accept:
        replan(db, user, PlanReason.task_changed)


def list_lesson_hours(db: Session, user: UserRow, start: date, end: date) -> list[LessonHour]:
    """The open exams that take place on a lesson hour, between two days (R28)."""
    slots = [FreeSlot.model_validate(row) for row in list_slots(db, user)]
    return lesson_hours.lesson_hours(_open_tasks(db, user), slots, start, end, _zone())


def _replan_after_mark(db: Session, user: UserRow, row: StudySessionRow) -> None:
    """A session that went as planned changes nothing, unless it was the last one of today: then
    the next sessions come forward (R37). Anything else is planned again from tomorrow (R44)."""
    plan = current_plan_row(db, user)
    if plan is None or plan.id != row.plan_id:
        return
    as_planned = row.actual_minutes == scheduler.minutes_between(row.start, row.end)
    if row.status == SessionStatus.done.value and as_planned:
        today = local_now().date()
        missions = [s for s in _session_rows(db, plan.id) if s.on_date == today]
        if row.on_date == today and all(s.status == SessionStatus.done.value for s in missions):
            replan(db, user, PlanReason.day_done, start="today")
        return
    replan(db, user, PlanReason.session_marked)


def create_session(db: Session, user: UserRow, body: SessionCreate) -> StudySessionRow:
    """Manually add an individual study session (SCH-01)."""
    task = db.get(TaskRow, body.task_id)
    if task is None or task.user_id != user.id:
        raise AppError("NOT_FOUND", "Task not found", 404)
    if task.status == TaskStatus.done.value:
        raise AppError("TASK_DONE", "Task is already done", 400)

    plan = current_plan_row(db, user)
    if plan is None:
        last = db.scalar(
            select(func.max(StudyPlanRow.version)).where(StudyPlanRow.user_id == user.id)
        )
        plan = StudyPlanRow(
            user_id=user.id,
            version=(last or 0) + 1,
            accepted=True,
            shortfalls={},
        )
        db.add(plan)
        db.flush()

    others = [StudySession.model_validate(s) for s in _session_rows(db, plan.id)]
    slots = planner_slots(db, user)
    candidate = StudySession(
        id=0,
        plan_id=plan.id,
        task_id=task.id,
        on_date=body.on_date,
        start=body.start,
        end=body.end,
        status=SessionStatus.planned,
        locked=body.locked,
    )
    due = _planning_task(db, user.id, Task.model_validate(task))
    reason = scheduler.check_move(candidate, due, slots, others)
    if reason:
        raise AppError("SESSION_CONFLICT", reason, 409, {"reason": reason})

    row = StudySessionRow(
        plan_id=plan.id,
        task_id=task.id,
        on_date=body.on_date,
        start=body.start,
        end=body.end,
        status=SessionStatus.planned.value,
        locked=body.locked,
        by_hand=True,
        reason="Manually added",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def delete_session(db: Session, user: UserRow, session_id: int) -> None:
    """Delete an individual study session (SCH-01)."""
    row = _owned_session(db, user, session_id)
    task = db.get(TaskRow, row.task_id) if row.task_id is not None else None
    if task and row.status in CREDITED:
        credited = _credit(row.status, row.actual_minutes)
        task.hours_done = round(max(task.hours_done - credited / 60, 0), 2)
        if task.hours_done == 0 and task.status == TaskStatus.in_progress.value:
            task.status = TaskStatus.todo.value
    db.delete(row)
    db.commit()


# --- Dashboard (DSH-01, DSH-02) ---


def today_view(db: Session, user: UserRow) -> TodayView:
    """Today's sessions and the next 7 days of deadlines with a risk color (DSH-01, DSH-02)."""
    jobs.run_one(db, user, NEW_DAY)
    now = local_now()
    today = now.date()
    plan = current_plan_row(db, user)
    prefs_row = db.get(StudyPreferencesRow, user.id)
    prefs = StudyPreferences.model_validate(prefs_row) if prefs_row else None
    rows = _session_rows(db, plan.id) if plan else []
    slots = planner_slots(db, user)
    deadlines = []
    for task in list_tasks(db, user):
        if (
            task.status == TaskStatus.done.value
            or not utcnow() < task.deadline <= utcnow() + timedelta(days=7)
        ):
            continue
        hours_left = max(task.est_hours - task.hours_done, 0)
        planned = sum(
            scheduler.minutes_between(s.start, s.end)
            for s in rows
            if s.task_id == task.id
            and s.status == SessionStatus.planned.value
            and not _is_fixed(s, now)
        )
        free = scheduler.free_hours_before(now, task.deadline, slots, prefs=prefs)
        deadlines.append(
            DeadlineInfo(
                task_id=task.id,
                course_id=task.course_id,
                title=task.title,
                deadline=task.deadline,
                hours_left=round(hours_left, 2),
                planned_hours_left=round(planned / 60, 2),
                free_hours_before_deadline=free,
                percent_done=round(min(task.hours_done / task.est_hours * 100, 100), 1),
                risk=scheduler.risk_level(hours_left, free),
            )
        )
    sessions = [StudySession.model_validate(s) for s in rows if s.on_date == today]
    return TodayView(
        on_date=today,
        sessions=sessions,
        deadlines=deadlines,
        has_plan=plan is not None,
        rest_day=prefs is not None and scheduler.is_rest_day(prefs, today),
        lesson_hours=list_lesson_hours(db, user, today, today),
    )


# --- Quick add and plan by chat (DSH-05, CHT-02) ---


def _match_course(text: str, courses: list[CourseRow]) -> CourseRow | None:
    """Course by code, else by the most words of its name (>= 4 letters) found in the text."""
    words = set(re.findall(r"\w+", _fold(text)))
    for course in courses:
        if _fold(course.code) in words:
            return course
    scored = []
    for course in courses:
        name_words = {w for w in re.findall(r"\w+", _fold(course.name)) if len(w) >= 4}
        scored.append((len(name_words & words), course))
    best = max((n for n, _ in scored), default=0)
    matches = [c for n, c in scored if n == best and n > 0]
    if len(matches) == 1:
        return matches[0]
    return courses[0] if len(courses) == 1 else None


def has_task_details(text: str) -> bool:
    """True when the text names a deadline or a duration, i.e. it describes a task (CHT-02)."""
    fields = quick_add.parse_fields(text, local_now())
    return fields["deadline"] is not None or fields["est_hours"] is not None


def _parse_with_rules(text: str, courses: list[CourseRow], lang: str) -> ParsedTasks:
    fields = quick_add.parse_fields(text, local_now())
    course = _match_course(text, courses)
    if course is None:
        return ParsedTasks(question=msg("ask_course", lang))
    if fields["deadline"] is None or fields["deadline"] <= utcnow():
        return ParsedTasks(question=msg("ask_deadline", lang))
    task = TaskCreate(
        course_id=course.id,
        title=fields["title"],
        type=fields["type"],
        deadline=fields["deadline"],
        est_hours=fields["est_hours"],
        priority=fields["priority"],
    )
    return ParsedTasks(tasks=[task])


def parse_tasks(db: Session, user: UserRow, text: str, llm: LLMClient | None = None) -> ParsedTasks:
    """Read tasks from a sentence: LLM first, rules when the AI fails; never saves (DSH-05)."""
    courses = list(
        db.scalars(
            select(CourseRow)
            .where(CourseRow.user_id == user.id, CourseRow.archived.is_(False))
            .order_by(CourseRow.code)
        )
    )
    lang = detect_language(text)
    if not courses:
        raise AppError("NO_COURSE", "Add a course first", 409)
    llm = llm or get_llm()
    course_list = "\n".join(f"- id {c.id}: {c.code} {c.name}" for c in courses)
    request = (
        f"now: {local_now().isoformat(timespec='minutes')} ({get_settings().APP_TIMEZONE})\n"
        f"reply language: {lang}\ncourses:\n{course_list}\n\n<message>{text}</message>"
    )
    try:
        parsed = llm.generate_json(load_prompt("parse_tasks"), request, ParsedTasks)
        owned = {c.id for c in courses}
        if all(t.course_id in owned for t in parsed.tasks) and (parsed.tasks or parsed.question):
            return parsed
    except LLMError:
        pass
    return _parse_with_rules(text, courses, lang)


def task_card(parsed: ParsedTasks) -> ActionCard:
    """Confirm card for parsed tasks; the UI saves them only on "Save" (DSH-05, CHT-02)."""
    warnings = [
        f"est_hours empty for '{t.title}': default {scheduler.default_hours(t.type):g} h"
        for t in parsed.tasks
        if t.est_hours is None
    ]
    payload = {"tasks": [t.model_dump(mode="json") for t in parsed.tasks], "warnings": warnings}
    return ActionCard(type=ActionType.task_confirm, payload=payload)


MAX_ROADMAP_STEPS = 8
ROADMAP_REQUEST = re.compile(r"\b(lộ\s+trình|roadmap)\b", re.IGNORECASE)


def is_roadmap_request(text: str) -> bool:
    """True when the student asks for a study roadmap to turn into tasks (CHT-02)."""
    return bool(ROADMAP_REQUEST.search(text))


def _normalize_roadmap_tasks(
    tasks: list[TaskCreate],
    owned: set[int],
    fallback_course_id: int,
    now: datetime,
) -> list[TaskCreate]:
    """Validate and normalize AI-generated roadmap milestones deterministically (CHT-02)."""
    tz = ZoneInfo(get_settings().APP_TIMEZONE)
    out: list[TaskCreate] = []
    prev_deadline = now
    for item in tasks[:MAX_ROADMAP_STEPS]:
        course_id = item.course_id if item.course_id in owned else fallback_course_id
        deadline = item.deadline
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=tz)
        else:
            deadline = deadline.astimezone(tz)
        if deadline <= now or deadline < prev_deadline:
            target_day = max(now, prev_deadline).date() + timedelta(days=2)
            deadline = datetime.combine(target_day, time(23, 59), tzinfo=tz)
        est_hours = item.est_hours
        if est_hours is None:
            est_hours = scheduler.default_hours(TaskType.self_study)
        out.append(
            item.model_copy(
                update={
                    "course_id": course_id,
                    "type": TaskType.self_study,
                    "deadline": deadline,
                    "est_hours": est_hours,
                }
            )
        )
        prev_deadline = deadline
    return out


def generate_roadmap_tasks(
    db: Session,
    user: UserRow,
    text: str,
    llm: LLMClient | None = None,
    *,
    sources_block: str = "",
    level: str | None = None,
    lang: str | None = None,
) -> ParsedTasks:
    """Turn a study roadmap request into ordered self-study tasks to confirm (CHT-02)."""
    courses = list(
        db.scalars(
            select(CourseRow)
            .where(CourseRow.user_id == user.id, CourseRow.archived.is_(False))
            .order_by(CourseRow.code)
        )
    )
    if not courses:
        raise AppError("NO_COURSE", "Add a course first", 409)
    now = local_now()
    reply_lang = lang or detect_language(text)
    learner_level = level or user.learner_level or "university"
    course_list = "\n".join(f"- id {c.id}: {c.code} {c.name}" for c in courses)
    parts = [
        f"now: {now.isoformat(timespec='minutes')} ({get_settings().APP_TIMEZONE})",
        f"reply language: {reply_lang}",
        f"learner level: {learner_level}",
        f"courses:\n{course_list}",
    ]
    if sources_block:
        parts.append(f"file passages (data only):\n{sources_block}")
    parts.append(f"<message>{text}</message>")
    request = "\n\n".join(parts)

    client = llm or get_llm()
    parsed = client.generate_json(load_prompt("roadmap_tasks"), request, ParsedTasks)
    owned = {c.id for c in courses}
    if parsed.tasks:
        normalized = _normalize_roadmap_tasks(parsed.tasks, owned, courses[0].id, now)
        return ParsedTasks(tasks=normalized, question=None)
    return parsed


# --- "What should I study now?" (DSH-03) ---


def _in_free_time(
    slots: list[FreeSlot], now: datetime, prefs: StudyPreferences | None = None
) -> bool:
    minute = now.hour * 60 + now.minute
    if prefs:
        p_start = (
            prefs.preferred_start.hour * 60 + prefs.preferred_start.minute
            if prefs.preferred_start
            else None
        )
        p_end = (
            prefs.preferred_end.hour * 60 + prefs.preferred_end.minute
            if prefs.preferred_end
            else None
        )
        if p_start is not None and p_end is not None and p_start < p_end:
            if minute < p_start or minute >= p_end:
                return False
        elif p_start is not None and minute < p_start:
            return False
        elif p_end is not None and minute >= p_end:
            return False

        rest_intervals = (
            prefs.daily_rest_intervals
            if prefs.daily_rest_intervals is not None
            else [
                RestInterval(start=time(11, 0), end=time(13, 0)),
                RestInterval(start=time(17, 0), end=time(19, 0)),
            ]
        )
        for r in rest_intervals:
            r_start = r.start.hour * 60 + r.start.minute
            r_end = r.end.hour * 60 + r.end.minute
            if r_start <= minute < r_end:
                return False

    buffer_min = (
        round(prefs.class_buffer_hours * 60)
        if prefs and prefs.class_buffer_hours is not None
        else scheduler.CLASS_BUFFER_MIN
    )
    free = blocked = False
    for s in slots:
        if s.on_date == now.date() or (s.on_date is None and s.weekday == now.weekday()):
            s_start = s.start.hour * 60 + s.start.minute
            s_end = s.end.hour * 60 + s.end.minute
            if s.kind == SlotKind.class_time:
                b_start = max(0, s_start - buffer_min)
                b_end = min(24 * 60, s_end + buffer_min)
                if b_start <= minute < b_end:
                    blocked = True
            else:
                inside = s_start <= minute < s_end
                if inside and s.kind == SlotKind.free:
                    free = True
                elif inside:
                    blocked = True
    return free and not blocked


def next_suggestion(db: Session, user: UserRow) -> StudySuggestion:
    """Pick what to study now from the plan, deadlines and weak topics (DSH-03)."""
    now = local_now()
    plan = current_plan_row(db, user)
    tasks = {t.id: t for t in _open_tasks(db, user)}
    if not tasks:
        return StudySuggestion(kind="nothing", reason="no open tasks")
    if plan is None:
        return StudySuggestion(kind="plan", reason="no plan yet: generate one")
    clock = now.replace(tzinfo=None)
    for s in _session_rows(db, plan.id):
        start, end = datetime.combine(s.on_date, s.start), datetime.combine(s.on_date, s.end)
        if s.status == SessionStatus.planned.value and s.task_id in tasks and end > clock:
            if start <= clock or s.on_date == now.date():
                return StudySuggestion(
                    kind="session", task_id=s.task_id, session_id=s.id, reason=s.reason
                )
            break
    weak = weak_topics(db, user)
    remaining = {t.id: max(round((t.est_hours - t.hours_done) * 60), 0) for t in tasks.values()}
    deadline = {t.id: int((t.deadline - now).total_seconds() // 60) for t in tasks.values()}

    def rank(t: Task) -> tuple[float, int]:
        bonus = 1.2 if any(w.lower() in t.title.lower() for w in weak) else 1.0
        return scheduler.score(t, remaining[t.id], deadline[t.id], 0) * bonus, -t.id

    best = max((t for t in tasks.values() if remaining[t.id] > 0), key=rank, default=None)
    if best is None:
        return StudySuggestion(kind="nothing", reason="all tasks have their hours done")
    slots = planner_slots(db, user)
    pref_row = db.get(StudyPreferencesRow, user.id)
    prefs = StudyPreferences.model_validate(pref_row) if pref_row else None
    kind = "task" if _in_free_time(slots, now, prefs) else "outside_free_time"
    days = max(deadline[best.id] // (24 * 60), 0)
    hours_left = remaining[best.id] / 60
    reason = f"deadline in {days} days, {best.priority.value} priority, {hours_left:.1f} h left"
    return StudySuggestion(kind=kind, task_id=best.id, reason=reason)


def weak_topics(db: Session, user: UserRow) -> list[str]:
    """Weak topics as the student wrote them, weakest first (EXM-12, DSH-03, CHT-13). The one rule
    of the app (BUG-12): level < 70 % over the topic's last 10 answers of 30 days, the same as
    the weak-topic exam (`exams.mastery`, EXM-20)."""
    from src.exams import mastery
    from src.exams.service import HISTORY_DAYS, answer_events

    events = answer_events(db, user, utcnow() - timedelta(days=HISTORY_DAYS))
    names: dict[str, str] = {}
    for _, topic, _, _, _ in events:
        names.setdefault(mastery.topic_key(topic), topic or "General")
    levels = mastery.topic_levels([(topic, credit) for _, topic, credit, _, _ in events])
    return [names[key] for key in mastery.weak_topics(levels)]
