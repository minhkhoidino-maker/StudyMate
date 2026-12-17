"""Exam API routes. Owner: member 4. Contract: docs/api.md."""

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from src.auth.ai_usage import ai_feature
from src.auth.deps import current_user, writable_user
from src.db import get_db
from src.exams import from_books, service
from src.models.schemas import (
    AiFeature,
    AnswerFeedback,
    AnswerProposal,
    AnswerSubmit,
    Asset,
    AttemptCreate,
    AttemptMode,
    AttemptPublic,
    AttemptResult,
    Exam,
    ExamCreate,
    ExamUpdate,
    FeltLevel,
    OcrResult,
    Question,
    QuestionCreate,
    QuestionPublic,
    QuestionReport,
    QuestionResolve,
    QuestionReview,
    QuestionUpdate,
    Source,
    WeakExamCreate,
    WhyExplanation,
    WhyRequest,
    WrongAnswersAsset,
)
from src.models.tables import AssetRow, AttemptRow, ExamRow, UserRow

router = APIRouter(
    tags=["exams"],
    dependencies=[Depends(ai_feature(AiFeature.exam))],  # SET-05: count AI use
)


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


@router.post("/exams/weak-topics", response_model=Exam, status_code=201)
def create_weak_topic_exam(
    body: WeakExamCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """Build an exam from the topics the student gets wrong (EXM-20)."""
    return service.weak_topic_exam(db, user, body)


@router.get("/exams/{exam_id}", response_model=Exam)
def get_exam(
    exam_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> ExamRow:
    """One exam (EXM-04)."""
    return service.owned_exam(db, user, exam_id)


@router.patch("/exams/{exam_id}", response_model=Exam)
def update_exam(
    exam_id: int,
    body: ExamUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> ExamRow:
    """Rename an exam (EXM-04)."""
    return service.update_exam(db, user, exam_id, body)


@router.delete("/exams/{exam_id}", status_code=204)
def delete_exam(
    exam_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Delete an exam with its attempts (LIB-10)."""
    service.delete_exam(db, user, exam_id)


@router.put("/exams/{exam_id}/felt-level", response_model=Exam)
def set_felt_level(
    exam_id: int,
    body: FeltLevel,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> ExamRow:
    """How hard a finished exam felt, 1–5; its level follows (A09, A10, WP08)."""
    exam = service.owned_exam(db, user, exam_id)
    return from_books.feel(db, user, exam, body.felt_level)


@router.post("/exams/{exam_id}/duplicate", response_model=Exam, status_code=201)
def duplicate_exam(
    exam_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """Copy an exam (LIB-10)."""
    return service.duplicate_exam(db, user, exam_id)


@router.get("/exams/{exam_id}/questions", response_model=list[QuestionReview])
def list_exam_questions(
    exam_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[QuestionReview]:
    """Questions for review; answers only for questions already seen (EXM-04, EXM-16)."""
    return service.list_questions(db, user, exam_id)


@router.post("/exams/{exam_id}/questions", response_model=QuestionReview, status_code=201)
def add_question(
    exam_id: int,
    body: QuestionCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> QuestionReview:
    """Write an own question (EXM-05)."""
    return service.add_question(db, user, exam_id, body)


@router.patch("/questions/{question_id}", response_model=QuestionReview)
def update_question(
    question_id: int,
    body: QuestionUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> QuestionReview:
    """Edit a question that was already seen in practice (EXM-04, EXM-16)."""
    return service.update_question(db, user, question_id, body)


@router.post("/questions/{question_id}/regenerate", response_model=QuestionReview)
def regenerate_question(
    question_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> QuestionReview:
    """Replace a question with a new one from the same passage (EXM-04)."""
    return service.regenerate_question(db, user, question_id)


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(
    question_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Delete a question (EXM-04)."""
    service.delete_question(db, user, question_id)


@router.get("/questions/{question_id}/source", response_model=Source)
def get_question_source(
    question_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> Source:
    """File, page and the sentence that carries the answer (EXM-21)."""
    return service.question_source(db, user, question_id)


@router.get("/questions/{question_id}/references", response_model=list[Source])
def get_question_references(
    question_id: int,
    limit: int = Query(3, ge=1, le=5),
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Source]:
    """Smart cross-references from a seen question to matching lecture pages (EXM-21, LIB-06)."""
    return service.question_references(db, user, question_id, limit=limit)


@router.post("/questions/{question_id}/why", response_model=WhyExplanation)
def explain_why(
    question_id: int,
    body: WhyRequest,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> WhyExplanation:
    """Why the correct answer is right and the student's is not; stored for reuse (EXM-22)."""
    return service.explain_why(db, user, question_id, body)


@router.post("/questions/{question_id}/report", response_model=QuestionReview)
def report_question(
    question_id: int,
    body: QuestionReport,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> QuestionReview:
    """Report a question as wrong; it leaves the score of the named attempt (EXM-17)."""
    return service.report_question(db, user, question_id, body)


@router.post("/questions/{question_id}/recheck", response_model=AnswerProposal)
def recheck_question(
    question_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> AnswerProposal:
    """Ask the AI to answer the question again from its source; saves nothing (EXM-17)."""
    return service.recheck_question(db, user, question_id)


@router.post("/questions/{question_id}/resolve", response_model=QuestionReview)
def resolve_question(
    question_id: int,
    body: QuestionResolve,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> QuestionReview:
    """Keep the answer, fix it or drop the question (EXM-17)."""
    return service.resolve_question(db, user, question_id, body)


@router.post("/exams/{exam_id}/publish", response_model=Exam)
def publish_exam(
    exam_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ExamRow:
    """Mark an exam ready (EXM-04)."""
    return service.publish_exam(db, user, exam_id)


@router.post("/exams/{exam_id}/attempts", response_model=AttemptPublic, status_code=201)
def create_attempt(
    exam_id: int,
    body: AttemptCreate | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> AttemptRow:
    """Start or resume an attempt in one mode; no body = practice (EXM-06, EXM-07, EXM-16)."""
    mode = body.mode if body else AttemptMode.practice
    return service.start_attempt(db, user, exam_id, mode)


@router.get("/attempts/{attempt_id}/questions", response_model=list[QuestionPublic])
def list_attempt_questions(
    attempt_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[QuestionPublic]:
    """Questions without answers (EXM-06)."""
    return service.attempt_questions(db, user, attempt_id)


@router.get("/attempts/{attempt_id}/revealed", response_model=list[Question])
def list_revealed_questions(
    attempt_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[Question]:
    """Full questions whose answer was already checked in this attempt (EXM-16)."""
    return service.revealed_questions(db, user, attempt_id)


@router.put("/attempts/{attempt_id}/answers", response_model=AttemptPublic)
def submit_answers(
    attempt_id: int,
    body: AnswerSubmit,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> AttemptRow:
    """Autosave one answer (EXM-06, EXM-07)."""
    return service.save_answer(db, user, attempt_id, body)


@router.post("/attempts/{attempt_id}/check", response_model=AnswerFeedback)
def check_answer(
    attempt_id: int,
    body: AnswerSubmit,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> AnswerFeedback:
    """Practice and three-lives: grade one answer now and show the question (EXM-16, EXM-23)."""
    return service.check_answer(db, user, attempt_id, body)


@router.post("/attempts/{attempt_id}/photo", response_model=OcrResult)
async def read_answer_photo(
    attempt_id: int,
    question_id: int = Form(...),
    file: UploadFile = File(...),
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> OcrResult:
    """Read a photo of a handwritten essay answer into editable text; saves nothing (EXM-25)."""
    # never more than one byte past the limit, which is enough to refuse it (R7, BUG-23)
    data = await file.read(service.MAX_PHOTO_MB * 1024 * 1024 + 1)
    return service.read_answer_photo(
        db, user, attempt_id, question_id, data, file.content_type or ""
    )


@router.post("/attempts/{attempt_id}/file", response_model=OcrResult)
async def read_answer_file(
    attempt_id: int,
    question_id: int = Form(...),
    file: UploadFile = File(...),
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> OcrResult:
    """Extract text/code from an uploaded essay file (.md, .pdf, .docx, code...); saves nothing."""
    data = await file.read(service.MAX_PHOTO_MB * 1024 * 1024 + 1)
    return service.read_answer_file(
        db, user, attempt_id, question_id, data, file.filename or ""
    )


@router.post("/attempts/{attempt_id}/submit", response_model=AttemptResult)
def submit_attempt(
    attempt_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> AttemptResult:
    """Grade and close an attempt (EXM-08, EXM-09)."""
    return service.submit_attempt(db, user, attempt_id)


@router.post("/attempts/{attempt_id}/mistakes", response_model=Asset, status_code=201)
def save_mistakes(
    attempt_id: int,
    body: WrongAnswersAsset,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Wrong answers of an attempt → a quiz or flash-card asset in the related Book (WP08)."""
    attempt = service.owned_attempt(db, user, attempt_id)
    return from_books.wrong_answers_asset(db, user, attempt, body)


@router.post("/attempts/{attempt_id}/retry", response_model=Exam, status_code=201)
def retry_wrong(
    attempt_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> ExamRow:
    """New short exam of the missed questions (EXM-11)."""
    return service.retry_wrong(db, user, attempt_id)


@router.get("/attempts", response_model=list[AttemptPublic])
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
