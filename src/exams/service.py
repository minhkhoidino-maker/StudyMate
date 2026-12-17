"""Exam logic: generate, review, practise, verify, take, grade, retry (EXM-01..23, LIB-10).

Questions come from retrieved chunks of the user's files; the LLM writes them, deterministic
checks keep only valid, source-supported ones, and grading of MC/TF/fill-in is pure code.

The loop since schemas v1.5 (docs/ideas.md IDEA-002): a new question is *unverified* and its
answer stays hidden. Practice shows the answer after each question; a question the student saw
and did not report becomes *verified*. The real exam asks only verified questions, reworded.
Every attempt keeps its own copy of the questions, so later edits never change an old result.
"""

import math
import random
import re
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMError, get_llm, load_prompt
from src.books import parsing
from src.books.assets import asset_text, get_asset_for
from src.books.files import looks_like_image
from src.core.config import get_settings
from src.core.errors import AppError
from src.db import utcnow
from src.exams import checks, fallback, from_books, grading, mastery
from src.library.service import readable_file
from src.models.schemas import (
    Answer,
    AnswerCheck,
    AnswerFeedback,
    AnswerLogCreate,
    AnswerProposal,
    AnswerSource,
    AnswerSubmit,
    AttemptMode,
    AttemptPublic,
    AttemptResult,
    AuditBatch,
    AuditVerdict,
    Certainty,
    EssayGrade,
    ExamCreate,
    ExamStatus,
    ExamUpdate,
    FileStatus,
    GeneratedQuestion,
    GeneratedQuestionBatch,
    GradedBy,
    OcrResult,
    Question,
    QuestionCreate,
    QuestionPublic,
    QuestionReport,
    QuestionResolve,
    QuestionReview,
    QuestionStatus,
    QuestionType,
    QuestionUpdate,
    ResolveAction,
    RewordedBatch,
    RubricCriterion,
    RubricScore,
    ShortAnswerGrade,
    Source,
    StarAction,
    WeakExamCreate,
    WhyExplanation,
    WhyRequest,
    WhyText,
)
from src.models.tables import (
    AssetRow,
    AttemptRow,
    ChunkRow,
    CourseRow,
    ExamRow,
    QuestionRow,
    StoredFileRow,
    UserRow,
)
from src.orchestrator.protocols import render_card
from src.retrieval.crossref import find_question_references
from src.retrieval.search import _fold, search
from src.safeguards import protocol_checks as proto_checks
from src.safeguards.policy import dominant_language
from src.safeguards.source_tag import source_tag

WORDS_PER_QUESTION = 150  # EXM-01: fewer words than this per question -> warn
QUESTIONS_PER_CALL = 5
LOW_CONFIDENCE = 0.6  # EXM-09: below this the UI says "check yourself"
TIME_GRACE_S = 60  # timed attempts accept saves this long after the limit (network delay)
LIVES = 3  # EXM-23: a three-lives attempt ends at the third wrong answer
REWORD_PER_CALL = 10  # EXM-18: questions reworded by one LLM call
HISTORY_DAYS = 30  # EXM-20: answers older than this do not make a topic weak

UNVERIFIED = QuestionStatus.unverified.value
VERIFIED = QuestionStatus.verified.value
REPORTED = QuestionStatus.reported.value
REJECTED = QuestionStatus.rejected.value
# What a copied question keeps (duplicate, retry, weak-topic exam)
COPIED = (
    "type",
    "text",
    "options",
    "correct_answer",
    "explanation",
    "topic",
    "source_chunk_id",
    "edited",
    "status",
    "report_reason",
    "original_answer",
    "variants",
    "rubric",
    "asset_id",
    "book_id",
    "difficulty_elo",
    "gen_confidence",
)


def _prompt(name: str) -> str:
    """An exam prompt with the shared exam protocol appended: one place for the quality rules of
    writing, grading and explaining (src/ai/prompts/exam_protocol.md)."""
    return "\n\n---\n\n".join((load_prompt(name), load_prompt("exam_protocol")))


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


def _questions(db: Session, exam_id: int, askable: bool = False) -> list[QuestionRow]:
    query = select(QuestionRow).where(QuestionRow.exam_id == exam_id)
    if askable:  # a dropped question is never asked again (EXM-17)
        query = query.where(QuestionRow.status != REJECTED)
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
        parts.append(source_tag(c.text, id=c.id, file=name, page=c.page))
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
    batch = llm.generate_json(_prompt("generate_questions"), request, GeneratedQuestionBatch)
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


def _supervise_questions(
    llm,
    kept: list[GeneratedQuestion],
    by_id: dict[int, ChunkRow],
    names: dict[int, str],
) -> list[GeneratedQuestion]:
    """Run exam_supervise on questions; keep unchanged if AI unavailable (S18)."""
    if not kept:
        return kept
    out: list[GeneratedQuestion] = []
    system = render_card("exam_supervise")
    for offset in range(0, len(kept), 10):
        chunk_qs = kept[offset : offset + 10]
        q_lines = [
            f'<q id="{i}" type="{q.type.value}" source="{q.source_chunk_id}">\n'
            f"{q.text}\noptions: {q.options}\nkey: {q.correct_answer}\n</q>"
            for i, q in enumerate(chunk_qs, 1)
        ]
        used_chunks = {cid: by_id[cid] for q in chunk_qs if (cid := q.source_chunk_id) in by_id}
        src_block = _source_block(list(used_chunks.values()), names)
        user = f"{chr(10).join(q_lines)}\n\n{src_block}".strip()
        batch, _failed, _how = proto_checks.run_json_card(
            llm,
            system,
            user,
            AuditBatch,
            lambda b, n=len(chunk_qs): proto_checks.check_audit(b, range(1, n + 1)),
        )
        if batch is None:
            out.extend(chunk_qs)
            continue
        by_idx = {item.id: item for item in batch.items}
        audited: list[GeneratedQuestion] = []
        for idx, q in enumerate(chunk_qs, 1):
            item = by_idx.get(idx)
            if item is None or item.verdict == AuditVerdict.ok:
                audited.append(q)
            elif item.verdict == AuditVerdict.fix and item.suggested_answer.strip():
                audited.append(q.model_copy(update={"correct_answer": item.suggested_answer}))
        out.extend(audited or chunk_qs)
    return out


def generate_questions(
    db: Session, chunks: list[ChunkRow], body: ExamCreate
) -> list[GeneratedQuestion]:
    """LLM writes questions from batches of retrieved chunks; checks filter; one retry round,
    then drop. When the AI fails, the questions that already passed are kept and deterministic
    cloze questions fill the rest (EXM-03)."""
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
        for q in fallback.build_questions(passages, wanted, body.settings.types):
            key = checks.dedupe_key(q.text)
            if len(kept) < wanted and key not in seen:
                seen.add(key)
                kept.append(q)
    return _supervise_questions(llm, kept, by_id, names)


def create_exam(db: Session, user: UserRow, body: ExamCreate) -> ExamRow:
    """Check sources, generate questions and save a draft exam (EXM-01..03, EXM-15). Exams from
    Books, assets or a whole Course are made by `from_books` (v2 WP08)."""
    if not body.source_file_ids:
        return from_books.create(db, user, body)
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


# --- Review (EXM-04, EXM-05, EXM-16, LIB-10) ---


def list_exams(db: Session, user: UserRow) -> list[ExamRow]:
    """All exams, newest first (EXM-12, LIB-10)."""
    query = select(ExamRow).where(ExamRow.user_id == user.id)
    return list(db.scalars(query.order_by(ExamRow.created_at.desc(), ExamRow.id.desc())))


def update_exam(db: Session, user: UserRow, exam_id: int, body: ExamUpdate) -> ExamRow:
    """Rename an exam (EXM-04)."""
    exam = owned_exam(db, user, exam_id)
    title = body.title.strip()
    if not title:
        raise AppError("VALIDATION_ERROR", "Exam title cannot be empty", 422)
    exam.title = title[:200]
    db.commit()
    db.refresh(exam)
    return exam


def delete_exam(db: Session, user: UserRow, exam_id: int) -> None:
    """Delete an exam with its questions and attempts (LIB-10)."""
    db.delete(owned_exam(db, user, exam_id))
    db.commit()


def _review(row: QuestionRow) -> QuestionReview:
    """A question as its owner may see it: no answer until it was seen in practice (EXM-16).

    Questions created before schema v1.6 have rubric = NULL in an upgraded local database
    (the column was added without a default); they are read as "no rubric" instead of failing.
    """
    data = {name: getattr(row, name) for name in QuestionReview.model_fields}
    data["rubric"] = data["rubric"] or []
    review = QuestionReview.model_validate(data)
    if row.status == UNVERIFIED:
        return review.model_copy(update={"correct_answer": None, "explanation": None})
    return review


def _must_be_seen(row: QuestionRow) -> None:
    if row.status == UNVERIFIED:
        raise AppError(
            "QUESTION_HIDDEN",
            "Practise this question first: its answer stays hidden until you have seen it",
            409,
        )


def list_questions(db: Session, user: UserRow, exam_id: int) -> list[QuestionReview]:
    """Questions for the owner's review screen; unverified ones without answers (EXM-04, EXM-16)."""
    owned_exam(db, user, exam_id)
    return [_review(row) for row in _questions(db, exam_id)]


def _field_errors(exc: ValueError) -> list[dict]:
    """A Pydantic error as the API's `details` list of {field, msg} (docs/api.md, BUG-17)."""
    errors = exc.errors() if hasattr(exc, "errors") else [{"loc": (), "msg": str(exc)}]
    return [{"field": ".".join(map(str, e["loc"])), "msg": e["msg"]} for e in errors]


def _validated(row: QuestionRow, changes: dict) -> None:
    merged = Question.model_validate(row).model_copy(update=changes)
    try:
        Question.model_validate(merged.model_dump())
    except ValueError as exc:
        raise AppError(
            "VALIDATION_ERROR", "This question is not valid", 422, _field_errors(exc)
        ) from exc
    probe = GeneratedQuestion(
        type=merged.type,
        text=merged.text,
        options=merged.options,
        correct_answer=merged.correct_answer,
        explanation=merged.explanation,
        topic=merged.topic,
        source_chunk_id=0,
    )
    problem = checks.structure_problem(probe)
    if problem:
        raise AppError("VALIDATION_ERROR", f"This question is not valid: {problem}", 422)


def _apply(row: QuestionRow, changes: dict) -> None:
    """Write validated changes; a new answer keeps the AI's first one, new wording drops the
    reworded texts made from the old one (EXM-17, EXM-18)."""
    new_answer = changes.get("correct_answer", row.correct_answer)
    if new_answer != row.correct_answer and row.original_answer is None:
        if row.source_chunk_id is not None:  # written by the AI, not by the student
            row.original_answer = row.correct_answer
    if any(f in changes and changes[f] != getattr(row, f) for f in ("text", "options")):
        row.variants = []
    if new_answer != row.correct_answer:
        row.variants = []
    if any(f in changes for f in ("text", "options", "correct_answer", "explanation")):
        row.why_cache = {}  # explanations written for the old wording or answer
    for field, value in changes.items():
        setattr(row, field, value)
    row.edited = True


def update_question(
    db: Session, user: UserRow, question_id: int, body: QuestionUpdate
) -> QuestionReview:
    """Edit a question the student has already seen; it is marked edited (EXM-04, EXM-16)."""
    row = _owned_question(db, user, question_id)
    _must_be_seen(row)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    _validated(row, changes)
    _apply(row, changes)
    db.commit()
    return _review(row)


def delete_question(db: Session, user: UserRow, question_id: int) -> None:
    """Remove one question (EXM-04)."""
    row = _owned_question(db, user, question_id)
    exam = db.get(ExamRow, row.exam_id)
    db.delete(row)
    _rerate(db, user, exam)
    db.commit()


def add_question(db: Session, user: UserRow, exam_id: int, body: QuestionCreate) -> QuestionReview:
    """Write an own question: same checks, no source rule; the author knows the answer, so it
    starts verified (EXM-05, EXM-16)."""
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
        status=VERIFIED,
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
        raise AppError(
            "VALIDATION_ERROR", "This question is not valid", 422, _field_errors(exc)
        ) from exc
    db.add(row)
    db.commit()
    return _review(row)


def regenerate_question(db: Session, user: UserRow, question_id: int) -> QuestionReview:
    """Write a new question from the same source passage; it starts unverified (EXM-04)."""
    row = _owned_question(db, user, question_id)
    exam = db.get(ExamRow, row.exam_id)
    chunk = db.get(ChunkRow, row.source_chunk_id) if row.source_chunk_id else None
    asset = _source_asset(db, user, row) if chunk is None else None
    if chunk is None and asset is None:
        raise AppError("NOT_FOUND", "The source of this question was deleted", 404)
    if asset is not None:
        _replace(row, from_books.another(db, user, asset, row, _questions(db, exam.id)))
        _rerate(db, user, exam)
        db.commit()
        return _review(row)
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
    _replace(row, new.model_dump(mode="json"))
    db.commit()
    return _review(row)


def _replace(row: QuestionRow, values: dict) -> None:
    """Put a new, unseen question in the place of this one."""
    for field, value in values.items():
        setattr(row, field, value)
    row.edited = False
    row.status = UNVERIFIED
    row.report_reason = None
    row.original_answer = None
    row.variants = []
    row.why_cache = {}


def _rerate(db: Session, user: UserRow, exam: ExamRow | None) -> None:
    """The questions or their answers changed: work out the level and star value again (A09)."""
    if exam is not None:
        db.flush()
        from_books.rate(db, user, exam)


def publish_exam(db: Session, user: UserRow, exam_id: int) -> ExamRow:
    """Mark the exam ready to take; empty exams are refused (EXM-04)."""
    exam = owned_exam(db, user, exam_id)
    if not _questions(db, exam.id, askable=True):
        raise AppError("EXAM_EMPTY", "Add at least one question first", 409)
    exam.status = ExamStatus.ready.value
    db.commit()
    return exam


def _exam_of(
    db: Session,
    user: UserRow,
    title: str,
    questions: list[QuestionRow],
    course_id: int | None,
    source_file_ids: list[int],
    settings: dict,
    topic: str | None,
) -> ExamRow:
    """A ready exam made of copies of existing questions (LIB-10, EXM-11, EXM-20)."""
    copy = ExamRow(
        user_id=user.id,
        course_id=course_id,
        title=title[:120],
        status=ExamStatus.ready.value,
        source_file_ids=source_file_ids,
        settings={**settings, "num_questions": max(5, min(50, len(questions)))},
        topic=topic,
    )
    db.add(copy)
    db.flush()
    for position, q in enumerate(questions):
        data = {field: getattr(q, field) for field in COPIED}
        data["options"] = list(q.options or [])
        data["variants"] = list(q.variants or [])
        data["rubric"] = list(q.rubric or [])
        db.add(QuestionRow(exam_id=copy.id, position=position, **data))
    _rerate(db, user, copy)
    db.commit()
    return copy


def _copy_exam(
    db: Session, user: UserRow, exam: ExamRow, title: str, questions: list[QuestionRow]
) -> ExamRow:
    return _exam_of(
        db,
        user,
        title,
        questions,
        exam.course_id,
        list(exam.source_file_ids),
        dict(exam.settings),
        exam.topic,
    )


def duplicate_exam(db: Session, user: UserRow, exam_id: int) -> ExamRow:
    """Copy an exam with every question that can still be asked (LIB-10)."""
    exam = owned_exam(db, user, exam_id)
    questions = _questions(db, exam.id, askable=True)
    label = "bản sao" if user.language == "vi" else "copy"  # the copy is named in the UI language
    return _copy_exam(db, user, exam, f"{exam.title} ({label})", questions)


# --- Taking an exam (EXM-06, EXM-07, EXM-16, EXM-18, EXM-23) ---


def _reword(db: Session, rows: list[QuestionRow]) -> None:
    """Give each question one reworded text for the real exam (EXM-18).

    One LLM call rewords up to REWORD_PER_CALL questions. A reworded text is kept only when it
    passes checks.reword_problem; it is stored on the question, so later exams reuse it without
    another call. When the AI is down the exam simply asks the original wording.
    """
    need = [row for row in rows if not row.variants]
    if not need:
        return
    llm = get_llm()
    prompt = _prompt("reword_questions")
    for start in range(0, len(need), REWORD_PER_CALL):
        batch = need[start : start + REWORD_PER_CALL]
        request = "\n".join(
            f'<question id="{row.id}" type="{row.type}">{row.text}</question>' for row in batch
        )
        try:
            result = llm.generate_json(prompt, request, RewordedBatch)
        except LLMError:
            return
        texts = {item.id: item.text.strip() for item in result.questions}
        for row in batch:
            text = texts.get(row.id, "")
            problem = checks.reword_problem(
                row.text, text, QuestionType(row.type), row.correct_answer
            )
            if text and problem is None:
                row.variants = [text]


def _asked(rows: list[QuestionRow], mode: AttemptMode, seed: int) -> list[dict]:
    """The copy of the questions one attempt asks (EXM-16).

    Practice keeps the exam's order and wording. The real exam uses a reworded text when one
    exists and shuffles the options; the real exam and three-lives shuffle the order. The seed
    is the attempt id, so reopening an attempt shows the same paper.
    """
    rng = random.Random(seed)
    asked = []
    for row in rows:
        q = Question.model_validate(row).model_copy(update={"variants": []})
        if mode == AttemptMode.exam:
            if row.variants:
                q = q.model_copy(update={"text": rng.choice(list(row.variants))})
            if q.type == QuestionType.multiple_choice:
                options = list(q.options)
                rng.shuffle(options)
                q = q.model_copy(update={"options": options})
        asked.append(q)
    if mode != AttemptMode.practice:
        rng.shuffle(asked)
    return [
        q.model_copy(update={"position": position}).model_dump(mode="json")
        for position, q in enumerate(asked)
    ]


def _asked_questions(db: Session, attempt: AttemptRow) -> list[Question]:
    """The attempt's own questions; attempts made before v1.5 fall back to the live ones."""
    if attempt.questions:
        return [Question.model_validate(q) for q in attempt.questions]
    return [Question.model_validate(q) for q in _questions(db, attempt.exam_id)]


def _answers(attempt: AttemptRow) -> dict[int, Answer]:
    return {a["question_id"]: Answer.model_validate(a) for a in attempt.answers or []}


def _store(attempt: AttemptRow, answers: dict[int, Answer]) -> None:
    ordered = sorted(answers.values(), key=lambda a: a.question_id)
    attempt.answers = [a.model_dump() for a in ordered]


def _in_order(questions: list[Question], answers: dict[int, Answer]) -> list[Answer]:
    """Answers in the order the questions were asked."""
    return [answers[q.id] for q in questions if q.id in answers]


def start_attempt(
    db: Session, user: UserRow, exam_id: int, mode: AttemptMode = AttemptMode.practice
) -> AttemptRow:
    """Start an attempt in one mode, or resume the unfinished one of that mode.

    Practice and three-lives ask every question that was not dropped. The real exam asks only
    verified questions, reworded, and needs at least one. Starting also publishes a draft
    (EXM-06, EXM-07, EXM-16, EXM-18, EXM-23).
    """
    exam = owned_exam(db, user, exam_id)
    rows = _questions(db, exam.id, askable=True)
    if not rows:
        raise AppError("EXAM_EMPTY", "This exam has no questions", 409)
    open_attempt = db.scalar(
        select(AttemptRow).where(
            AttemptRow.exam_id == exam.id,
            AttemptRow.user_id == user.id,
            AttemptRow.mode == mode.value,
            AttemptRow.submitted_at.is_(None),
        )
    )
    if open_attempt is not None:
        if not _expired(db, open_attempt):
            return open_attempt
        _close(db, open_attempt)
    if mode == AttemptMode.exam:
        rows = [row for row in rows if row.status == VERIFIED]
        if not rows:
            raise AppError(
                "NOT_VERIFIED",
                "Practise this exam first: the real exam only asks questions you have verified",
                409,
            )
        _reword(db, rows)
    attempt = AttemptRow(exam_id=exam.id, user_id=user.id, mode=mode.value, answers=[])
    db.add(attempt)
    db.flush()  # the id seeds the shuffle
    attempt.questions = _asked(rows, mode, attempt.id)
    exam.status = ExamStatus.ready.value
    db.commit()
    return attempt


def attempt_questions(db: Session, user: UserRow, attempt_id: int) -> list[QuestionPublic]:
    """The attempt's questions without answers or explanations (EXM-06)."""
    attempt = owned_attempt(db, user, attempt_id)
    return [QuestionPublic.model_validate(q) for q in _asked_questions(db, attempt)]


def revealed_questions(db: Session, user: UserRow, attempt_id: int) -> list[Question]:
    """Full questions whose answer is already graded in this attempt, so a resumed practice
    can show its feedback again (EXM-16)."""
    attempt = owned_attempt(db, user, attempt_id)
    answers = _answers(attempt)
    return [
        q
        for q in _asked_questions(db, attempt)
        if q.id in answers and answers[q.id].correct is not None
    ]


def _expired(db: Session, attempt: AttemptRow) -> bool:
    if attempt.mode != AttemptMode.exam.value:  # only the real exam is timed (EXM-18)
        return False
    limit = (db.get(ExamRow, attempt.exam_id).settings or {}).get("time_limit_min")
    if not limit:
        return False
    deadline = attempt.started_at + timedelta(minutes=limit, seconds=TIME_GRACE_S)
    return utcnow() > deadline


def _open_attempt(db: Session, user: UserRow, attempt_id: int) -> AttemptRow:
    attempt = owned_attempt(db, user, attempt_id)
    if attempt.submitted_at is not None:
        raise AppError("ATTEMPT_SUBMITTED", "This attempt is already submitted", 409)
    if _expired(db, attempt):
        _close(db, attempt)
        db.commit()
        raise AppError("ATTEMPT_SUBMITTED", "Time is up; your answers were submitted", 409)
    return attempt


def _locked() -> AppError:
    return AppError("ANSWER_LOCKED", "This answer was already checked and cannot change", 409)


def _certainty(body: AnswerSubmit) -> Certainty | None:
    """Sure / Not sure / Don't know; the older `sure` mark is understood too (A21)."""
    if body.certainty is not None or body.sure is None:
        return body.certainty
    return Certainty.sure if body.sure else Certainty.not_sure


def _sure(body: AnswerSubmit) -> bool | None:
    mark = _certainty(body)
    return None if mark is None else mark == Certainty.sure


def save_answer(db: Session, user: UserRow, attempt_id: int, body: AnswerSubmit) -> AttemptRow:
    """Autosave one answer; timed attempts close when time is up; an answer that was already
    checked in practice is locked (EXM-06, EXM-07, EXM-16)."""
    attempt = _open_attempt(db, user, attempt_id)
    if body.question_id not in {q.id for q in _asked_questions(db, attempt)}:
        raise AppError("NOT_FOUND", "Question not found", 404)
    answers = _answers(attempt)
    previous = answers.get(body.question_id)
    if previous is not None and previous.correct is not None:
        raise _locked()
    answers[body.question_id] = Answer(
        question_id=body.question_id,
        answer=body.answer,
        flagged=body.flagged,
        sure=_sure(body),
        certainty=_certainty(body),
        time_ms=body.time_ms,
        reported=previous.reported if previous else False,
        hidden_options=previous.hidden_options if previous else [],
    )
    _store(attempt, answers)
    db.commit()
    return attempt


# --- Grading (EXM-08, EXM-09, EXM-16) ---


def _no_answer(question: Question, answer: str) -> Answer:
    return Answer(
        question_id=question.id,
        answer=answer,
        correct=False,
        credit=0,
        grade_confidence=1.0,
        grade_reason="No answer",
        graded_by=GradedBy.rules,
    )


def _rule_reason(credit: float, share: float, vietnamese: bool) -> str:
    if vietnamese:
        if credit == 1:
            return f"Có đủ các ý chính của đáp án mẫu ({share:.0%} từ khóa)."
        return f"Thiếu gần hết ý chính của đáp án mẫu ({share:.0%} từ khóa)."
    if credit == 1:
        return f"Covers the key ideas of the reference answer ({share:.0%} of key words)."
    return f"Misses most key ideas of the reference answer ({share:.0%} of key words)."


def grade_short_answer(question: Question, answer: str) -> Answer:
    """Rules first, the AI only for unclear cases, keyword overlap when the AI is down (EXM-09).

    Clear cases (the exact answer, nearly all key words, or almost none) are graded by code with
    no AI call. Partial matches, a negation on one side only, or a missing number go to the AI.
    """
    if not answer.strip():
        return _no_answer(question, answer)
    vietnamese = grading.is_vietnamese(question.text + question.correct_answer)
    credit, share = grading.rule_grade(question.correct_answer, answer)
    if credit is not None:
        return Answer(
            question_id=question.id,
            answer=answer,
            correct=credit == 1,
            credit=credit,
            grade_confidence=grading.RULE_CONFIDENCE,
            grade_reason=_rule_reason(credit, share, vietnamese),
            graded_by=GradedBy.rules,
        )
    request = (
        f"<question>{question.text}</question>\n"
        f"<reference>{question.correct_answer}</reference>\n"
        f"<student_answer>{answer}</student_answer>"
    )
    try:
        grade = get_llm().generate_json(_prompt("grade_short_answer"), request, ShortAnswerGrade)
        credit = min((0, 0.5, 1), key=lambda step: abs(step - grade.credit))
        reason, confidence, by = grade.reason, grade.confidence, GradedBy.ai
    except LLMError:
        credit = 1 if share >= 0.8 else 0.5 if share >= 0.5 else 0
        reason = f"Keyword match with the reference answer: {share:.0%}"
        confidence, by = 0.3, GradedBy.fallback  # always "check yourself" without the AI
    return Answer(
        question_id=question.id,
        answer=answer,
        correct=credit == 1,
        credit=credit,
        grade_confidence=confidence,
        grade_reason=reason,
        graded_by=by,
    )


def _essay_request(question: Question, rubric: list[RubricCriterion], answer: str) -> str:
    criteria = "\n".join(f"- {c.name} ({c.weight}%)" for c in rubric)
    return (
        f"<question>{question.text}</question>\n"
        f"<model_answer>{question.correct_answer}</model_answer>\n"
        f"<rubric>\n{criteria}\n</rubric>\n"
        f"<student_answer>{answer}</student_answer>"
    )


def _matched_scores(rubric: list[RubricCriterion], scores: list[RubricScore]) -> list[RubricScore]:
    """The AI's scores in rubric order; a criterion it skipped scores 0 (EXM-24)."""
    by_name = {grading.normalize(s.name): s for s in scores}
    matched = []
    for criterion in rubric:
        score = by_name.get(grading.normalize(criterion.name))
        matched.append(
            RubricScore(
                name=criterion.name,
                score=score.score if score else 0,
                comment=score.comment if score else "",
            )
        )
    return matched


def grade_essay(question: Question, answer: str) -> Answer:
    """Grade an essay by its rubric: the AI scores each criterion, code adds them up by weight
    and checks the result against key-word coverage of the model answer (EXM-24).

    A big gap between the two lowers the confidence, so the UI says "check yourself". Without the
    AI the grade is the coverage alone, with low confidence.
    """
    if not answer.strip():
        return _no_answer(question, answer)
    vietnamese = grading.is_vietnamese(question.text + question.correct_answer)
    rubric = question.rubric or grading.default_rubric(vietnamese)
    share = grading.coverage(question.correct_answer, answer)
    # The card and _rules.md already carry the rubric rules; exam_protocol.md would push the prompt
    # over small free-tier limits (Groq 8000 tokens/minute). Hard tier, with fallback to the chain.
    grade_prompt = render_card("exam_grade_essay")
    grade, _failed, _how = proto_checks.run_json_card(
        get_llm(tier="hard"),
        grade_prompt,
        _essay_request(question, rubric, answer),
        EssayGrade,
        lambda g: proto_checks.check_essay_grade(g, rubric, answer),
    )
    if grade is None:
        credit = grading.to_step(share)
        reason = (
            f"Chưa có AI: chấm theo từ khóa của bài mẫu ({share:.0%}). Hãy tự xem lại."
            if vietnamese
            else f"No AI: graded by key words of the model answer ({share:.0%}). Check yourself."
        )
        return Answer(
            question_id=question.id,
            answer=answer,
            correct=credit == 1,
            credit=credit,
            grade_confidence=0.3,
            grade_reason=reason,
            graded_by=GradedBy.fallback,
        )
    scores = _matched_scores(rubric, grade.scores)
    credit = grading.weighted_credit(rubric, scores)
    confidence = proto_checks.essay_confidence(grade, answer, question.correct_answer, share)
    if abs(credit - share) > grading.ESSAY_GAP:
        confidence = min(confidence, LOW_CONFIDENCE - 0.1)
    return Answer(
        question_id=question.id,
        answer=answer,
        correct=credit == 1,
        credit=credit,
        grade_confidence=confidence,
        grade_reason=grade.reason,
        graded_by=GradedBy.ai,
        rubric_scores=scores,
    )


def _grade(question: Question, given: Answer) -> Answer:
    """Grade one answer, keeping the student's own marks (flag, sure, reported). "Don't know" is
    wrong without grading what was typed (A21)."""
    if given.certainty == Certainty.dont_know:
        graded = _no_answer(question, given.answer)
    elif question.type == QuestionType.short_answer:
        graded = grade_short_answer(question, given.answer)
    elif question.type == QuestionType.essay:
        graded = grade_essay(question, given.answer)
    else:
        credit = grading.grade_objective(question, given.answer)
        graded = Answer(
            question_id=question.id, answer=given.answer, correct=credit == 1, credit=credit
        )
    return graded.model_copy(
        update={
            "flagged": given.flagged,
            "sure": given.sure,
            "certainty": given.certainty,
            "time_ms": given.time_ms,
            "reported": given.reported,
            "hidden_options": given.hidden_options,
        }
    )


def _mark_seen(db: Session, question_ids: list[int]) -> None:
    """The student has now seen these answers: unverified questions become verified (EXM-16)."""
    if not question_ids:
        return
    rows = db.scalars(
        select(QuestionRow).where(
            QuestionRow.id.in_(question_ids), QuestionRow.status == UNVERIFIED
        )
    )
    for row in rows:
        row.status = VERIFIED


def _log_answers(db: Session, attempt: AttemptRow, counted: list[Answer]) -> None:
    """Every answer that counts goes through the one door for graded answers (S7, A08)."""
    from src.practice.answers import record_answer  # practice imports the Books, which need exams

    user = db.get(UserRow, attempt.user_id)
    live = {row.id for row in _questions(db, attempt.exam_id)}
    for answer in counted:
        if answer.question_id in live:
            data = AnswerLogCreate(
                source=AnswerSource.exam,
                question_id=answer.question_id,
                attempt_id=attempt.id,
                answer=answer.answer[:20_000],
                credit=answer.credit,
                grade_confidence=1 if answer.grade_confidence is None else answer.grade_confidence,
                certainty=answer.certainty,
                time_ms=answer.time_ms,
            )
            record_answer(db, user, data, commit=False)
    _rerate(db, user, db.get(ExamRow, attempt.exam_id))


def _award_stars(db: Session, attempt: AttemptRow, asked: int) -> None:
    """Stars for finishing the exam: its star value times the score (A15)."""
    from src.progress import stars  # progress imports the exams

    questions = len(_questions(db, attempt.exam_id, askable=True))
    done = {"attempt_id": attempt.id, "asked": asked, "questions": questions}
    stars.award(db, db.get(UserRow, attempt.user_id), StarAction.exam_finished, done)


def _close(db: Session, attempt: AttemptRow) -> None:
    """Grade what is not graded yet, store the score and close the attempt (EXM-08).

    A three-lives attempt keeps only the questions it reached. Reported questions stay in the
    answers but not in the score (EXM-17).
    """
    answers = _answers(attempt)
    graded: dict[int, Answer] = {}
    for q in _asked_questions(db, attempt):
        given = answers.get(q.id)
        if given is not None and given.correct is not None:
            graded[q.id] = given  # already checked in practice
        elif attempt.mode != AttemptMode.survival.value:
            graded[q.id] = _grade(q, given or Answer(question_id=q.id))
    _store(attempt, graded)
    counted = grading.counted(list(graded.values()))
    attempt.score = grading.score_percent(counted, len(counted))
    attempt.submitted_at = utcnow()
    from src.progress import study_time  # progress imports the exams

    study_time.on_exam(db, attempt)  # A22
    _mark_seen(db, list(graded))
    _log_answers(db, attempt, counted)
    _award_stars(db, attempt, len(counted))


def check_answer(db: Session, user: UserRow, attempt_id: int, body: AnswerSubmit) -> AnswerFeedback:
    """Practice and three-lives: grade one answer now, lock it and show the full question.

    Seeing the answer verifies the question unless the student reports it. A three-lives
    attempt closes itself at the third wrong answer or after the last question
    (EXM-16, EXM-23).
    """
    attempt = _open_attempt(db, user, attempt_id)
    if attempt.mode == AttemptMode.exam.value:
        raise AppError("NO_FEEDBACK", "The real exam shows the answers after you submit", 409)
    questions = _asked_questions(db, attempt)
    question = next((q for q in questions if q.id == body.question_id), None)
    if question is None:
        raise AppError("NOT_FOUND", "Question not found", 404)
    if not body.answer.strip() and body.certainty != Certainty.dont_know:
        raise AppError("VALIDATION_ERROR", "Answer the question before checking it", 422)
    answers = _answers(attempt)
    previous = answers.get(question.id)
    if previous is not None and previous.correct is not None:
        raise _locked()
    given = Answer(
        question_id=question.id,
        answer=body.answer,
        flagged=body.flagged,
        sure=_sure(body),
        certainty=_certainty(body),
        time_ms=body.time_ms,
        reported=previous.reported if previous else False,
        hidden_options=previous.hidden_options if previous else [],
    )
    answers[question.id] = _grade(question, given)
    _store(attempt, answers)
    _mark_seen(db, [question.id])
    lives = None
    if attempt.mode == AttemptMode.survival.value:
        checked = [a for a in answers.values() if a.correct is not None]
        lives = grading.lives_left(checked, LIVES)
        if lives == 0 or len(checked) == len(questions):
            _close(db, attempt)
    db.commit()
    return AnswerFeedback(
        attempt=AttemptPublic.model_validate(attempt), question=question, lives_left=lives
    )


PHOTO_TYPES = {"image/png", "image/jpeg", "image/webp"}
MAX_PHOTO_MB = 8
MAX_FILE_ANSWER_CHARS = 7500
_DOC_ANSWER_TYPES = {"pdf", "docx", "pptx", "odt", "odp", "xlsx", "csv", "ipynb"}
_PLAIN_ANSWER_TYPES = {"txt", "md", "markdown", "log", "tex"}
_CODE_ANSWER_LANGS = {
    "py": "python",
    "cpp": "cpp",
    "cc": "cpp",
    "cxx": "cpp",
    "c": "c",
    "h": "cpp",
    "hpp": "cpp",
    "js": "javascript",
    "ts": "typescript",
    "tsx": "tsx",
    "jsx": "jsx",
    "java": "java",
    "cs": "csharp",
    "go": "go",
    "rs": "rust",
    "kt": "kotlin",
    "php": "php",
    "rb": "ruby",
    "sh": "bash",
    "sql": "sql",
    "html": "html",
    "css": "css",
    "json": "json",
    "yaml": "yaml",
    "yml": "yaml",
}


def read_answer_photo(
    db: Session, user: UserRow, attempt_id: int, question_id: int, data: bytes, mime_type: str
) -> OcrResult:
    """Read a photo of a handwritten essay answer into text the student can check and correct
    before grading (EXM-25). Nothing is saved; the photo goes to the AI only for this call."""
    attempt = _open_attempt(db, user, attempt_id)
    question = next((q for q in _asked_questions(db, attempt) if q.id == question_id), None)
    if question is None:
        raise AppError("NOT_FOUND", "Question not found", 404)
    if question.type != QuestionType.essay:
        raise AppError("VALIDATION_ERROR", "Photos are for essay questions", 422)
    clean_mime = "image/jpeg" if mime_type == "image/jpg" else mime_type
    if clean_mime not in PHOTO_TYPES or not looks_like_image(data):
        raise AppError("UNSUPPORTED_FILE", "Use a PNG, JPG or WEBP photo", 415)
    if len(data) > MAX_PHOTO_MB * 1024 * 1024:
        raise AppError("FILE_TOO_LARGE", f"Photos up to {MAX_PHOTO_MB} MB", 413)
    try:
        reader = get_llm(vision=True)  # Gemini, then the hard tier when configured (LIB-15)
        return reader.read_image(load_prompt("read_handwriting"), data, clean_mime, OcrResult)
    except LLMError as exc:
        raise AppError(
            "AI_UNAVAILABLE", "Reading a photo needs the AI; type the answer", 503
        ) from exc


def read_answer_file(
    db: Session, user: UserRow, attempt_id: int, question_id: int, data: bytes, filename: str
) -> OcrResult:
    """Extract editable text/code from an uploaded essay answer file; saves nothing."""
    attempt = _open_attempt(db, user, attempt_id)
    question = next((q for q in _asked_questions(db, attempt) if q.id == question_id), None)
    if question is None:
        raise AppError("NOT_FOUND", "Question not found", 404)
    if question.type != QuestionType.essay:
        raise AppError("VALIDATION_ERROR", "File uploads are for essay questions", 422)
    if len(data) > MAX_PHOTO_MB * 1024 * 1024:
        raise AppError("FILE_TOO_LARGE", f"Files up to {MAX_PHOTO_MB} MB", 413)

    safe_name = Path(filename or "").name or "answer.txt"
    ext = Path(safe_name).suffix.lower().lstrip(".")
    supported = _DOC_ANSWER_TYPES | _PLAIN_ANSWER_TYPES | set(_CODE_ANSWER_LANGS)
    if ext not in supported:
        raise AppError("UNSUPPORTED_FILE", f"Unsupported answer file type: .{ext or '?'}", 415)

    text = ""
    if ext in _DOC_ANSWER_TYPES:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir) / safe_name
            tmp_path.write_bytes(data)
            try:
                if ext == "ipynb":
                    lang, cells = parsing.notebook_cells(tmp_path)
                    blocks = [
                        f"```{lang}\n{src}\n```" if kind == "code" else src
                        for kind, src in cells
                    ]
                    text = "\n\n".join(blocks)
                else:
                    pages = parsing.extract_pages(tmp_path, ext)
                    text = "\n\n".join(p.strip() for p in pages if p and p.strip())
            except Exception as exc:
                raise AppError("UNSUPPORTED_FILE", f"Could not read .{ext} file", 415) from exc
    else:
        if b"\x00" in data:
            raise AppError("UNSUPPORTED_FILE", "Binary content is not allowed in text files", 415)
        raw = data.decode("utf-8", errors="replace").replace("\r\n", "\n").strip()
        lang = _CODE_ANSWER_LANGS.get(ext)
        if lang and raw:
            text = f"**{safe_name}**\n```{lang}\n{raw}\n```"
        else:
            text = raw

    text = text.strip()
    if len(text) > MAX_FILE_ANSWER_CHARS:
        text = text[:MAX_FILE_ANSWER_CHARS].rstrip()
        if text.count("```") % 2 == 1:
            text += "\n```"
    return OcrResult(text=text, confidence=1.0 if text else 0.0)


def submit_attempt(db: Session, user: UserRow, attempt_id: int) -> AttemptResult:
    """Grade every question and store the score (EXM-08, EXM-09)."""
    attempt = owned_attempt(db, user, attempt_id)
    if attempt.submitted_at is None:
        _close(db, attempt)
        db.commit()
    return attempt_result(db, user, attempt.id)


def _earlier(db: Session, attempt: AttemptRow) -> list[AttemptRow]:
    """Submitted attempts of the same exam and mode before this one, oldest first."""
    return list(
        db.scalars(
            select(AttemptRow)
            .where(
                AttemptRow.exam_id == attempt.exam_id,
                AttemptRow.user_id == attempt.user_id,
                AttemptRow.mode == attempt.mode,
                AttemptRow.submitted_at.is_not(None),
                AttemptRow.submitted_at < attempt.submitted_at,
            )
            .order_by(AttemptRow.submitted_at)
        )
    )


def attempt_result(db: Session, user: UserRow, attempt_id: int) -> AttemptResult:
    """Score, per-topic results, answers with explanations, earlier scores, the sure/guess
    matrix and the lives left (EXM-08, EXM-10, EXM-19, EXM-23; the streak went in v2, D20)."""
    attempt = owned_attempt(db, user, attempt_id)
    if attempt.submitted_at is None:
        raise AppError("ATTEMPT_NOT_SUBMITTED", "Submit the attempt to see results", 409)
    answers = _answers(attempt)
    questions = [q for q in _asked_questions(db, attempt) if q.id in answers]
    ordered = _in_order(questions, answers)
    counted = grading.counted(ordered)
    counted_ids = {a.question_id for a in counted}
    earlier = _earlier(db, attempt)
    survival = attempt.mode == AttemptMode.survival.value
    return AttemptResult(
        attempt=AttemptPublic.model_validate(attempt),
        questions=questions,
        topic_scores=grading.topic_scores([q for q in questions if q.id in counted_ids], counted),
        time_taken_s=int((attempt.submitted_at - attempt.started_at).total_seconds()),
        previous_scores=[old.score for old in earlier if old.score is not None],
        certainty=grading.certainty_matrix(ordered),
        lives_left=grading.lives_left(ordered, LIVES) if survival else None,
    )


def list_attempts(db: Session, user: UserRow, exam_id: int | None) -> list[AttemptRow]:
    """Attempt history, newest first; a timed attempt left open past its limit is closed here,
    so it shows up with its score instead of staying "in progress" forever (EXM-12)."""
    query = select(AttemptRow).where(AttemptRow.user_id == user.id)
    if exam_id is not None:
        query = query.where(AttemptRow.exam_id == exam_id)
    rows = list(db.scalars(query.order_by(AttemptRow.started_at.desc(), AttemptRow.id.desc())))
    stale = [row for row in rows if row.submitted_at is None and _expired(db, row)]
    for row in stale:
        _close(db, row)
    if stale:
        db.commit()
    return rows


def retry_wrong(db: Session, user: UserRow, attempt_id: int) -> ExamRow:
    """Short shuffled exam of the questions missed in an attempt (EXM-11)."""
    attempt = owned_attempt(db, user, attempt_id)
    if attempt.submitted_at is None:
        raise AppError("ATTEMPT_NOT_SUBMITTED", "Submit the attempt first", 409)
    missed = {
        a["question_id"]
        for a in attempt.answers
        if a.get("credit", 0) < 1 and not a.get("reported")
    }
    questions = [q for q in _questions(db, attempt.exam_id, askable=True) if q.id in missed]
    if not questions:
        raise AppError("EXAM_EMPTY", "No wrong answers to retry", 409)
    random.Random(attempt.id).shuffle(questions)  # seeded: the same attempt gives the same order
    exam = db.get(ExamRow, attempt.exam_id)
    return _copy_exam(db, user, exam, f"Retry: {exam.title}", questions)


# --- Report, re-check and fix a question (EXM-17, EXM-21) ---


def _answer_key(row: QuestionRow, proposed: str) -> str:
    """The proposed answer in the exact form this question stores, or 422 (EXM-17)."""
    if row.type == QuestionType.multiple_choice.value:
        wanted = grading.normalize(proposed)
        match = next((o for o in row.options if grading.normalize(o) == wanted), None)
        if match is None:
            raise AppError("VALIDATION_ERROR", "The answer must be one of the options", 422)
        return match
    if row.type == QuestionType.true_false.value:
        value = grading.normalize(proposed)
        if value not in ("true", "false"):
            raise AppError("VALIDATION_ERROR", "The answer must be true or false", 422)
        return value
    return proposed.strip()


def _same_answer(row: QuestionRow, answer: str) -> bool:
    if row.type in (QuestionType.short_answer.value, QuestionType.essay.value):
        return checks.support_ratio(row.correct_answer, answer) >= 0.6
    accepted = [grading.normalize(a) for a in row.correct_answer.split("|")]
    return grading.normalize(answer) in accepted


def _passage(db: Session, row: QuestionRow) -> ChunkRow | None:
    return db.get(ChunkRow, row.source_chunk_id) if row.source_chunk_id else None


def _source_asset(db: Session, user: UserRow, row: QuestionRow) -> AssetRow | None:
    """The asset a question was made from, when the student can still open it."""
    try:
        return get_asset_for(db, user, row.asset_id) if row.asset_id else None
    except AppError:
        return None


def _source_text(db: Session, user: UserRow, row: QuestionRow) -> tuple[str, str] | None:
    """(passage, the same passage tagged for the AI) behind a question: its file passage, or the
    part of its asset around the sentence that carries the answer (never the whole asset)."""
    chunk = _passage(db, row)
    if chunk is not None:
        file = db.get(StoredFileRow, chunk.file_id)
        name = file.name if file else ""
        return chunk.text, source_tag(chunk.text, id=chunk.id, file=name, page=chunk.page)
    asset = _source_asset(db, user, row)
    if asset is None:
        return None
    answer = "" if row.type == QuestionType.true_false.value else row.correct_answer.split("|")[0]
    text = checks.around(asset_text(asset), row.explanation or row.text, answer)
    return text, source_tag(text, id=asset.id, file=asset.title)


def _supported(row: QuestionRow, answer: str, passage: str) -> bool:
    probe = GeneratedQuestion(
        type=row.type,
        text=row.text,
        options=list(row.options or []),
        correct_answer=answer,
        explanation="",
        topic="",
        source_chunk_id=0,
    )
    return checks.is_supported(probe, passage)


def _no_marks(text: str) -> str:
    """A source sentence as the student reads it: no Markdown bold or italic stars."""
    return re.sub(r"\*\*|__", "", text)


def question_source(db: Session, user: UserRow, question_id: int) -> Source:
    """File, page and the one sentence of the passage that carries the answer (EXM-21)."""
    row = _owned_question(db, user, question_id)
    _must_be_seen(row)
    chunk = _passage(db, row)
    asset = _source_asset(db, user, row) if chunk is None else None
    if asset is not None:
        answer = (
            "" if row.type == QuestionType.true_false.value else row.correct_answer.split("|")[0]
        )
        return Source(
            file_id=None,
            file_name=asset.title,
            page=1,
            chunk_id=None,
            score=1.0,
            snippet=_no_marks(
                checks.best_sentence(asset_text(asset), row.explanation or row.text, answer)
            ),
            asset_id=asset.id,
            book_id=asset.book_id,
        )
    if chunk is None:
        raise AppError("NOT_FOUND", "The source of this question was deleted", 404)
    file = readable_file(db, user, chunk.file_id)
    answer = "" if row.type == QuestionType.true_false.value else row.correct_answer.split("|")[0]
    return Source(
        file_id=file.id,
        file_name=file.name,
        page=chunk.page,
        chunk_id=chunk.id,
        score=1.0,
        snippet=checks.best_sentence(chunk.text, row.text, answer),
    )


def question_references(
    db: Session, user: UserRow, question_id: int, limit: int = 3
) -> list[Source]:
    """Smart cross-references from a seen question to matching lecture pages (EXM-21, LIB-06)."""
    row = _owned_question(db, user, question_id)
    _must_be_seen(row)
    exam = db.get(ExamRow, row.exam_id)
    primary_chunk = _passage(db, row)
    primary_file: StoredFileRow | None = None
    if primary_chunk is not None:
        try:
            primary_file = readable_file(db, user, primary_chunk.file_id)
        except AppError:
            primary_file = None
    answer = "" if row.type == QuestionType.true_false.value else row.correct_answer.split("|")[0]
    return find_question_references(
        db,
        user.id,
        row.text,
        answer,
        topic=row.topic or "",
        explanation=row.explanation or "",
        course_id=exam.course_id if exam else None,
        primary_chunk=primary_chunk,
        primary_file=primary_file,
        snippet_fn=checks.best_sentence,
        limit=limit,
    )


def _drop_from_score(db: Session, attempt: AttemptRow, question_id: int) -> None:
    """Stop counting one question in an attempt's score (EXM-17)."""
    if question_id not in {q.id for q in _asked_questions(db, attempt)}:
        raise AppError("NOT_FOUND", "This question is not part of that attempt", 404)
    answers = _answers(attempt)
    given = answers.get(question_id) or Answer(question_id=question_id)
    answers[question_id] = given.model_copy(update={"reported": True})
    _store(attempt, answers)
    if attempt.submitted_at is not None:
        counted = grading.counted(list(answers.values()))
        attempt.score = grading.score_percent(counted, len(counted))


def report_question(
    db: Session, user: UserRow, question_id: int, body: QuestionReport
) -> QuestionReview:
    """Report a question the student has seen: it waits for a decision, the real exam stops
    asking it, and the named attempt stops counting it (EXM-17)."""
    row = _owned_question(db, user, question_id)
    _must_be_seen(row)
    if body.attempt_id is not None:
        _drop_from_score(db, owned_attempt(db, user, body.attempt_id), row.id)
    if row.status != REJECTED:
        row.status = REPORTED
        row.report_reason = body.reason.value
    db.commit()
    return _review(row)


def recheck_question(db: Session, user: UserRow, question_id: int) -> AnswerProposal:
    """Ask the AI to answer a seen question again from its source passage only.

    The AI is not told the stored answer, so agreeing means something. Code then checks the
    proposal: it must be one of the options (or true/false), and `supported` says whether its
    words are in the passage. Nothing is saved; the student applies it with resolve (EXM-17).
    """
    row = _owned_question(db, user, question_id)
    _must_be_seen(row)
    source = _source_text(db, user, row)
    if source is None:
        raise AppError("NO_SOURCE", "The source passage is gone, so the AI cannot re-check it", 409)
    passage, tagged = source
    options = "".join(f"\n<option>{o}</option>" for o in row.options or [])
    request = f'{tagged}\n<question type="{row.type}">{row.text}</question>{options}'
    try:
        check = get_llm().generate_json(_prompt("recheck_answer"), request, AnswerCheck)
    except LLMError as exc:
        status = 503 if exc.code == "LLM_UNAVAILABLE" else 502
        raise AppError(exc.code, "The AI could not re-check this question", status) from exc
    try:
        answer = _answer_key(row, check.correct_answer)
    except AppError as exc:
        raise AppError("LLM_BAD_OUTPUT", "The AI did not pick one of the options", 502) from exc
    return AnswerProposal(
        answerable=check.answerable,
        correct_answer=answer,
        explanation=check.explanation,
        confidence=check.confidence,
        agrees=_same_answer(row, answer),
        supported=_supported(row, answer, passage),
    )


def resolve_question(
    db: Session, user: UserRow, question_id: int, body: QuestionResolve
) -> QuestionReview:
    """Decide a seen question: keep its answer, fix it or drop the question (EXM-17).

    A fix whose answer code cannot find in the source passage is refused once
    (ANSWER_NOT_SUPPORTED) and saved when sent again with force=true: the student has the last
    word, but never by accident. The AI's first answer is kept in original_answer.
    """
    row = _owned_question(db, user, question_id)
    _must_be_seen(row)
    if body.action == ResolveAction.reject:
        row.status = REJECTED
    elif body.action == ResolveAction.keep:
        row.status = VERIFIED
        row.report_reason = None
    else:
        answer = _answer_key(row, body.correct_answer or "")
        source = _source_text(db, user, row)
        if source is not None and not body.force and not _supported(row, answer, source[0]):
            raise AppError(
                "ANSWER_NOT_SUPPORTED",
                "This answer was not found in the source passage",
                409,
                {"correct_answer": answer},
            )
        changes: dict = {"correct_answer": answer}
        if body.explanation is not None:
            changes["explanation"] = body.explanation
        _validated(row, changes)
        _apply(row, changes)
        row.status = VERIFIED
        row.report_reason = None
    db.commit()
    return _review(row)


WHY_CACHE_MAX = 20  # explanations kept per question (one per distinct wrong answer)


def explain_why(db: Session, user: UserRow, question_id: int, body: WhyRequest) -> WhyExplanation:
    """Why the correct answer is right and, when the student answered, why theirs is not (EXM-22).

    The AI may use only the question's source passage. Its text is stored on the question per
    student answer, so opening the same explanation again costs no AI call. Without the AI the
    stored explanation and the source sentence are shown instead, and nothing is stored.
    """
    row = _owned_question(db, user, question_id)
    _must_be_seen(row)
    source = _source_text(db, user, row)
    key_answer = (
        "" if row.type == QuestionType.true_false.value else row.correct_answer.split("|")[0]
    )
    sentence = checks.best_sentence(source[0], row.text, key_answer) if source else ""
    given = body.answer.strip()
    if given and _same_answer(row, given):
        given = ""  # a right answer needs no "why is mine wrong"
    cache_key = grading.normalize(given)[:200]
    lang = dominant_language(row.text)
    cached = (row.why_cache or {}).get(cache_key)
    if cached and not (lang == "vi" and checks.stray_english(cached)):
        return WhyExplanation(text=cached, sentence=sentence, from_ai=True)
    parts = [f"Reply in {'Vietnamese' if lang == 'vi' else 'English'}."]
    if source is not None:
        parts.append(source[1])
    parts.append(f'<question type="{row.type}">{row.text}</question>')
    parts += [f"<option>{o}</option>" for o in row.options or []]
    parts.append(f"<correct_answer>{row.correct_answer.split('|')[0]}</correct_answer>")
    parts.append(f"<student_answer>{given}</student_answer>")
    request = "\n".join(parts)
    llm = get_llm()
    try:
        why = llm.generate_json(_prompt("explain_why"), request, WhyText)
        mixed = checks.stray_english(why.text) if lang == "vi" else []
        if mixed:  # one rewrite in a single language (2026-11-29: "ghi each dòng")
            used = ", ".join(mixed[:5])
            note = f"Your text used English words ({used}); write it all in Vietnamese."
            why = llm.generate_json(_prompt("explain_why"), f"{request}\n{note}", WhyText)
    except LLMError:
        return WhyExplanation(text=row.explanation or "", sentence=sentence, from_ai=False)
    text = why.text.strip()
    cache = dict(row.why_cache or {})
    if len(cache) >= WHY_CACHE_MAX:
        cache.pop(next(iter(cache)))
    cache[cache_key] = text
    row.why_cache = cache
    db.commit()
    return WhyExplanation(text=text, sentence=sentence, from_ai=True)


# --- Answer history and the weak-topic exam (EXM-20, PRG-02, PRG-05) ---


def answer_events(
    db: Session, user: UserRow, since: datetime | None = None
) -> list[tuple[int, str, float, bool | None, int | None]]:
    """Every graded answer that counts, oldest first, as
    (question_id, topic, credit, sure, course_id) (EXM-20, PRG-02, PRG-05).

    Left out: reported answers and answers to questions the student dropped. The topic comes
    from the attempt's own copy of the question, so renaming or deleting a question later does
    not move old answers to another topic.
    """
    query = select(AttemptRow).where(
        AttemptRow.user_id == user.id, AttemptRow.submitted_at.is_not(None)
    )
    if since is not None:
        query = query.where(AttemptRow.submitted_at >= since)
    attempts = list(db.scalars(query.order_by(AttemptRow.submitted_at, AttemptRow.id)))
    exam_ids = {a.exam_id for a in attempts}
    course_of = {
        e.id: e.course_id for e in db.scalars(select(ExamRow).where(ExamRow.id.in_(list(exam_ids))))
    }
    asked_exams = select(QuestionRow).where(QuestionRow.exam_id.in_(list(exam_ids)))
    live = {q.id: q for q in db.scalars(asked_exams)}
    events = []
    for attempt in attempts:
        asked = {q["id"]: q.get("topic") or "" for q in attempt.questions or []}
        for answer in attempt.answers or []:
            question_id = answer["question_id"]
            row = live.get(question_id)
            if answer.get("reported") or (row is not None and row.status == REJECTED):
                continue
            topic = asked.get(question_id) or (row.topic if row else "") or "General"
            events.append(
                (
                    question_id,
                    topic,
                    answer.get("credit", 0),
                    answer.get("sure"),
                    course_of.get(attempt.exam_id),
                )
            )
    return events


def weak_topic_exam(db: Session, user: UserRow, body: WeakExamCreate) -> ExamRow:
    """Build a ready exam from the topics the student gets wrong (EXM-20). No AI.

    Weak = under mastery.WEAK_BELOW over the topic's latest answers in the last HISTORY_DAYS
    days. Questions are existing ones from those topics; copies of the same text (retry and
    duplicated exams) count once. Order: sure-but-wrong, wrong, never answered, then right.
    """
    exams_query = select(ExamRow).where(ExamRow.user_id == user.id)
    if body.course_id is not None:
        course = db.get(CourseRow, body.course_id)
        if course is None or course.user_id != user.id:
            raise AppError("NOT_FOUND", "Course not found", 404)
        exams_query = exams_query.where(ExamRow.course_id == body.course_id)
    exams = {e.id: e for e in db.scalars(exams_query)}
    events = answer_events(db, user, utcnow() - timedelta(days=HISTORY_DAYS))
    events = [e for e in events if body.course_id is None or e[4] == body.course_id]
    levels = mastery.topic_levels([(topic, credit) for _, topic, credit, _, _ in events])
    weak = mastery.weak_topics(levels)
    rows = list(
        db.scalars(
            select(QuestionRow)
            .where(QuestionRow.exam_id.in_(list(exams)), QuestionRow.status != REJECTED)
            .order_by(QuestionRow.id)
        )
    )
    rows = [row for row in rows if mastery.topic_key(row.topic) in weak]
    if not weak or not rows:
        raise AppError(
            "NO_WEAK_TOPICS",
            "No weak topics found: practise a few exams first, or you are doing well everywhere",
            409,
        )
    last = {
        question_id: (credit, sure, position)
        for position, (question_id, _, credit, sure, _) in enumerate(events)
    }
    groups: dict[str, list[QuestionRow]] = {}
    for row in rows:
        groups.setdefault(checks.dedupe_key(row.text), []).append(row)
    chosen: dict[int, QuestionRow] = {}
    state: dict[int, tuple[float, bool | None, int]] = {}
    for members in groups.values():
        pick = min(members, key=lambda m: (m.status != VERIFIED, m.id))
        chosen[pick.id] = pick
        seen = [last[m.id] for m in members if m.id in last]
        if seen:
            state[pick.id] = max(seen, key=lambda entry: entry[2])
    order = mastery.review_order(
        [(row.id, mastery.topic_key(row.topic)) for row in chosen.values()], state, levels
    )
    questions = [chosen[question_id] for question_id in order[: body.num_questions]]
    names = {mastery.topic_key(q.topic): q.topic or "General" for q in reversed(questions)}
    return _exam_of(
        db,
        user,
        body.title.strip(),
        questions,
        body.course_id,
        sorted({fid for q in questions for fid in exams[q.exam_id].source_file_ids}),
        {
            "types": sorted({q.type for q in questions}),
            "difficulty": "mixed",
            "time_limit_min": None,
        },
        ", ".join(names[key] for key in weak if key in names)[:120] or None,
    )


# --- Exam / quiz from chat (EXM-15, CHT-06) ---

TYPE_WORDS = [
    (QuestionType.multiple_choice, r"multiple[ -]choice|mcq|trắc nghiệm"),
    (QuestionType.true_false, r"true[ /-]?false|đúng[ /-]?sai"),
    (QuestionType.fill_blank, r"fill[ -]?in|fill the blank|điền"),
    (QuestionType.short_answer, r"short[ -]answer|câu hỏi ngắn|trả lời ngắn"),
    (QuestionType.essay, r"essay|tự luận"),
]
TOPIC_RX = re.compile(r"\b(?:on|about|về|chủ đề)\s+(.{3,80}?)(?:[.?!,]|$)", re.IGNORECASE)


def _ready_files(db: Session, user: UserRow) -> list[StoredFileRow]:
    """The student's own ready files, the only exam sources (EXM-01; ADR 0015)."""
    return list(
        db.scalars(
            select(StoredFileRow)
            .where(
                StoredFileRow.user_id == user.id,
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
    db: Session,
    user: UserRow,
    text: str,
    quiz: bool = False,
    llm=None,
    attached: list[int] | None = None,
) -> tuple[ExamCreate | None, list[str]]:
    """Exam settings from a chat message, or None when the source is unclear (EXM-15, CHT-06).
    Files attached to the message are the source when the message names none (2026-11-29)."""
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
    if not data["source_file_ids"] and attached:
        data["source_file_ids"] = [i for i in attached if i in allowed]
    own_courses = set(db.scalars(select(CourseRow.id).where(CourseRow.user_id == user.id)))
    if data.get("course_id") not in own_courses:
        data["course_id"] = None  # the AI named a course the student does not have (BUG-15)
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
