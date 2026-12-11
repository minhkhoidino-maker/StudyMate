"""Schedule API routes. Owner: member 2. Contract: docs/api.md."""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.ai_usage import ai_feature
from src.auth.deps import current_user, writable_user
from src.db import get_db
from src.models.schemas import (
    ActionCard,
    AiFeature,
    FreeSlot,
    FreeSlotCreate,
    FreeSlotUpdate,
    LessonHour,
    PrioritySuggestion,
    PrioritySuggestionAnswer,
    QuickAdd,
    SessionCreate,
    SessionUpdate,
    StudyPlan,
    StudySession,
    StudySuggestion,
    Task,
    TaskCreate,
    TaskStatus,
    TaskUpdate,
    TimetableImport,
    TimetableImportResult,
    TodayView,
)
from src.models.tables import FreeSlotRow, StudySessionRow, TaskRow, UserRow
from src.planner import service, timetable

router = APIRouter(
    tags=["schedule"],
    dependencies=[Depends(ai_feature(AiFeature.planner))],  # SET-05: count AI use
)


@router.get("/free-slots", response_model=list[FreeSlot])
def get_free_slots(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[FreeSlotRow]:
    """List free, class and busy slots (SCH-03)."""
    return service.list_slots(db, user)


@router.put("/free-slots/weekly", response_model=list[FreeSlot])
def update_weekly_free_slots(
    body: list[FreeSlotCreate],
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> list[FreeSlotRow]:
    """Replace all weekly slots, as painted on the grid (SCH-03, ACC-06)."""
    return service.replace_weekly_slots(db, user, body)


@router.post("/timetable", response_model=TimetableImportResult, status_code=201)
def import_timetable(
    body: TimetableImport,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> TimetableImportResult:
    """Import the class timetable: class slots and the Courses they name (D18, v2 WP12)."""
    return timetable.import_timetable(db, user, body)


@router.post("/free-slots", response_model=FreeSlot, status_code=201)
def create_free_slot(
    body: FreeSlotCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> FreeSlotRow:
    """Add a one-off slot (SCH-03)."""
    return service.create_slot(db, user, body)


@router.patch("/free-slots/{slot_id}", response_model=FreeSlot)
def update_free_slot(
    slot_id: int,
    body: FreeSlotUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> FreeSlotRow:
    """Edit course or label on a class/busy slot (SCH-03)."""
    return service.update_slot(db, user, slot_id, body)


@router.delete("/free-slots/{slot_id}", status_code=204)
def delete_free_slot(
    slot_id: int,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a slot (SCH-03)."""
    service.delete_slot(db, user, slot_id)


@router.get("/lesson-hours", response_model=list[LessonHour])
def get_lesson_hours(
    start: date,
    end: date,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[LessonHour]:
    """Exams that take place on a class of their Course, to draw on top of it (A05, R28)."""
    return service.list_lesson_hours(db, user, start, end)


@router.get("/tasks", response_model=list[Task])
def get_tasks(
    status: TaskStatus | None = None,
    course_id: int | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[TaskRow]:
    """List tasks, soonest deadline first (SCH-02)."""
    return service.list_tasks(db, user, status, course_id)


@router.post("/tasks", response_model=Task, status_code=201)
def create_task(
    body: TaskCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> TaskRow:
    """Add a task or deadline (SCH-02, DSH-05)."""
    return service.create_task(db, user, body)


@router.post("/tasks/parse", response_model=ActionCard)
def parse_tasks(
    body: QuickAdd, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> ActionCard:
    """Read tasks from a sentence into a confirm card; saves nothing (DSH-05)."""
    parsed = service.parse_tasks(db, user, body.text)
    card = service.task_card(parsed)
    card.payload["question"] = parsed.question
    return card


@router.patch("/tasks/{task_id}", response_model=Task)
def update_task(
    task_id: int,
    body: TaskUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> TaskRow:
    """Edit a task (SCH-08)."""
    return service.update_task(db, user, task_id, body)


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(
    task_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Delete a task and its future sessions (SCH-08)."""
    service.delete_task(db, user, task_id)


@router.post("/plans/generate", response_model=StudyPlan)
def generate_plan(
    user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> StudyPlan:
    """Make a plan from now on and save it, with shortfalls and what moved (SCH-04, SCH-05)."""
    return service.generate_plan(db, user)


@router.post("/plans/study-today", response_model=StudyPlan)
def study_today(user: UserRow = Depends(writable_user), db: Session = Depends(get_db)) -> StudyPlan:
    """ "Study today" on a rest day or a free day: missions come forward (A05, R7)."""
    return service.study_today(db, user)


@router.post("/plans/{plan_id}/accept", response_model=StudyPlan)
def accept_plan(
    plan_id: int,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> StudyPlan:
    """Put a plan drafted in the chat into the schedule (SCH-04, CHT-02)."""
    return service.accept_plan(db, user, plan_id)


@router.get("/plans/current", response_model=StudyPlan)
def get_current_plan(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> StudyPlan:
    """Latest accepted plan (SCH-01)."""
    return service.current_plan(db, user)


@router.get("/plans/priority-suggestion", response_model=PrioritySuggestion | None)
def get_priority_suggestion(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> PrioritySuggestion | None:
    """A Course the student usually does first, to make it high priority; or null (A05, R57)."""
    return service.priority_suggestion(db, user)


@router.post("/plans/priority-suggestion", status_code=204)
def answer_priority_suggestion(
    body: PrioritySuggestionAnswer,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> None:
    """Accept or refuse the suggestion; it stays quiet for 14 days (A05, R57)."""
    service.answer_suggestion(db, user, body.course_id, body.accept)


@router.get("/sessions", response_model=list[StudySession])
def get_sessions(
    start: date,
    end: date,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[StudySessionRow]:
    """Sessions of the current plan in a date range (SCH-01)."""
    return service.list_sessions(db, user, start, end)


@router.post("/sessions", response_model=StudySession, status_code=201)
def create_session(
    body: SessionCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> StudySessionRow:
    """Manually add an individual study session (SCH-01)."""
    return service.create_session(db, user, body)


@router.patch("/sessions/{session_id}", response_model=StudySession)
def update_session(
    session_id: int,
    body: SessionUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> StudySessionRow:
    """Mark, lock or move a session (SCH-06, SCH-09, SCH-10)."""
    return service.update_session(db, user, session_id, body)


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(
    session_id: int,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete an individual study session (SCH-01)."""
    service.delete_session(db, user, session_id)


@router.get("/dashboard/today", response_model=TodayView)
def get_today_dashboard(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> TodayView:
    """Today's sessions and upcoming deadlines (DSH-01, DSH-02)."""
    return service.today_view(db, user)


@router.get("/dashboard/next", response_model=StudySuggestion)
def get_next(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> StudySuggestion:
    """What should I study now? (DSH-03)."""
    return service.next_suggestion(db, user)
