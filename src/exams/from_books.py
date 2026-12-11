"""Exams from Books and assets (v2 WP08): the rules write the questions (A07), the exam gets a
level and a star value (A09), and wrong answers go back into a Book as a quiz or flash cards.

Specs: docs/v2/04 Algorithms/A07, A09 and docs/v2/03 Features/Exam module.md. Exams from Library
files (`service.create_exam`) keep their own way until the Library goes."""

import random
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, load_prompt
from src.books import blend
from src.books.assets import asset_text, create_asset, get_asset_for
from src.books.service import get_book_for, owned_course
from src.core.errors import AppError
from src.exams import checks, difficulty, generator
from src.exams.grading import is_vietnamese
from src.models.schemas import (
    AssetCreate,
    AssetOrigin,
    ChangedBy,
    Difficulty,
    ExamCreate,
    ExamStatus,
    QuestionDraft,
    QuestionStatus,
    QuestionType,
    RewordedBatch,
    WrongAnswersAsset,
)
from src.models.tables import (
    AnswerLogRow,
    AssetRow,
    AttemptRow,
    BookRow,
    ExamRow,
    QuestionRow,
    UserRow,
)
from src.progress.mastery import weak_topics
from src.referee.service import needs_ai, review

MIN_QUESTIONS = 5  # the smallest exam
PAST_SHARE = 0.3  # at most this part of a personalized exam repeats earlier mistakes
MAX_POLISHED = 10  # questions sent to AI in one call
MAX_HISTORY = 500


# --- Sources -------------------------------------------------------------------------------------


def source_assets(db: Session, user: UserRow, body: ExamCreate) -> list[AssetRow]:
    """The assets an exam is made from: chosen assets, whole Books, or every Book of a Course."""
    book_ids = [get_book_for(db, user, book_id).id for book_id in body.source_book_ids]
    if body.whole_course:
        course = owned_course(db, user, body.course_id)
        query = select(BookRow.id).where(
            BookRow.user_id == user.id,
            BookRow.course_id == course.id,
            BookRow.deleted_at.is_(None),
        )
        book_ids += db.scalars(query.order_by(BookRow.id))
    found = {a.id: a for a in (get_asset_for(db, user, i) for i in body.source_asset_ids)}
    if book_ids:
        query = select(AssetRow).where(
            AssetRow.book_id.in_(book_ids), AssetRow.deleted_at.is_(None)
        )
        found |= {asset.id: asset for asset in db.scalars(query.order_by(AssetRow.id))}
    return list(found.values())


# --- What the answers say ------------------------------------------------------------------------


def _credits(db: Session, user: UserRow, question_ids: list[int]) -> dict[int, list[float]]:
    """Credits per question, rapid guesses left out (A21)."""
    rows = db.execute(
        select(AnswerLogRow.question_id, AnswerLogRow.credit).where(
            AnswerLogRow.user_id == user.id,
            AnswerLogRow.question_id.in_(question_ids),
            AnswerLogRow.credit_weight > 0,
        )
    )
    found: dict[int, list[float]] = {}
    for question_id, credit in rows:
        found.setdefault(question_id, []).append(credit)
    return found


def _residuals(db: Session, user: UserRow) -> dict[str, list[float]]:
    """Per question type: learned difficulty minus the first estimate, for answered questions."""
    answered = (
        select(AnswerLogRow.question_id)
        .where(AnswerLogRow.user_id == user.id, AnswerLogRow.question_id.is_not(None))
        .distinct()
    )
    rows = db.execute(
        select(QuestionRow.type, QuestionRow.difficulty_elo, AssetRow.measure)
        .join(AssetRow, AssetRow.id == QuestionRow.asset_id)
        .where(QuestionRow.id.in_(answered), QuestionRow.difficulty_elo.is_not(None))
        .order_by(QuestionRow.id.desc())
        .limit(MAX_HISTORY)
    )
    found: dict[str, list[float]] = {}
    for qtype, learned, measure in rows:
        hard = (measure or {}).get("difficulty") or 0.5
        guess = difficulty.to_elo(difficulty.estimate(hard, QuestionType(qtype)))
        found.setdefault(qtype, []).append(learned - guess)
    return found


def past_mistakes(
    db: Session, user: UserRow, asset_ids: list[int], types: list[QuestionType]
) -> list[QuestionRow]:
    """Questions on these assets whose latest answer was wrong, newest mistake first."""
    rows = db.execute(
        select(AnswerLogRow.credit, QuestionRow)
        .join(QuestionRow, QuestionRow.id == AnswerLogRow.question_id)
        .where(
            AnswerLogRow.user_id == user.id,
            QuestionRow.asset_id.in_(asset_ids),
            QuestionRow.type.in_([kind.value for kind in types]),
            QuestionRow.status != QuestionStatus.rejected.value,
        )
        .order_by(AnswerLogRow.id.desc())
        .limit(MAX_HISTORY)
    )
    latest: dict[str, tuple[float, QuestionRow]] = {}
    for credit, row in rows:
        latest.setdefault(checks.dedupe_key(row.text), (credit, row))
    return [row for credit, row in latest.values() if credit < 1]


# --- AI polish (A17) -----------------------------------------------------------------------------


def _polished(db: Session, user: UserRow, drafts: list[QuestionDraft]) -> list[QuestionDraft]:
    """Let AI reword the questions the rules are least sure of. A new text is kept only when it
    passes the reword check: same blank, numbers and meaning words, answer not given away."""
    unsure = [
        (number, draft)
        for number, draft in enumerate(drafts)
        if not draft.reused and needs_ai(draft.confidence)
    ]
    unsure = sorted(unsure, key=lambda item: item[1].confidence)[:MAX_POLISHED]
    if not unsure:
        return drafts
    texts = {number: draft.text for number, draft in unsure}

    def ask(client: LLMClient) -> dict[int, str]:
        request = "\n".join(
            f'<question id="{number}" type="{draft.type.value}">{draft.text}</question>'
            for number, draft in unsure
        )
        batch = client.generate_json(load_prompt("reword_questions"), request, RewordedBatch)
        said = {item.id: item.text.strip() for item in batch.questions}
        good = {
            number: said[number]
            for number, draft in unsure
            if number in said
            and not checks.reword_problem(
                draft.text, said[number], draft.type, draft.correct_answer
            )
        }
        return texts | good

    decision = review(
        db,
        user,
        "A07",
        texts,
        texts,
        min(draft.confidence for _, draft in unsure),
        ask,
        metric=lambda kept: sum(kept[number] != texts[number] for number in texts) + 1,
    )
    return [
        draft.model_copy(update={"text": decision.result.get(number, draft.text)})
        for number, draft in enumerate(drafts)
    ]


# --- The exam ------------------------------------------------------------------------------------


def _blocked(body: ExamCreate) -> None:
    allowed = difficulty.contradiction(body.settings.difficulty, body.settings.target_level)
    if allowed:
        raise AppError(
            "VALIDATION_ERROR",
            f"{body.settings.difficulty.value.capitalize()} questions make an exam of level "
            f"{allowed[0]} to {allowed[1]}; change the level or the difficulty",
            422,
            {"target_level": body.settings.target_level, "allowed_levels": list(allowed)},
        )


def _wanted_difficulty(body: ExamCreate) -> Difficulty:
    """The difficulty to aim for: the student's choice, else what the target level asks for."""
    level = body.settings.target_level
    if body.settings.difficulty != Difficulty.mixed or level is None or level == 3:
        return body.settings.difficulty
    return Difficulty.easy if level < 3 else Difficulty.hard


def create(db: Session, user: UserRow, body: ExamCreate) -> ExamRow:
    """A draft exam from Books, assets or a whole Course: rules first, AI only polishes (A07)."""
    _blocked(body)
    assets = source_assets(db, user, body)
    settings, types = body.settings, list(dict.fromkeys(body.settings.types))
    wanted = settings.num_questions
    weak: set[int] = set()
    again: list[QuestionRow] = []
    if settings.personalized:
        ids = [asset.id for asset in assets]
        weak = {state.asset_id for state in weak_topics(db, user)} & set(ids)
        again = past_mistakes(db, user, ids, types)[: int(wanted * PAST_SHARE)]
    seed = random.randrange(2**31)
    drafts = generator.candidates(assets, wanted, types, seed)
    if body.topic:
        about = [d for d in drafts if generator.is_about(d, body.topic)]
        if not about:
            raise AppError(
                "NOT_ENOUGH_CONTENT", f"Nothing about “{body.topic}” in these sources", 422
            )
        drafts = about
    picked = generator.choose(
        drafts,
        wanted - len(again),
        types,
        difficulty=_wanted_difficulty(body),
        words={asset.id: len(asset_text(asset).split()) for asset in assets},
        weak=weak,
        taken=[row.text for row in again],
    )
    if len(picked) + len(again) < MIN_QUESTIONS:
        raise AppError(
            "NOT_ENOUGH_CONTENT",
            "Not enough content for an exam: add more to these assets or allow more question types",
            422,
            {"questions": len(picked) + len(again), "needed": MIN_QUESTIONS},
        )
    picked = _polished(db, user, picked)
    exam = ExamRow(
        user_id=user.id,
        course_id=body.course_id or _common_course(db, assets),
        title=body.title.strip(),
        status=ExamStatus.draft.value,
        source_file_ids=[],
        source_book_ids=list(body.source_book_ids),
        source_asset_ids=list(body.source_asset_ids),
        settings=settings.model_dump(mode="json"),
        topic=body.topic,
    )
    db.add(exam)
    db.flush()
    off = _residuals(db, user)
    for position, draft in enumerate(picked):
        db.add(QuestionRow(exam_id=exam.id, position=position, **_fields(draft, off)))
    for position, row in enumerate(again, start=len(picked)):
        copied = {field: getattr(row, field) for field in COPIED}
        db.add(QuestionRow(exam_id=exam.id, position=position, **copied))
    db.flush()
    rate(db, user, exam)
    db.commit()
    return exam


def another(
    db: Session, user: UserRow, asset: AssetRow, row: QuestionRow, others: list[QuestionRow]
) -> dict[str, Any]:
    """The fields of a different question of the same type from the same asset (EXM-04)."""
    kind = QuestionType(row.type)
    drafts = generator.candidates([asset], len(others) + 5, [kind], random.randrange(2**31))
    drafts = [draft for draft in drafts if draft.explanation != row.explanation] or drafts
    found = generator.choose(drafts, 1, [kind], taken=[other.text for other in others])
    if not found:
        raise AppError("NOT_ENOUGH_CONTENT", "This asset has no other question of this type", 422)
    return _fields(found[0], _residuals(db, user))


def _fields(draft: QuestionDraft, off: dict[str, list[float]]) -> dict[str, Any]:
    """The columns of a question row made from a draft."""
    values = draft.model_dump(mode="json", exclude={"confidence", "difficulty", "reused"})
    start = difficulty.starting_elo(draft.difficulty, off.get(draft.type.value, []))
    extra = {"gen_confidence": draft.confidence, "source_chunk_id": None}
    return values | extra | {"difficulty_elo": start}


COPIED = (
    "type text options correct_answer explanation topic source_chunk_id edited status variants "
    "rubric asset_id book_id difficulty_elo gen_confidence"
).split()


def _common_course(db: Session, assets: list[AssetRow]) -> int | None:
    ids = {asset.book_id for asset in assets}
    courses = set(db.scalars(select(BookRow.course_id).where(BookRow.id.in_(ids))))
    return courses.pop() if len(courses) == 1 else None


# --- Level and stars (A09, A10) ------------------------------------------------------------------


def rate(db: Session, user: UserRow, exam: ExamRow) -> None:
    """The exam's level 1–5 and star value, blended with the level the student aimed for or, once
    finished, felt. Exams without asset questions keep no level."""
    rows = db.scalars(
        select(QuestionRow).where(
            QuestionRow.exam_id == exam.id, QuestionRow.status != QuestionStatus.rejected.value
        )
    ).all()
    if not any(row.asset_id for row in rows):
        return
    credits = _credits(db, user, [row.id for row in rows])
    measures = dict(
        db.execute(
            select(AssetRow.id, AssetRow.measure).where(
                AssetRow.id.in_({row.asset_id for row in rows if row.asset_id})
            )
        ).all()
    )
    hard = [
        difficulty.question_difficulty(
            difficulty.from_elo(row.difficulty_elo or 0.0), credits.get(row.id, [])
        )
        for row in rows
    ]
    value = difficulty.exam_difficulty(
        [level for level, _ in hard], bool((exam.settings or {}).get("time_limit_min"))
    )
    sure = difficulty.confidence(
        [known for _, known in hard],
        [float((measure or {}).get("confidence") or 0) for measure in measures.values()],
    )
    said = exam.felt_level or (exam.settings or {}).get("target_level")
    final, _ = blend.blend(said, difficulty.level_of(value), sure)
    exam.level = max(1, min(5, int(final + 0.5)))
    exam.star_value = difficulty.star_value(final, len(rows))


def feel(db: Session, user: UserRow, exam: ExamRow, felt_level: int) -> ExamRow:
    """The student says how hard the exam felt; its level follows (A10)."""
    done = select(AttemptRow.id).where(
        AttemptRow.exam_id == exam.id,
        AttemptRow.user_id == user.id,
        AttemptRow.submitted_at.is_not(None),
    )
    if db.scalar(done.limit(1)) is None:
        raise AppError("ATTEMPT_NOT_SUBMITTED", "Finish the exam before rating it", 409)
    exam.felt_level = felt_level
    rate(db, user, exam)
    db.commit()
    return exam


# --- Wrong answers go back into a Book -----------------------------------------------------------


def _card(row: dict[str, Any]) -> tuple[str, str]:
    """(question, answer) of a missed question as the student will read it later."""
    right = str(row["correct_answer"]).split("|")[0].strip()
    text = row["text"]
    if row["type"] == QuestionType.multiple_choice.value:
        letters = dict(zip("ABCD", row["options"], strict=False))
        listed = "\n".join(f"{letter}. {option}" for letter, option in letters.items())
        return f"{text}\n{listed}", next((k for k, v in letters.items() if v == right), right)
    if row["type"] == QuestionType.true_false.value:
        vietnamese = is_vietnamese(text)
        right = {
            "true": "Đúng" if vietnamese else "True",
            "false": "Sai" if vietnamese else "False",
        }[right]
    return text, right


def wrong_answers_asset(
    db: Session, user: UserRow, attempt: AttemptRow, body: WrongAnswersAsset
) -> AssetRow:
    """Turn the mistakes of an attempt into a quiz or flash-card asset of the related Book."""
    if attempt.submitted_at is None:
        raise AppError("ATTEMPT_NOT_SUBMITTED", "Submit the attempt first", 409)
    missed = {
        answer["question_id"]
        for answer in attempt.answers or []
        if answer.get("credit", 0) < 1 and not answer.get("reported")
    }
    rows = [question for question in attempt.questions or [] if question["id"] in missed]
    if not rows:
        raise AppError("EXAM_EMPTY", "No wrong answers to save", 409)
    book_id = body.book_id
    if book_id is None:  # the Book most of the mistakes come from
        books = [row["book_id"] for row in rows if row.get("book_id")]
        if not books:
            raise AppError("VALIDATION_ERROR", "Choose a Book for the wrong answers", 422)
        book_id = max(sorted(set(books)), key=books.count)
    exam = db.get(ExamRow, attempt.exam_id)
    vietnamese = is_vietnamese(" ".join(row["text"] for row in rows)) or user.language == "vi"
    label = "Câu sai" if vietnamese else "Mistakes"
    if body.format == "quiz":
        items = [{"question": q, "answer": a} for q, a in map(_card, rows)]
        content: dict[str, Any] = {"format": "quiz", "items": items}
    else:
        cards = []
        for row in rows:
            question, answer = _card(row)
            if row["type"] == QuestionType.multiple_choice.value:
                question, answer = row["text"], row["correct_answer"]
            back = (
                answer if row["explanation"] in ("", answer) else f"{answer}\n{row['explanation']}"
            )
            cards.append({"front": question[:1000], "back": back[:5000]})
        content = {"format": "flashcard", "cards": cards}
    data = AssetCreate(
        title=f"{label}: {exam.title if exam else ''}".strip(": ")[:200], content=content
    )
    return create_asset(
        db, user, book_id, data, created_by=AssetOrigin.exam, changed_by=ChangedBy.algorithm
    )
