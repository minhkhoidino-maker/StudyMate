"""The butler's catalogue of actions (seam S11, A20, v2 WP16).

Every action has a name, an argument schema (from schemas.py), a `dry_run` that runs the same
checks as the page (returns why it cannot run, or None), an `apply` that calls the same function
as the page and returns (result, undo record, created ids), and an `undo`. The butler never
deletes a Book or an asset (there is no such action) and never touches the account or the AI key;
Undo may remove only what the butler created itself.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import (
    BookCreate,
    ButlerPlanRefresh,
    ButlerRestDay,
    ButlerSessionMove,
    ButlerSessionRef,
    ButlerTaskEdit,
    ButlerTaskRef,
    LectureCreate,
    PlanReason,
    SessionCreate,
    SessionStatus,
    SessionUpdate,
    TaskCreate,
    TaskStatus,
    TaskUpdate,
)
from src.models.tables import (
    BookRow,
    CourseRow,
    StudyPreferencesRow,
    StudySessionRow,
    TaskRow,
    UserRow,
)

Applied = tuple[dict[str, Any], dict[str, Any], dict[str, list[int]]]


@dataclass(frozen=True)
class Action:  # not app data: the registry entry of one catalogue action (S11)
    name: str
    args: type[BaseModel]
    dry_run: Callable[[Session, UserRow, Any], str | None]
    apply: Callable[[Session, UserRow, Any], Applied]
    undo: Callable[[Session, UserRow, dict[str, Any], dict[str, list[int]]], None]
    describe: Callable[[Session, Any], str]


CATALOGUE: dict[str, Action] = {}


def register(action: Action) -> Action:
    CATALOGUE[action.name] = action
    return action


def _now() -> datetime:
    from src.planner.service import local_now  # the planner imports many modules

    return local_now()


def _task(db: Session, user: UserRow, task_id: int) -> TaskRow | None:
    task = db.get(TaskRow, task_id)
    return task if task is not None and task.user_id == user.id else None


def _session(db: Session, user: UserRow, session_id: int) -> StudySessionRow | None:
    from src.planner.service import _owned_session

    try:
        return _owned_session(db, user, session_id)
    except AppError:
        return None


# --- task.add ----------------------------------------------------------------------------------


def _task_add_check(db: Session, user: UserRow, args: TaskCreate) -> str | None:
    course = db.get(CourseRow, args.course_id)
    if course is None or course.user_id != user.id or course.archived:
        return "unknown course"
    if args.deadline <= utcnow():
        return "deadline in the past"
    return None


def _task_add(db: Session, user: UserRow, args: TaskCreate) -> Applied:
    from src.planner.service import create_task

    task = create_task(db, user, args)
    return {"task_id": task.id}, {}, {"tasks": [task.id]}


def _task_add_undo(db: Session, user: UserRow, undo: dict, created: dict) -> None:
    from src.planner.service import delete_task

    for task_id in created.get("tasks", []):
        if _task(db, user, task_id) is not None:
            delete_task(db, user, task_id)


register(
    Action(
        "task.add",
        TaskCreate,
        _task_add_check,
        _task_add,
        _task_add_undo,
        lambda db, a: f"add the task “{a.title}” due {a.deadline:%Y-%m-%d %H:%M}",
    )
)


# --- task.edit (done, deadline, priority) ------------------------------------------------------


def _task_edit_check(db: Session, user: UserRow, args: ButlerTaskEdit) -> str | None:
    task = _task(db, user, args.task_id)
    if task is None:
        return "unknown task"
    if args.patch.deadline is not None and args.patch.deadline <= utcnow():
        return "deadline in the past"
    return None


def _task_edit(db: Session, user: UserRow, args: ButlerTaskEdit) -> Applied:
    from src.planner.service import update_task

    task = _task(db, user, args.task_id)
    fields = args.patch.model_dump(exclude_unset=True, exclude_none=True)
    old = {}
    for field in fields:
        value = getattr(task, field)
        old[field] = value.isoformat() if isinstance(value, datetime) else value
    update_task(db, user, task.id, args.patch)
    return {"task_id": task.id}, {"task_id": task.id, "old": old}, {}


def _task_edit_undo(db: Session, user: UserRow, undo: dict, created: dict) -> None:
    from src.planner.service import update_task

    old = dict(undo.get("old", {}))
    if old.get("deadline") is not None:
        when = datetime.fromisoformat(old["deadline"])
        if when.tzinfo is None:
            from datetime import UTC

            when = when.replace(tzinfo=UTC)
        old["deadline"] = when
    update_task(db, user, undo["task_id"], TaskUpdate.model_validate(old))


def _describe_edit(db: Session, args: ButlerTaskEdit) -> str:
    task = db.get(TaskRow, args.task_id)
    title = task.title if task else f"task {args.task_id}"
    patch = args.patch
    if patch.status == TaskStatus.done:
        return f"mark “{title}” done"
    if patch.deadline is not None:
        return f"move the deadline of “{title}” to {patch.deadline:%Y-%m-%d %H:%M}"
    if patch.priority is not None:
        return f"set the priority of “{title}” to {patch.priority.value}"
    return f"change “{title}”"


register(
    Action(
        "task.edit", ButlerTaskEdit, _task_edit_check, _task_edit, _task_edit_undo, _describe_edit
    )
)


# --- session.move, session.skip ----------------------------------------------------------------


def _move_check(db: Session, user: UserRow, args: ButlerSessionMove) -> str | None:
    from src.planner.chat_actions import check_session_move

    row = _session(db, user, args.session_id)
    if row is None or row.status != SessionStatus.planned.value:
        return "unknown or finished mission"
    found = check_session_move(db, user, row, args.on_date, args.start, _now())
    return found if isinstance(found, str) else None


def _move(db: Session, user: UserRow, args: ButlerSessionMove) -> Applied:
    from src.planner.service import update_session

    row = _session(db, user, args.session_id)
    old = {"on_date": row.on_date.isoformat(), "start": row.start.isoformat(),
           "end": row.end.isoformat()}  # fmt: skip
    patch = SessionUpdate(on_date=args.on_date, start=args.start, end=args.end)
    update_session(db, user, row.id, patch)
    return {"session_id": row.id}, {"session_id": row.id, "old": old}, {}


def _move_undo(db: Session, user: UserRow, undo: dict, created: dict) -> None:
    from src.planner.service import update_session

    update_session(db, user, undo["session_id"], SessionUpdate.model_validate(undo["old"]))


register(
    Action(
        "session.move",
        ButlerSessionMove,
        _move_check,
        _move,
        _move_undo,
        lambda db, a: f"move the mission to {a.on_date} {a.start:%H:%M}–{a.end:%H:%M}",
    )
)


def _skip_check(db: Session, user: UserRow, args: ButlerSessionRef) -> str | None:
    row = _session(db, user, args.session_id)
    if row is None or row.status != SessionStatus.planned.value:
        return "unknown or finished mission"
    return None


def _skip(db: Session, user: UserRow, args: ButlerSessionRef) -> Applied:
    from src.planner.service import delete_session

    row = _session(db, user, args.session_id)
    old = {"task_id": row.task_id, "on_date": row.on_date.isoformat(),
           "start": row.start.isoformat(), "end": row.end.isoformat()}  # fmt: skip
    delete_session(db, user, row.id)
    return {}, old, {}


def _skip_undo(db: Session, user: UserRow, undo: dict, created: dict) -> None:
    from src.planner.service import create_session

    if undo.get("task_id") is None:
        raise AppError("VALIDATION_ERROR", "A Book mission comes back with the next replan", 422)
    create_session(db, user, SessionCreate.model_validate({**undo, "locked": False}))


register(
    Action(
        "session.skip",
        ButlerSessionRef,
        _skip_check,
        _skip,
        _skip_undo,
        lambda db, a: f"skip mission {a.session_id}",
    )
)


# --- rest_day.add ------------------------------------------------------------------------------


def _rest_check(db: Session, user: UserRow, args: ButlerRestDay) -> str | None:
    return "a day in the past" if args.on_date < _now().date() else None


def _rest(db: Session, user: UserRow, args: ButlerRestDay) -> Applied:
    from src.planner.service import replan

    prefs = db.get(StudyPreferencesRow, user.id)
    days = list(prefs.rest_dates or [])
    added = args.on_date.isoformat() not in days
    if added:
        prefs.rest_dates = [*days, args.on_date.isoformat()]
    db.commit()
    replan(db, user, PlanReason.settings_changed)
    return {"on_date": args.on_date.isoformat()}, {"on_date": args.on_date.isoformat(),
                                                  "added": added}, {}  # fmt: skip


def _rest_undo(db: Session, user: UserRow, undo: dict, created: dict) -> None:
    from src.planner.service import replan

    if not undo.get("added"):
        return
    prefs = db.get(StudyPreferencesRow, user.id)
    prefs.rest_dates = [d for d in prefs.rest_dates or [] if d != undo["on_date"]]
    db.commit()
    replan(db, user, PlanReason.settings_changed)


register(
    Action(
        "rest_day.add",
        ButlerRestDay,
        _rest_check,
        _rest,
        _rest_undo,
        lambda db, a: f"make {a.on_date} a rest day",
    )
)


# --- book.create, lecture.start ----------------------------------------------------------------


def _book_check(db: Session, user: UserRow, args: BookCreate) -> str | None:
    if args.course_id is not None:
        course = db.get(CourseRow, args.course_id)
        if course is None or course.user_id != user.id:
            return "unknown course"
    return None


def _book(db: Session, user: UserRow, args: BookCreate) -> Applied:
    from src.books.service import create_book

    book = create_book(db, user, args)
    return {"book_id": book.id}, {}, {"books": [book.id]}


def _book_undo(db: Session, user: UserRow, undo: dict, created: dict) -> None:
    from src.books.service import trash_book

    for book_id in created.get("books", []):  # only the butler's own Book, to the trash
        book = db.get(BookRow, book_id)
        if book is not None and book.user_id == user.id and book.deleted_at is None:
            trash_book(db, user, book_id)


register(
    Action(
        "book.create",
        BookCreate,
        _book_check,
        _book,
        _book_undo,
        lambda db, a: f"create the Book “{a.name}”",
    )
)


def _lecture_check(db: Session, user: UserRow, args: LectureCreate) -> str | None:
    books = [db.get(BookRow, b) for b in args.book_ids]
    from src.books.sharing import allowed

    if any(b is None or b.deleted_at or not allowed(db, user, b, "view") for b in books):
        return "unknown Book"
    if len({b.course_id for b in books}) != 1:
        return "Books of different Courses"
    return None


def _lecture(db: Session, user: UserRow, args: LectureCreate) -> Applied:
    from src.lecture.service import create

    view = create(db, user, args)
    return {"lecture_id": view.lecture.id}, {}, {"lectures": [view.lecture.id]}


def _lecture_undo(db: Session, user: UserRow, undo: dict, created: dict) -> None:
    from src.lecture.service import delete_lecture
    from src.models.tables import LectureRow

    for lecture_id in created.get("lectures", []):
        if db.get(LectureRow, lecture_id) is not None:
            delete_lecture(db, user, lecture_id)


def _describe_lecture(db: Session, args: LectureCreate) -> str:
    names = [b.name for b in (db.get(BookRow, i) for i in args.book_ids) if b]
    return f"make a lecture from {', '.join(f'“{n}”' for n in names)}"


register(
    Action(
        "lecture.start", LectureCreate, _lecture_check, _lecture, _lecture_undo, _describe_lecture
    )
)


# --- plan.refresh, task.delete (v2 WP20: they replace the chat's plan preview and delete card) -


def _plan_check(db: Session, user: UserRow, args: ButlerPlanRefresh) -> str | None:
    owned = db.query(CourseRow).filter(CourseRow.user_id == user.id).first()
    return None if owned is not None else "add a Course first"


def _plan(db: Session, user: UserRow, args: ButlerPlanRefresh) -> Applied:
    from src.planner.service import current_plan_row, generate_plan

    before = current_plan_row(db, user)
    plan = generate_plan(db, user)
    return {"plan_id": plan.id}, {"previous_plan_id": before.id if before else None}, {}


def _plan_undo(db: Session, user: UserRow, undo: dict, created: dict) -> None:
    raise AppError(
        "VALIDATION_ERROR", "A new plan replans on its own; undo the changes instead", 422
    )


register(
    Action(
        "plan.refresh",
        ButlerPlanRefresh,
        _plan_check,
        _plan,
        _plan_undo,
        lambda db, a: "plan your study time again from now on",
    )
)


def _delete_check(db: Session, user: UserRow, args: ButlerTaskRef) -> str | None:
    return None if _task(db, user, args.task_id) is not None else "unknown task"


def _delete(db: Session, user: UserRow, args: ButlerTaskRef) -> Applied:
    from src.models.schemas import Task
    from src.planner.service import delete_task

    task = Task.model_validate(_task(db, user, args.task_id))
    keep = task.model_dump(mode="json", include=set(TaskCreate.model_fields))
    delete_task(db, user, task.id)
    return {}, {"task": keep}, {}


def _delete_undo(db: Session, user: UserRow, undo: dict, created: dict) -> None:
    from src.planner.service import create_task

    create_task(db, user, TaskCreate.model_validate(undo["task"]))


register(
    Action(
        "task.delete",
        ButlerTaskRef,
        _delete_check,
        _delete,
        _delete_undo,
        lambda db, a: (
            f"delete the task “{getattr(db.get(TaskRow, a.task_id), 'title', a.task_id)}”"
        ),
    )
)


def get(name: str) -> Action:
    if name not in CATALOGUE:
        raise AppError("VALIDATION_ERROR", f"Unknown butler action {name}", 422)
    return CATALOGUE[name]


def today() -> date:
    return _now().date()
