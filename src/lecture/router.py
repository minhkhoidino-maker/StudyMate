"""Lecture API routes (v2 WP14, A12). Owner: Khôi. Contract: docs/api.md "Lectures"."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.deps import current_user, writable_user
from src.db import get_db
from src.lecture import service
from src.models.schemas import (
    Asset,
    Exam,
    ExplainRequest,
    GuidedHint,
    GuidedHintRequest,
    Lecture,
    LectureCreate,
    LectureLesson,
    LectureUpdate,
    LectureView,
    LessonUpdate,
)
from src.models.tables import AssetRow, ExamRow, LectureRow, UserRow

router = APIRouter(tags=["lectures"])


@router.post("/lectures", response_model=LectureView, status_code=201)
def create_lecture(
    body: LectureCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> LectureView:
    """Make a lecture from Books of one Course (Lecture, A12)."""
    return service.create(db, user, body)


@router.get("/lectures", response_model=list[Lecture])
def list_lectures(
    book_id: int | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[LectureRow]:
    """The student's lectures; `book_id` = those that use that Book (Lecture)."""
    return service.list_lectures(db, user, book_id)


@router.post("/lectures/explain", response_model=Asset)
def explain(
    body: ExplainRequest, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> AssetRow:
    """Explain a selected spot in the asset's AI column, highlighted (Lecture step 8)."""
    return service.explain(db, user, body.asset_id, body.selection, body.question)


@router.post("/lectures/guided-hint", response_model=GuidedHint)
def guided_hint(
    body: GuidedHintRequest, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> GuidedHint:
    """Guided solving: hint, partial step, full solution (Lecture)."""
    return service.guided_hint(db, user, body.question_id, body.step)


@router.get("/lectures/{lecture_id}", response_model=LectureView)
def get_lecture(
    lecture_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> LectureView:
    """A lecture with units, lessons, open gaps and what changed at the last rebuild (Lecture)."""
    return service.view(db, user, lecture_id)


@router.patch("/lectures/{lecture_id}", response_model=LectureView)
def update_lecture(
    lecture_id: int,
    body: LectureUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureView:
    """Rename a lecture or switch its scheduling (R21c)."""
    return service.update(db, user, lecture_id, body)


@router.delete("/lectures/{lecture_id}", status_code=204)
def delete_lecture(
    lecture_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Delete a lecture; its assets stay (Lecture)."""
    service.delete_lecture(db, user, lecture_id)


@router.post("/lectures/{lecture_id}/rebuild", response_model=LectureView)
def rebuild(
    lecture_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> LectureView:
    """Build the lecture again now (it also happens on its own after a Book changes)."""
    row = service._owned(db, user, lecture_id)
    service.build(db, user, row)
    db.commit()
    return service.view(db, user, lecture_id)


@router.post("/lectures/{lecture_id}/cram", response_model=Exam, status_code=201)
def cram(
    lecture_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """Cram drill before the Course's next exam (Lecture)."""
    return service.cram_drill(db, user, lecture_id)


@router.patch("/lessons/{lesson_id}", response_model=LectureLesson)
def mark_lesson(
    lesson_id: int,
    body: LessonUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureLesson:
    """Mark a lesson done or not; stars for the lesson and the finished unit (A15)."""
    return service.mark_lesson(db, user, lesson_id, body.status)


@router.post("/units/{unit_id}/quiz", response_model=Exam, status_code=201)
def unit_quiz(
    unit_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """The unit quiz: practice from the unit's assets; it never blocks the unit (Lecture)."""
    return service.unit_quiz(db, user, unit_id)
