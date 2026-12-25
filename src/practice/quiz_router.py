"""Quiz game API routes (v2 WP15, A14). Owner: Khôi. Contract: docs/api.md "Quiz game"."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.deps import current_user, writable_user
from src.db import get_db
from src.models.schemas import (
    QuizAnswer,
    QuizFeedback,
    QuizMode,
    QuizRecord,
    QuizRecordDetail,
    QuizSessionView,
    QuizStart,
    QuizSummary,
)
from src.models.tables import UserRow
from src.practice import quiz

router = APIRouter(tags=["quiz"])


@router.get("/quiz/ready")
def ready(
    mode: QuizMode = QuizMode.all_books,
    book_id: int | None = None,
    lecture_id: int | None = None,
    unit_id: int | None = None,
    lesson_id: int | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict[str, int | bool]:
    """Check whether cached Quiz Game questions exist for this pool (zero AI calls)."""
    return quiz.ready_status(
        db,
        user,
        mode=mode,
        book_id=book_id,
        lecture_id=lecture_id,
        unit_id=unit_id,
        lesson_id=lesson_id,
    )


@router.post("/quiz", response_model=QuizSessionView, status_code=201)
def start(
    body: QuizStart, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> QuizSessionView:
    """Start playing: one Book, all Books, or "3 wrong answers and it stops" (Quiz game)."""
    return quiz.start(db, user, body)


@router.get("/quiz/records", response_model=list[QuizRecord])
def records(
    course_id: int | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[QuizRecord]:
    """Quiz records, one per finished session and Course, newest first (Quiz game)."""
    return quiz.records(db, user, course_id)


@router.get("/quiz/records/{session_id}", response_model=QuizRecordDetail)
def record_detail(
    session_id: int,
    course_id: int | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> QuizRecordDetail:
    """Detailed per-question review of a Quiz Game session (Quiz game)."""
    return quiz.record_detail(db, user, session_id, course_id)


@router.get("/quiz/sessions/{session_id}", response_model=QuizSessionView)
def get_session(
    session_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> QuizSessionView:
    """A session with its next question, or when a prepared one may start (A14)."""
    return quiz.view(db, user, session_id)


@router.post("/quiz/sessions/{session_id}/start", response_model=QuizSessionView)
def begin(
    session_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> QuizSessionView:
    """Start the prepared next session once its progress bar is full (Quiz game)."""
    return quiz.begin(db, user, session_id)


@router.post("/quiz/sessions/{session_id}/answer", response_model=QuizFeedback)
def answer(
    session_id: int,
    body: QuizAnswer,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> QuizFeedback:
    """Answer the question: right or wrong and the correct answer (A16, A14)."""
    return quiz.answer(db, user, session_id, body)


@router.post("/quiz/sessions/{session_id}/leave", response_model=QuizSummary)
def leave(
    session_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> QuizSummary:
    """Leave or end a session: the summary card with results per Course (Quiz game)."""
    return quiz.leave(db, user, session_id)
