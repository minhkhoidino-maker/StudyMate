"""Exam API routes. Owner: member 4. Contract: docs/api.md."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.deps import current_user, writable_user
from src.db import get_db
from src.exams import service
from src.models.schemas import (
    AnswerSubmit,
    Attempt,
    AttemptResult,
    Exam,
    ExamCreate,
    Question,
    QuestionCreate,
    QuestionPublic,
    QuestionUpdate,
)
from src.models.tables import AttemptRow, ExamRow, QuestionRow, UserRow

router = APIRouter(tags=["exams"])


@router.get("/exams", response_model=list[Exam])
def list_exams(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[ExamRow]:
    """All exams, newest first (EXM-12, LIB-10)."""
    return service.list_exams(db, user)


@router.post("/exams", response_model=Exam, status_code=201)
def create_exam(
    body: ExamCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """Generate a draft exam from the chosen files (EXM-01..03, EXM-15)."""
    return service.create_exam(db, user, body)


@router.get("/exams/{exam_id}", response_model=Exam)
def get_exam(
    exam_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> ExamRow:
    """One exam (EXM-04)."""
    return service.owned_exam(db, user, exam_id)


@router.delete("/exams/{exam_id}", status_code=204)
def delete_exam(
    exam_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Delete an exam with its attempts (LIB-10)."""
    service.delete_exam(db, user, exam_id)


@router.post("/exams/{exam_id}/duplicate", response_model=Exam, status_code=201)
def duplicate_exam(
    exam_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """Copy an exam (LIB-10)."""
    return service.duplicate_exam(db, user, exam_id)


@router.get("/exams/{exam_id}/questions", response_model=list[Question])
def list_exam_questions(
    exam_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[QuestionRow]:
    """Questions with answers, for review (EXM-04)."""
    return service.list_questions(db, user, exam_id)


@router.post("/exams/{exam_id}/questions", response_model=Question, status_code=201)
def add_question(
    exam_id: int,
    body: QuestionCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> QuestionRow:
    """Write an own question (EXM-05)."""
    return service.add_question(db, user, exam_id, body)


@router.patch("/questions/{question_id}", response_model=Question)
def update_question(
    question_id: int,
    body: QuestionUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> QuestionRow:
    """Edit a question (EXM-04)."""
    return service.update_question(db, user, question_id, body)


@router.post("/questions/{question_id}/regenerate", response_model=Question)
def regenerate_question(
    question_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> QuestionRow:
    """Replace a question with a new one from the same passage (EXM-04)."""
    return service.regenerate_question(db, user, question_id)


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(
    question_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Delete a question (EXM-04)."""
    service.delete_question(db, user, question_id)


@router.post("/exams/{exam_id}/publish", response_model=Exam)
def publish_exam(
    exam_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """Mark an exam ready (EXM-04)."""
    return service.publish_exam(db, user, exam_id)


@router.post("/exams/{exam_id}/attempts", response_model=Attempt, status_code=201)
def create_attempt(
    exam_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> AttemptRow:
    """Start or resume an attempt (EXM-06, EXM-07)."""
    return service.start_attempt(db, user, exam_id)


@router.get("/attempts/{attempt_id}/questions", response_model=list[QuestionPublic])
def list_attempt_questions(
    attempt_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[QuestionPublic]:
    """Questions without answers (EXM-06)."""
    return service.attempt_questions(db, user, attempt_id)


@router.put("/attempts/{attempt_id}/answers", response_model=Attempt)
def submit_answers(
    attempt_id: int,
    body: AnswerSubmit,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> AttemptRow:
    """Autosave one answer (EXM-06, EXM-07)."""
    return service.save_answer(db, user, attempt_id, body)


@router.post("/attempts/{attempt_id}/submit", response_model=AttemptResult)
def submit_attempt(
    attempt_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> AttemptResult:
    """Grade and close an attempt (EXM-08, EXM-09)."""
    return service.submit_attempt(db, user, attempt_id)


@router.post("/attempts/{attempt_id}/retry", response_model=Exam, status_code=201)
def retry_wrong(
    attempt_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> ExamRow:
    """New short exam of the missed questions (EXM-11)."""
    return service.retry_wrong(db, user, attempt_id)


@router.get("/attempts", response_model=list[Attempt])
def list_attempts(
    exam_id: int | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[AttemptRow]:
    """Attempt history (EXM-12)."""
    return service.list_attempts(db, user, exam_id)


@router.get("/attempts/{attempt_id}/result", response_model=AttemptResult)
def get_attempt_result(
    attempt_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> AttemptResult:
    """Graded result with explanations and sources (EXM-08, EXM-10)."""
    return service.attempt_result(db, user, attempt_id)
