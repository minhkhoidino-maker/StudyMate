"""Seam S7: the one door for every graded answer (v2 WP07). It asks A21 whether the answer shows
knowledge, updates mastery (A08), writes the AnswerLog and tells the stars (S8)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.books.assets import get_asset_for
from src.core.errors import AppError
from src.db import utcnow
from src.exams.difficulty import from_elo, level_of
from src.models.schemas import AnswerFlag, AnswerLogCreate, Certainty, QuestionType, StarAction
from src.models.tables import AnswerLogRow, AssetRow, BookRow, MasteryStateRow, QuestionRow, UserRow
from src.practice import luck, mastery
from src.progress import stars

MAX_TIMES = 50  # newest answer times used for a question's usual time


def _state(db: Session, user: UserRow, asset_id: int) -> MasteryStateRow:
    found = db.scalar(
        select(MasteryStateRow).where(
            MasteryStateRow.user_id == user.id, MasteryStateRow.asset_id == asset_id
        )
    )
    if found is None:
        found = MasteryStateRow(
            user_id=user.id,
            asset_id=asset_id,
            p_mastered=mastery.PRIOR,
            ability=0.0,
            answers=0,
            correct=0.0,
            weak=False,
        )
        db.add(found)
    return found


def _usual_seconds(db: Session, question: QuestionRow | None, qtype: QuestionType) -> float | None:
    if question is None:
        return None
    times = db.scalars(
        select(AnswerLogRow.time_ms)
        .where(AnswerLogRow.question_id == question.id, AnswerLogRow.time_ms.is_not(None))
        .order_by(AnswerLogRow.id.desc())
        .limit(MAX_TIMES)
    ).all()
    words = len(" ".join([question.text, *(question.options or [])]).split())
    return luck.usual_seconds(qtype, words, list(times))


def _topic(
    db: Session, user: UserRow, data: AnswerLogCreate, question: QuestionRow | None
) -> AssetRow | None:
    """The asset the answer is about. A question may outlive the student's way to its asset (Book
    in the trash, sharing ended): finishing the exam must still work, just without a topic."""
    if data.asset_id is not None:
        return get_asset_for(db, user, data.asset_id, include_deleted=True)
    if question is None or question.asset_id is None:
        return None
    try:
        return get_asset_for(db, user, question.asset_id, include_deleted=True)
    except AppError:
        return None


def record_answer(
    db: Session, user: UserRow, data: AnswerLogCreate, commit: bool = True
) -> AnswerLogRow:
    """Log one graded answer and update what the app knows about the student (S7, A08, A21).

    The topic is `data.asset_id`, else the question's source asset; without one the answer is
    logged but no mastery changes. The same question of the same attempt is logged once."""
    if data.attempt_id is not None and data.question_id is not None:
        before = db.scalar(
            select(AnswerLogRow).where(
                AnswerLogRow.user_id == user.id,
                AnswerLogRow.attempt_id == data.attempt_id,
                AnswerLogRow.question_id == data.question_id,
            )
        )
        if before is not None:
            return before
    question = db.get(QuestionRow, data.question_id) if data.question_id else None
    qtype = QuestionType(question.type) if question else QuestionType.short_answer
    values = data.model_dump()
    state = None
    asset = _topic(db, user, data, question)
    if asset is not None:
        book = db.get(BookRow, asset.book_id)
        values["asset_id"], values["book_id"] = asset.id, asset.book_id
        if book is not None and book.user_id == user.id:
            values["course_id"] = book.course_id
        state = _state(db, user, asset.id)

    credit = 0.0 if data.certainty == Certainty.dont_know else data.credit
    difficulty = (question.difficulty_elo or 0.0) if question else 0.0
    expected = None
    if state is not None and state.answers >= mastery.MIN_ANSWERS:
        expected = mastery.expected_success(state.ability, difficulty)
    flags, weight = luck.judge(
        credit,
        data.certainty,
        qtype,
        time_ms=data.time_ms,
        usual_s=_usual_seconds(db, question, qtype),
        expected=expected,
    )
    if state is not None and weight > 0:
        was_weak = state.weak
        _learn(state, question, credit, qtype, weight, data.certainty)
        if was_weak and not state.weak:
            stars.award(db, user, StarAction.weak_cleared, {"asset_id": asset.id})
        state.book_id, state.course_id = values["book_id"], values["course_id"]
    values |= {"credit": credit, "source": data.source.value}
    values["certainty"] = data.certainty.value if data.certainty else None
    row = AnswerLogRow(
        user_id=user.id, flags=[flag.value for flag in flags], credit_weight=weight, **values
    )
    db.add(row)
    db.flush()
    if credit > 0 and AnswerFlag.rapid_guess not in flags:
        if question is not None:
            level = level_of(from_elo(difficulty))
        else:
            level = ((asset.measure if asset else None) or {}).get("difficulty_level", 3)
        done = {"answer_id": row.id, "level": level}
        stars.award(db, user, StarAction.answer_correct, done)
    if commit:
        db.commit()
    return row


def _learn(
    state: MasteryStateRow,
    question: QuestionRow | None,
    credit: float,
    qtype: QuestionType,
    weight: float,
    certainty: Certainty | None,
) -> None:
    hard = (question.difficulty_elo or 0.0) if question else 0.0
    state.ability, hard = mastery.elo_update(
        state.ability, hard, credit, state.answers, weight, certainty
    )
    if question is not None:
        question.difficulty_elo = hard
    state.p_mastered = mastery.bkt_update(state.p_mastered, credit, qtype, weight, certainty)
    state.answers += 1
    state.correct += credit
    state.last_seen_at = utcnow()
    weak = mastery.is_weak(state.p_mastered, state.answers)
    if weak != state.weak:
        state.weak, state.weak_since = weak, utcnow() if weak else None
