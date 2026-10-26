"""Exam logic: generate, review, take, grade, retry (EXM-01..12, LIB-10).

Questions come from retrieved chunks of the user's files; the LLM writes them, deterministic
checks keep only valid, source-supported ones, and grading of MC/TF/fill-in is pure code.
"""

import math
import random
import re
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMError, get_llm, load_prompt
from src.core.config import get_settings
from src.core.errors import AppError
from src.db import utcnow
from src.exams import checks, fallback, grading
from src.library.service import readable_file
from src.models.schemas import (
    Answer,
    AnswerSubmit,
    Attempt,
    AttemptResult,
    ExamCreate,
    ExamStatus,
    FileStatus,
    GeneratedQuestion,
    GeneratedQuestionBatch,
    Question,
    QuestionCreate,
    QuestionPublic,
    QuestionType,
    QuestionUpdate,
    ShortAnswerGrade,
)
from src.models.tables import (
    AttemptRow,
    ChunkRow,
    CourseRow,
    ExamRow,
    QuestionRow,
    StoredFileRow,
    UserRow,
)
from src.retrieval.search import _fold, search

WORDS_PER_QUESTION = 150  # EXM-01: fewer words than this per question -> warn
QUESTIONS_PER_CALL = 5
LOW_CONFIDENCE = 0.6  # EXM-09: below this the UI says "check yourself"
TIME_GRACE_S = 60  # timed attempts accept saves this long after the limit (network delay)


# --- Ownership helpers ---


def owned_exam(db: Session, user: UserRow, exam_id: int) -> ExamRow:
    """The user's exam or 404 (EXM-04)."""
    exam = db.get(ExamRow, exam_id)
    if exam is None or exam.user_id != user.id:
        raise AppError("NOT_FOUND", "Exam not found", 404)
    return exam


def _owned_question(db: Session, user: UserRow, question_id: int) -> QuestionRow:
    row = db.get(QuestionRow, question_id)
    if row is None:
        raise AppError("NOT_FOUND", "Question not found", 404)
    owned_exam(db, user, row.exam_id)
    return row


def owned_attempt(db: Session, user: UserRow, attempt_id: int) -> AttemptRow:
    """The user's attempt or 404 (EXM-06)."""
    row = db.get(AttemptRow, attempt_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "Attempt not found", 404)
    return row


def _questions(db: Session, exam_id: int) -> list[QuestionRow]:
    query = select(QuestionRow).where(QuestionRow.exam_id == exam_id)
    return list(db.scalars(query.order_by(QuestionRow.position, QuestionRow.id)))


# --- Generation (EXM-01..03) ---


def _source_chunks(db: Session, user: UserRow, body: ExamCreate) -> list[ChunkRow]:
    for file_id in body.source_file_ids:
        if readable_file(db, user, file_id).status != FileStatus.ready.value:
            raise AppError("FILE_NOT_READY", "Every source file must be ready", 409)
    chunks = list(
        db.scalars(
            select(ChunkRow)
            .where(ChunkRow.file_id.in_(body.source_file_ids))
            .order_by(ChunkRow.file_id, ChunkRow.chunk_index)
        )
    )
    if body.topic:
        hits = search(db, user.id, body.topic, top_k=50, file_ids=body.source_file_ids)
        ranked = {h.chunk_id: i for i, h in enumerate(hits) if h.score > 0}
        if ranked:
            chunks = sorted((c for c in chunks if c.id in ranked), key=lambda c: ranked[c.id])
    return chunks


def check_content(chunks: list[ChunkRow], num_questions: int) -> None:
    """Refuse when the sources are too short for N questions (EXM-01)."""
    words = sum(len(c.text.split()) for c in chunks)
    if words < WORDS_PER_QUESTION * num_questions:
        raise AppError(
            "NOT_ENOUGH_CONTENT",
            f"Not enough content for {num_questions} questions",
            422,
            {"words": words, "needed": WORDS_PER_QUESTION * num_questions},
        )


def _source_block(chunks: list[ChunkRow], names: dict[int, str]) -> str:
    parts = []
    for c in chunks:
        name = names.get(c.file_id, "")
        parts.append(f'<source id="{c.id}" file="{name}" page="{c.page}">\n{c.text}\n</source>')
    return "\n".join(parts)


def _ask_llm(
    chunks: list[ChunkRow], names: dict[int, str], count: int, body: ExamCreate, llm
) -> list[GeneratedQuestion]:
    request = (
        f"count: {count}\n"
        f"types: {', '.join(t.value for t in body.settings.types)}\n"
        f"difficulty: {body.settings.difficulty.value}\n"
        f"topic: {body.topic or 'any'}\n\n{_source_block(chunks, names)}"
    )
    batch = llm.generate_json(load_prompt("generate_questions"), request, GeneratedQuestionBatch)
    return batch.questions


def _valid(
    q: GeneratedQuestion, by_id: dict[int, ChunkRow], seen: set[str], allowed: set[QuestionType]
) -> bool:
    chunk = by_id.get(q.source_chunk_id)
    if chunk is None or q.type not in allowed or checks.structure_problem(q):
        return False
    if not checks.is_supported(q, chunk.text) or checks.dedupe_key(q.text) in seen:
        return False
    seen.add(checks.dedupe_key(q.text))
    return True


def generate_questions(
    db: Session, chunks: list[ChunkRow], body: ExamCreate
) -> list[GeneratedQuestion]:
    """LLM writes questions from batches of retrieved chunks; checks filter; one retry round,
    then drop; deterministic cloze questions when the AI is unavailable (EXM-03)."""
    wanted = body.settings.num_questions
    top_k = get_settings().RETRIEVAL_TOP_K
    by_id = {c.id: c for c in chunks}
    names = {
        f.id: f.name
        for f in db.scalars(select(StoredFileRow).where(StoredFileRow.id.in_(body.source_file_ids)))
    }
    allowed = set(body.settings.types)
    kept: list[GeneratedQuestion] = []
    seen: set[str] = set()
    llm = get_llm()
    try:
        for _round in range(2):  # first pass, then regenerate the missing ones once
            missing = wanted - len(kept)
            calls = math.ceil(missing / QUESTIONS_PER_CALL)
            for call in range(calls):
                start = ((_round * calls + call) * top_k) % max(len(chunks), 1)
                batch = (chunks[start:] + chunks[:start])[:top_k]
                count = min(QUESTIONS_PER_CALL, wanted - len(kept))
                if count <= 0:
                    break
                for q in _ask_llm(batch, names, count, body, llm):
                    if len(kept) < wanted and _valid(q, by_id, seen, allowed):
                        kept.append(q)
            if len(kept) >= wanted:
                break
    except LLMError:
        passages = [(c.id, c.text) for c in chunks]
        kept = fallback.build_questions(passages, wanted, body.settings.types)
    return kept


def create_exam(db: Session, user: UserRow, body: ExamCreate) -> ExamRow:
    """Check sources, generate questions and save a draft exam (EXM-01..03, EXM-15)."""
    if body.course_id is not None:
        course = db.get(CourseRow, body.course_id)
        if course is None or course.user_id != user.id:
            raise AppError("NOT_FOUND", "Course not found", 404)
    chunks = _source_chunks(db, user, body)
    check_content(chunks, body.settings.num_questions)
    questions = generate_questions(db, chunks, body)
    if not questions:
        raise AppError("NOT_ENOUGH_CONTENT", "Could not build questions from these files", 422)
    exam = ExamRow(
        user_id=user.id,
        course_id=body.course_id,
        title=body.title.strip(),
        status=ExamStatus.draft.value,
        source_file_ids=body.source_file_ids,
        settings=body.settings.model_dump(mode="json"),
        topic=body.topic,
    )
    db.add(exam)
    db.flush()
    for position, q in enumerate(questions):
        db.add(QuestionRow(exam_id=exam.id, position=position, **q.model_dump(mode="json")))
    db.commit()
    return exam


# --- Review (EXM-04, EXM-05, LIB-10) ---


def list_exams(db: Session, user: UserRow) -> list[ExamRow]:
    """All exams, newest first (EXM-12, LIB-10)."""
    query = select(ExamRow).where(ExamRow.user_id == user.id)
    return list(db.scalars(query.order_by(ExamRow.created_at.desc(), ExamRow.id.desc())))


def delete_exam(db: Session, user: UserRow, exam_id: int) -> None:
    """Delete an exam with its questions and attempts (LIB-10)."""
    db.delete(owned_exam(db, user, exam_id))
    db.commit()


def list_questions(db: Session, user: UserRow, exam_id: int) -> list[QuestionRow]:
    """Questions with answers, for the owner's review screen (EXM-04)."""
    owned_exam(db, user, exam_id)
    return _questions(db, exam_id)


def _validated(row: QuestionRow, changes: dict) -> None:
    merged = Question.model_validate(row).model_copy(update=changes)
    try:
        Question.model_validate(merged.model_dump())
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", "This question is not valid", 422, str(exc)) from exc
    probe = GeneratedQuestion(
        **merged.model_dump(exclude={"id", "exam_id", "position", "edited", "source_chunk_id"}),
        source_chunk_id=0,
    )
    problem = checks.structure_problem(probe)
    if problem:
        raise AppError("VALIDATION_ERROR", f"This question is not valid: {problem}", 422)


def update_question(
    db: Session, user: UserRow, question_id: int, body: QuestionUpdate
) -> QuestionRow:
    """Edit a question; it is marked edited (EXM-04)."""
    row = _owned_question(db, user, question_id)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    _validated(row, changes)
    for field, value in changes.items():
        setattr(row, field, value)
    row.edited = True
    db.commit()
    return row


def delete_question(db: Session, user: UserRow, question_id: int) -> None:
    """Remove one question (EXM-04)."""
    db.delete(_owned_question(db, user, question_id))
    db.commit()


def add_question(db: Session, user: UserRow, exam_id: int, body: QuestionCreate) -> QuestionRow:
    """Write an own question: same checks, no source rule (EXM-05)."""
    exam = owned_exam(db, user, exam_id)
    probe = GeneratedQuestion(**body.model_dump(), source_chunk_id=0)
    problem = checks.structure_problem(probe)
    if problem:
        raise AppError("VALIDATION_ERROR", f"This question is not valid: {problem}", 422)
    existing = _questions(db, exam.id)
    if checks.dedupe_key(body.text) in {checks.dedupe_key(q.text) for q in existing}:
        raise AppError("VALIDATION_ERROR", "This question is already in the exam", 422)
    row = QuestionRow(
        exam_id=exam.id,
        position=(existing[-1].position + 1) if existing else 0,
        source_chunk_id=None,
        edited=True,
        **body.model_dump(mode="json"),
    )
    try:
        Question.model_validate(
            {
                **body.model_dump(),
                "id": 0,
                "exam_id": exam.id,
                "position": 0,
                "source_chunk_id": None,
            }
        )
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", "This question is not valid", 422, str(exc)) from exc
    db.add(row)
    db.commit()
    return row


def regenerate_question(db: Session, user: UserRow, question_id: int) -> QuestionRow:
    """Write a new question from the same source passage (EXM-04)."""
    row = _owned_question(db, user, question_id)
    exam = db.get(ExamRow, row.exam_id)
    chunk = db.get(ChunkRow, row.source_chunk_id) if row.source_chunk_id else None
    if chunk is None:
        raise AppError("NOT_FOUND", "The source of this question was deleted", 404)
    body = ExamCreate(
        title=exam.title,
        source_file_ids=[chunk.file_id],
        topic=row.topic or None,
        settings={**exam.settings, "num_questions": 5, "types": [row.type]},
    )
    seen = {checks.dedupe_key(q.text) for q in _questions(db, exam.id)}
    try:
        names = {chunk.file_id: db.get(StoredFileRow, chunk.file_id).name}
        candidates = _ask_llm([chunk], names, 1, body, get_llm())
    except LLMError:
        candidates = fallback.build_questions([(chunk.id, chunk.text)], 5, [QuestionType(row.type)])
    new = next(
        (q for q in candidates if _valid(q, {chunk.id: chunk}, seen, {QuestionType(row.type)})),
        None,
    )
    if new is None:
        raise AppError(
            "LLM_BAD_OUTPUT", "Could not write a different question from this passage", 502
        )
    for field, value in new.model_dump(mode="json").items():
        setattr(row, field, value)
    row.edited = False
    db.commit()
    return row


def publish_exam(db: Session, user: UserRow, exam_id: int) -> ExamRow:
    """Mark the exam ready to take; empty exams are refused (EXM-04)."""
    exam = owned_exam(db, user, exam_id)
    if not _questions(db, exam.id):
        raise AppError("EXAM_EMPTY", "Add at least one question first", 409)
    exam.status = ExamStatus.ready.value
    db.commit()
    return exam


def _copy_exam(
    db: Session, user: UserRow, exam: ExamRow, title: str, questions: list[QuestionRow]
) -> ExamRow:
    copy = ExamRow(
        user_id=user.id,
        course_id=exam.course_id,
        title=title[:120],
        status=ExamStatus.ready.value,
        source_file_ids=list(exam.source_file_ids),
        settings={**exam.settings, "num_questions": max(5, min(50, len(questions)))},
        topic=exam.topic,
    )
    db.add(copy)
    db.flush()
    for position, q in enumerate(questions):
        data = Question.model_validate(q).model_dump(
            mode="json", exclude={"id", "exam_id", "position"}
        )
        db.add(QuestionRow(exam_id=copy.id, position=position, **data))
    db.commit()
    return copy


def duplicate_exam(db: Session, user: UserRow, exam_id: int) -> ExamRow:
    """Copy an exam with all its questions (LIB-10)."""
    exam = owned_exam(db, user, exam_id)
    return _copy_exam(db, user, exam, f"{exam.title} (copy)", _questions(db, exam.id))


# --- Taking an exam (EXM-06, EXM-07) ---


def start_attempt(db: Session, user: UserRow, exam_id: int) -> AttemptRow:
    """Start an attempt, or resume the unfinished one (EXM-06, EXM-07)."""
    exam = owned_exam(db, user, exam_id)
    if not _questions(db, exam.id):
        raise AppError("EXAM_EMPTY", "This exam has no questions", 409)
    open_attempt = db.scalar(
        select(AttemptRow).where(
            AttemptRow.exam_id == exam.id,
            AttemptRow.user_id == user.id,
            AttemptRow.submitted_at.is_(None),
        )
    )
    if open_attempt is not None:
        if not _expired(db, open_attempt):
            return open_attempt
        submit_attempt(db, user, open_attempt.id)
    attempt = AttemptRow(exam_id=exam.id, user_id=user.id, answers=[])
    db.add(attempt)
    db.commit()
    return attempt


def attempt_questions(db: Session, user: UserRow, attempt_id: int) -> list[QuestionPublic]:
    """Questions without answers or explanations (EXM-06)."""
    attempt = owned_attempt(db, user, attempt_id)
    return [QuestionPublic.model_validate(q) for q in _questions(db, attempt.exam_id)]


def _expired(db: Session, attempt: AttemptRow) -> bool:
    limit = (db.get(ExamRow, attempt.exam_id).settings or {}).get("time_limit_min")
    if not limit:
        return False
    deadline = attempt.started_at + timedelta(minutes=limit, seconds=TIME_GRACE_S)
    return utcnow() > deadline


def save_answer(db: Session, user: UserRow, attempt_id: int, body: AnswerSubmit) -> AttemptRow:
    """Autosave one answer; timed attempts close when time is up (EXM-06, EXM-07)."""
    attempt = owned_attempt(db, user, attempt_id)
    if attempt.submitted_at is not None:
        raise AppError("ATTEMPT_SUBMITTED", "This attempt is already submitted", 409)
    if _expired(db, attempt):
        submit_attempt(db, user, attempt.id)
        raise AppError("ATTEMPT_SUBMITTED", "Time is up; your answers were submitted", 409)
    if body.question_id not in {q.id for q in _questions(db, attempt.exam_id)}:
        raise AppError("NOT_FOUND", "Question not found", 404)
    answers = [a for a in attempt.answers if a["question_id"] != body.question_id]
    answers.append(
        Answer(question_id=body.question_id, answer=body.answer, flagged=body.flagged).model_dump()
    )
    attempt.answers = sorted(answers, key=lambda a: a["question_id"])
    db.commit()
    return attempt


# --- Grading (EXM-08, EXM-09) ---


def grade_short_answer(question: Question, answer: str) -> Answer:
    """LLM grades against the reference answer; keyword overlap when the AI is down (EXM-09)."""
    if not answer.strip():
        return Answer(
            question_id=question.id,
            answer=answer,
            correct=False,
            credit=0,
            grade_confidence=1.0,
            grade_reason="No answer",
        )
    request = (
        f"<question>{question.text}</question>\n"
        f"<reference>{question.correct_answer}</reference>\n"
        f"<student_answer>{answer}</student_answer>"
    )
    try:
        grade = get_llm().generate_json(
            load_prompt("grade_short_answer"), request, ShortAnswerGrade
        )
        credit = min((0, 0.5, 1), key=lambda step: abs(step - grade.credit))
        reason, confidence = grade.reason, grade.confidence
    except LLMError:
        ratio = checks.support_ratio(question.correct_answer, answer)
        credit = 1 if ratio >= 0.8 else 0.5 if ratio >= 0.5 else 0
        reason = f"Keyword match with the reference answer: {ratio:.0%}"
        confidence = 0.3  # always "check yourself" without the AI
    return Answer(
        question_id=question.id,
        answer=answer,
        correct=credit == 1,
        credit=credit,
        grade_confidence=confidence,
        grade_reason=reason,
    )


def submit_attempt(db: Session, user: UserRow, attempt_id: int) -> AttemptResult:
    """Grade every question and store the score (EXM-08, EXM-09)."""
    attempt = owned_attempt(db, user, attempt_id)
    if attempt.submitted_at is None:
        given = {a["question_id"]: Answer.model_validate(a) for a in attempt.answers}
        graded = []
        for row in _questions(db, attempt.exam_id):
            q = Question.model_validate(row)
            prev = given.get(q.id, Answer(question_id=q.id))
            if q.type == QuestionType.short_answer:
                result = grade_short_answer(q, prev.answer)
            else:
                credit = grading.grade_objective(q, prev.answer)
                result = Answer(
                    question_id=q.id, answer=prev.answer, correct=credit == 1, credit=credit
                )
            graded.append(result.model_copy(update={"flagged": prev.flagged}))
        attempt.answers = [a.model_dump() for a in graded]
        attempt.score = grading.score_percent(graded, len(graded))
        attempt.submitted_at = utcnow()
        db.commit()
    return attempt_result(db, user, attempt.id)


def attempt_result(db: Session, user: UserRow, attempt_id: int) -> AttemptResult:
    """Score, per-topic results, answers with explanations, earlier scores (EXM-08, EXM-10)."""
    attempt = owned_attempt(db, user, attempt_id)
    if attempt.submitted_at is None:
        raise AppError("ATTEMPT_NOT_SUBMITTED", "Submit the attempt to see results", 409)
    questions = [Question.model_validate(q) for q in _questions(db, attempt.exam_id)]
    answers = [Answer.model_validate(a) for a in attempt.answers]
    previous = db.scalars(
        select(AttemptRow.score)
        .where(
            AttemptRow.exam_id == attempt.exam_id,
            AttemptRow.user_id == user.id,
            AttemptRow.submitted_at.is_not(None),
            AttemptRow.submitted_at < attempt.submitted_at,
        )
        .order_by(AttemptRow.submitted_at)
    )
    return AttemptResult(
        attempt=Attempt.model_validate(attempt),
        questions=questions,
        topic_scores=grading.topic_scores(questions, answers),
        time_taken_s=int((attempt.submitted_at - attempt.started_at).total_seconds()),
        previous_scores=[s for s in previous if s is not None],
    )


def list_attempts(db: Session, user: UserRow, exam_id: int | None) -> list[AttemptRow]:
    """Attempt history, newest first (EXM-12)."""
    query = select(AttemptRow).where(AttemptRow.user_id == user.id)
    if exam_id is not None:
        query = query.where(AttemptRow.exam_id == exam_id)
    return list(db.scalars(query.order_by(AttemptRow.started_at.desc(), AttemptRow.id.desc())))


def retry_wrong(db: Session, user: UserRow, attempt_id: int) -> ExamRow:
    """Short shuffled exam of the questions missed in an attempt (EXM-11)."""
    attempt = owned_attempt(db, user, attempt_id)
    if attempt.submitted_at is None:
        raise AppError("ATTEMPT_NOT_SUBMITTED", "Submit the attempt first", 409)
    missed = {a["question_id"] for a in attempt.answers if a.get("credit", 0) < 1}
    questions = [q for q in _questions(db, attempt.exam_id) if q.id in missed]
    if not questions:
        raise AppError("EXAM_EMPTY", "No wrong answers to retry", 409)
    random.Random(attempt.id).shuffle(questions)  # seeded: the same attempt gives the same order
    exam = db.get(ExamRow, attempt.exam_id)
    return _copy_exam(db, user, exam, f"Retry: {exam.title}", questions)


# --- Exam / quiz from chat (EXM-15, CHT-06) ---

TYPE_WORDS = [
    (QuestionType.multiple_choice, r"multiple[ -]choice|mcq|trắc nghiệm"),
    (QuestionType.true_false, r"true[ /-]?false|đúng[ /-]?sai"),
    (QuestionType.fill_blank, r"fill[ -]?in|fill the blank|điền"),
    (QuestionType.short_answer, r"short[ -]answer|tự luận|câu hỏi ngắn"),
]
TOPIC_RX = re.compile(r"\b(?:on|about|về|chủ đề)\s+(.{3,80}?)(?:[.?!,]|$)", re.IGNORECASE)


def _ready_files(db: Session, user: UserRow) -> list[StoredFileRow]:
    return list(
        db.scalars(
            select(StoredFileRow)
            .where(
                (StoredFileRow.user_id == user.id) | StoredFileRow.user_id.is_(None),
                StoredFileRow.status == FileStatus.ready.value,
            )
            .order_by(StoredFileRow.id)
        )
    )


def _range_warnings(settings: dict) -> list[str]:
    """Out-of-range values are moved into range AND reported, never silently (EXM-15)."""
    warnings = []
    n = settings.get("num_questions", 10)
    if not 5 <= n <= 50:
        settings["num_questions"] = min(max(n, 5), 50)
        warnings.append(f"num_questions {n} is outside 5–50; set to {settings['num_questions']}")
    limit = settings.get("time_limit_min")
    if limit is not None and not 5 <= limit <= 180:
        settings["time_limit_min"] = min(max(limit, 5), 180)
        warnings.append(
            f"time_limit_min {limit} is outside 5–180; set to {settings['time_limit_min']}"
        )
    return warnings


def _exam_by_rules(db: Session, user: UserRow, text: str, files: list[StoredFileRow]) -> dict:
    low = text.lower()
    folded = _fold(text)
    settings: dict = {}
    if m := re.search(r"(\d{1,3})\s*(?:questions?|câu)", low):
        settings["num_questions"] = int(m[1])
    if m := re.search(r"(\d{1,3})\s*(?:minutes?|mins?|phút)", low):
        settings["time_limit_min"] = int(m[1])
    types = [t for t, rx in TYPE_WORDS if re.search(rx, low)]
    if types:
        settings["types"] = types
    topic_match = TOPIC_RX.search(text)
    topic = topic_match[1].strip() if topic_match else None
    courses = list(db.scalars(select(CourseRow).where(CourseRow.user_id == user.id)))
    course = next((c for c in courses if _fold(c.code) in folded or _fold(c.name) in folded), None)
    chosen = [f.id for f in files if _fold(Path(f.name).stem) in folded]
    if not chosen and course:
        chosen = [f.id for f in files if f.course_id == course.id]
    if not chosen and topic:
        hits = search(db, user.id, topic, top_k=6, file_ids=[f.id for f in files])
        chosen = sorted({h.file_id for h in hits if h.score > 0})
    return {
        "title": (topic or (course.name if course else "Practice exam"))[:120],
        "course_id": course.id if course else None,
        "source_file_ids": chosen,
        "topic": topic,
        "settings": settings,
    }


def parse_exam_request(
    db: Session, user: UserRow, text: str, quiz: bool = False, llm=None
) -> tuple[ExamCreate | None, list[str]]:
    """Exam settings from a chat message, or None when the source is unclear (EXM-15, CHT-06)."""
    files = _ready_files(db, user)
    data = _exam_by_rules(db, user, text, files)
    warnings = _range_warnings(dict(data["settings"]))  # numbers as the student wrote them
    llm = llm or get_llm()
    if files and not quiz:
        file_list = "\n".join(f"- id {f.id}: {f.name}" for f in files)
        courses = "\n".join(
            f"- id {c.id}: {c.code} {c.name}"
            for c in db.scalars(select(CourseRow).where(CourseRow.user_id == user.id))
        )
        request = f"files:\n{file_list}\ncourses:\n{courses}\n\n<message>{text}</message>"
        try:
            parsed = llm.generate_json(load_prompt("parse_exam"), request, ExamCreate)
            data = parsed.model_dump(mode="json")
        except LLMError:
            pass
    allowed = {f.id for f in files}
    data["source_file_ids"] = [i for i in data.get("source_file_ids") or [] if i in allowed]
    settings = dict(data.get("settings") or {})
    if quiz:
        settings = {"num_questions": 5, "types": ["multiple_choice", "true_false"]}
        data["title"] = f"Quiz: {data.get('topic') or data.get('title') or 'practice'}"[:120]
        warnings = []
    _range_warnings(settings)
    if not data["source_file_ids"]:
        return None, warnings
    try:
        exam = ExamCreate.model_validate({**data, "settings": settings})
    except ValueError:
        return None, warnings
    return exam, warnings
