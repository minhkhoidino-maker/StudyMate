"""Lecture API routes (v2 WP14 / v2.20 AI lectures, A12). Owner: Khôi.
Contract: docs/api.md "Lectures"."""

from typing import Literal

from fastapi import APIRouter, Body, Depends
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
    LectureUnitCreate,
    LectureUnitUpdate,
    LectureUpdate,
    LectureView,
    LessonAssetMove,
    LessonExplainRequest,
    LessonGenerateRequest,
    LessonUpdate,
)
from src.models.tables import AssetRow, ExamRow, LectureRow, UserRow

router = APIRouter(tags=["lectures"])


@router.post("/lectures", response_model=LectureView, status_code=201)
def create_lecture(
    body: LectureCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureView:
    """Make an AI-structured lecture from Books of one Course (Lecture, A12)."""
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
    """Explain a selected spot in an asset's AI column, highlighted (Lecture step 8)."""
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
    """A lecture with units, lessons, outdated flag and missing concepts (Lecture)."""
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
    """Rebuild an AI outline or sync a manual lecture's text list after its Books changed."""
    return service.rebuild_lecture(db, user, lecture_id)


@router.post("/lectures/{lecture_id}/units", response_model=LectureView, status_code=201)
def create_unit(
    lecture_id: int,
    body: LectureUnitCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureView:
    """Create a manual group/unit in a lecture without calling AI."""
    return service.create_unit(db, user, lecture_id, body)


@router.patch("/units/{unit_id}", response_model=LectureView)
def update_unit(
    unit_id: int,
    body: LectureUnitUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureView:
    """Rename or reorder a group/unit in a lecture."""
    return service.update_unit(db, user, unit_id, body)


@router.delete("/units/{unit_id}", response_model=LectureView)
def delete_unit(
    unit_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> LectureView:
    """Delete a group/unit, moving its lessons to the first remaining group."""
    return service.delete_unit(db, user, unit_id)


@router.post("/lectures/{lecture_id}/cram", response_model=Exam, status_code=201)
def cram(
    lecture_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """Cram drill before the Course's next exam (Lecture)."""
    return service.cram_drill(db, user, lecture_id)


@router.patch("/lessons/{lesson_id}", response_model=LectureLesson)
def update_lesson(
    lesson_id: int,
    body: LessonUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureLesson:
    """Mark a lesson done/todo, rename it, reorder its cards, or move it to another group."""
    return service.update_lesson(db, user, lesson_id, body)


@router.post("/lessons/{lesson_id}/move-asset", response_model=LectureView)
def move_lesson_asset(
    lesson_id: int,
    body: LessonAssetMove,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureView:
    """Move a Book card from one lesson to another within the same lecture."""
    return service.move_lesson_asset(db, user, lesson_id, body)


@router.post("/lessons/{lesson_id}/generate", response_model=LectureLesson)
def generate_lesson(
    lesson_id: int,
    body: LessonGenerateRequest | None = Body(default=None),
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureLesson:
    """Author (or regenerate) AI Markdown content or supplement for one lesson (A12 step 2)."""
    force = bool(body.force) if body is not None else False
    mode = body.mode if body is not None else "rewrite"
    return service.generate_lesson(db, user, lesson_id, force=force, mode=mode)


@router.delete("/lessons/{lesson_id}/generated", response_model=LectureLesson)
def reset_lesson_generated(
    lesson_id: int,
    part: Literal["rewrite", "supplement", "all"] = "rewrite",
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureLesson:
    """Clear AI rewrite and/or AI supplement on a lesson so it returns to its Book content."""
    return service.reset_lesson_ai(db, user, lesson_id, part=part)


@router.post("/lessons/{lesson_id}/explain", response_model=LectureLesson)
def explain_lesson(
    lesson_id: int,
    body: LessonExplainRequest,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureLesson:
    """Highlight text in a lesson to ask AI for an explanation saved in `lesson.ai_notes`."""
    return service.explain_lesson(db, user, lesson_id, body.selection, body.question)


@router.delete("/lessons/{lesson_id}/notes/{note_id}", response_model=LectureLesson)
def delete_lesson_note(
    lesson_id: int,
    note_id: str,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> LectureLesson:
    """Remove a saved highlight explanation note from a lesson."""
    return service.delete_lesson_note(db, user, lesson_id, note_id)


@router.post("/units/{unit_id}/quiz", response_model=Exam, status_code=201)
def unit_quiz(
    unit_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """The unit quiz: practice from the unit's assets; it never blocks the unit (Lecture)."""
    return service.unit_quiz(db, user, unit_id)
