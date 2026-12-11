"""Quiz game "Luyện liên tục" (A14, v2 WP15).

Sessions of up to 15 questions from one Book or all Books, picked by `picker.py`; each answer is
graded by rules (A16), goes through seam S7 (mastery, luck checks, stars) and updates the
question's FSRS card. While a session runs the next one is prepared (lazy job, or when it is
asked for); it can start 30 s after the last one ended at the earliest. "3 wrong answers and it
stops" ends a session at the third wrong answer. Results count per Course (quiz records), the
minutes count as study time (A22), and due cards come back as review missions (A05).
"""

import random
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.books.sharing import visible_book_ids
from src.core import jobs
from src.core.errors import AppError
from src.db import utcnow
from src.exams import grading
from src.models.schemas import (
    AnswerLogCreate,
    AnswerSource,
    CardState,
    Question,
    QuestionStatus,
    QuestionType,
    QuizAnswer,
    QuizCourseResult,
    QuizFeedback,
    QuizMode,
    QuizQuestion,
    QuizRecord,
    QuizSession,
    QuizSessionStatus,
    QuizSessionView,
    QuizStart,
    QuizSummary,
    StudyTimeSource,
)
from src.models.tables import (
    AnswerLogRow,
    AssetRow,
    BookRow,
    CourseRow,
    MasteryStateRow,
    QuestionRow,
    QuizSessionRow,
    ReviewCardRow,
    UserRow,
)
from src.practice import fsrs, mastery, picker

SESSION_SIZE = 15
MIN_PREP_S = 30  # the progress bar between two sessions
SURVIVAL_WRONG = 3
GAME_TYPES = (QuestionType.multiple_choice, QuestionType.true_false, QuestionType.fill_blank)
MAKE_MORE = 30  # questions the rules write when a pool is too small
FAST_MS = 8000  # a sure right answer faster than this is "easy" for FSRS


def _aware(moment: datetime | None) -> datetime | None:
    from datetime import UTC

    return None if moment is None else moment if moment.tzinfo else moment.replace(tzinfo=UTC)


# --- The pool ----------------------------------------------------------------------------------


def _assets(db: Session, user: UserRow, mode: QuizMode, book_id: int | None) -> list[AssetRow]:
    """The assets questions may come from: one Book, or every Book in an open Course."""
    query = (
        select(AssetRow)
        .join(BookRow, BookRow.id == AssetRow.book_id)
        .join(CourseRow, CourseRow.id == BookRow.course_id)
        .where(
            BookRow.id.in_(visible_book_ids(user)),  # shared Books too (WP17)
            BookRow.deleted_at.is_(None),
            AssetRow.deleted_at.is_(None),
            CourseRow.archived.is_(False),
        )
    )
    if mode == QuizMode.one_book:
        query = query.where(BookRow.id == book_id)
    return list(db.scalars(query.order_by(AssetRow.id)))


def _pool(db: Session, user: UserRow, assets: list[AssetRow]) -> list[QuestionRow]:
    """Questions about these assets that the game can grade by rules; the rules write more
    when there are fewer than one session (A07)."""
    ids = [a.id for a in assets]
    if not ids:
        return []

    def found() -> list[QuestionRow]:
        return list(
            db.scalars(
                select(QuestionRow).where(
                    QuestionRow.asset_id.in_(ids),
                    QuestionRow.type.in_([t.value for t in GAME_TYPES]),
                    QuestionRow.status != QuestionStatus.rejected.value,
                )
            )
        )

    rows = found()
    if len(rows) < SESSION_SIZE:
        _make_more(db, assets, {_norm(r.text) for r in rows})
        rows = found()
    return rows


def _norm(text: str) -> str:
    return " ".join(grading.normalize(text).split())


def _make_more(db: Session, assets: list[AssetRow], known: set[str]) -> None:
    """Question-bank questions (no exam) written by the rules from the assets (A07)."""
    from src.exams import generator
    from src.exams.from_books import _fields

    drafts = generator.candidates(assets, MAKE_MORE, list(GAME_TYPES), seed=len(known))
    for draft in drafts:
        if _norm(draft.text) in known:
            continue
        known.add(_norm(draft.text))
        db.add(QuestionRow(exam_id=None, position=0, **_fields(draft, {})))
    db.flush()


def _candidates(
    db: Session, user: UserRow, rows: list[QuestionRow], now: datetime
) -> list[picker.Candidate]:
    states = {
        s.asset_id: s
        for s in db.scalars(select(MasteryStateRow).where(MasteryStateRow.user_id == user.id))
    }
    cards = {
        c.question_id: c
        for c in db.scalars(select(ReviewCardRow).where(ReviewCardRow.user_id == user.id))
    }
    books = {
        b.id: b.course_id
        for b in db.scalars(select(BookRow).where(BookRow.id.in_(visible_book_ids(user))))
    }
    found = []
    for row in rows:
        state = states.get(row.asset_id)
        known = mastery.current(state.p_mastered, _aware(state.last_seen_at), now) if state else 0.3
        ability = state.ability if state else 0.0
        card = cards.get(row.id)
        recall = None
        if card is not None and card.last_review_at is not None:
            days = (now - _aware(card.last_review_at)).total_seconds() / 86400
            recall = fsrs.recall(card.stability, days)
        expected = mastery.expected_success(ability, row.difficulty_elo or 0.0)
        found.append((row.id, books.get(row.book_id, 0), known, recall, expected, card is not None))
    return found


def _recent(db: Session, user: UserRow) -> list[int]:
    rows = db.scalars(
        select(AnswerLogRow.question_id)
        .where(
            AnswerLogRow.user_id == user.id,
            AnswerLogRow.source == AnswerSource.quiz_game.value,
            AnswerLogRow.question_id.is_not(None),
        )
        .order_by(AnswerLogRow.id.desc())
        .limit(picker.NO_REPEAT)
    ).all()
    return list(reversed(rows))


def _fill(db: Session, user: UserRow, row: QuizSessionRow, avoid: list[int]) -> None:
    """Pick the session's questions now (A14)."""
    mode = QuizMode(row.mode)
    rows = _pool(db, user, _assets(db, user, mode, row.book_id))
    now = utcnow()
    candidates = [c for c in _candidates(db, user, rows, now) if c[0] not in avoid]
    row.question_ids = picker.pick(
        candidates,
        SESSION_SIZE,
        _recent(db, user),
        seed=random.randrange(2**31),
        mix_courses=mode != QuizMode.one_book,
    )
    row.prepared_at = now


# --- Sessions ----------------------------------------------------------------------------------


def _owned(db: Session, user: UserRow, session_id: int) -> QuizSessionRow:
    row = db.get(QuizSessionRow, session_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "Quiz session not found", 404)
    return row


def start(db: Session, user: UserRow, body: QuizStart) -> QuizSessionView:
    """A new sitting: the first session starts at once, the next one is prepared meanwhile."""
    if body.mode == QuizMode.one_book:
        from src.books.service import get_book_for

        if body.book_id is None:
            raise AppError("VALIDATION_ERROR", "Choose a Book for one-Book mode", 422)
        get_book_for(db, user, body.book_id)
    row = QuizSessionRow(
        user_id=user.id,
        mode=body.mode.value,
        book_id=body.book_id if body.mode == QuizMode.one_book else None,
        number=1,
        status=QuizSessionStatus.active.value,
        wrong_streak_limit=SURVIVAL_WRONG if body.mode == QuizMode.survival else None,
        timer=body.timer,
        started_at=utcnow(),
    )
    db.add(row)
    db.flush()
    _fill(db, user, row, [])
    if not row.question_ids:
        db.rollback()
        raise AppError("NOT_ENOUGH_CONTENT", "No questions yet: add notes to your Books", 422)
    _queue_next(db, row)
    db.commit()
    return view(db, user, row.id)


def _queue_next(db: Session, row: QuizSessionRow) -> QuizSessionRow:
    nxt = QuizSessionRow(
        user_id=row.user_id,
        mode=row.mode,
        book_id=row.book_id,
        number=row.number + 1,
        status=QuizSessionStatus.preparing.value,
        wrong_streak_limit=row.wrong_streak_limit,
        timer=row.timer,
    )
    db.add(nxt)
    db.flush()
    return nxt


def _next_of(db: Session, row: QuizSessionRow) -> QuizSessionRow | None:
    return db.scalars(
        select(QuizSessionRow)
        .where(
            QuizSessionRow.user_id == row.user_id,
            QuizSessionRow.id > row.id,
            QuizSessionRow.number == row.number + 1,
        )
        .order_by(QuizSessionRow.id)
    ).first()


def _previous_of(db: Session, row: QuizSessionRow) -> QuizSessionRow | None:
    return db.scalars(
        select(QuizSessionRow)
        .where(
            QuizSessionRow.user_id == row.user_id,
            QuizSessionRow.id < row.id,
            QuizSessionRow.number == row.number - 1,
        )
        .order_by(QuizSessionRow.id.desc())
    ).first()


def prepare(db: Session, user: UserRow, row: QuizSessionRow) -> None:
    """Fill a session that is still being prepared. Does not commit."""
    if row.status != QuizSessionStatus.preparing.value:
        return
    before = _previous_of(db, row)
    _fill(db, user, row, list(before.question_ids) if before else [])
    row.status = QuizSessionStatus.ready.value


@jobs.register("quiz.prepare", every=timedelta(minutes=1))
def prepare_job(db: Session, user: UserRow, now: datetime) -> None:
    """Prepare the next sessions while the student answers (Quiz game)."""
    waiting = db.scalars(
        select(QuizSessionRow).where(
            QuizSessionRow.user_id == user.id,
            QuizSessionRow.status == QuizSessionStatus.preparing.value,
        )
    ).all()
    for row in waiting:
        prepare(db, user, row)
    if waiting:
        db.commit()


def _ready_at(db: Session, row: QuizSessionRow) -> datetime | None:
    """When a prepared session may start: 30 s after the one before ended; None while that one
    still runs."""
    before = _previous_of(db, row)
    if before is None:
        return _aware(row.created_at)
    if before.finished_at is None:
        return None
    return _aware(before.finished_at) + timedelta(seconds=MIN_PREP_S)


def begin(db: Session, user: UserRow, session_id: int) -> QuizSessionView:
    """Start a prepared session (the progress bar is full)."""
    row = _owned(db, user, session_id)
    if row.status == QuizSessionStatus.active.value:
        return view(db, user, row.id)
    if row.status == QuizSessionStatus.finished.value:
        raise AppError("QUIZ_NOT_READY", "This session is over", 409)
    prepare(db, user, row)
    ready = _ready_at(db, row)
    now = utcnow()
    if ready is None or now < ready:
        left = MIN_PREP_S if ready is None else int((ready - now).total_seconds()) + 1
        db.commit()
        raise AppError(
            "QUIZ_NOT_READY", "The next session is not ready yet", 409, {"seconds": left}
        )
    if not row.question_ids:
        raise AppError("NOT_ENOUGH_CONTENT", "No questions left in these Books", 422)
    row.status, row.started_at = QuizSessionStatus.active.value, now
    _queue_next(db, row)
    db.commit()
    return view(db, user, row.id)


def _answered(db: Session, row: QuizSessionRow) -> list[AnswerLogRow]:
    return list(
        db.scalars(
            select(AnswerLogRow)
            .where(AnswerLogRow.quiz_session_id == row.id)
            .order_by(AnswerLogRow.id)
        )
    )


def view(db: Session, user: UserRow, session_id: int) -> QuizSessionView:
    """A session with its next question (no answer shown) and, for the next session, when its
    progress bar is full."""
    row = _owned(db, user, session_id)
    if row.status == QuizSessionStatus.preparing.value:
        prepare(db, user, row)
        db.commit()
    done = {log.question_id for log in _answered(db, row)}
    question = None
    if row.status == QuizSessionStatus.active.value:
        left = [q for q in row.question_ids if q not in done]
        if left:
            q = db.get(QuestionRow, left[0])
            question = QuizQuestion(
                id=q.id,
                number=len(done) + 1,
                total=len(row.question_ids),
                type=q.type,
                text=q.text,
                options=q.options or [],
                asset_id=q.asset_id,
                book_id=q.book_id,
            )
    nxt = _next_of(db, row)
    return QuizSessionView(
        session=QuizSession.model_validate(row),
        question=question,
        ready_at=_ready_at(db, row) if row.status != QuizSessionStatus.active.value else None,
        next_session_id=nxt.id if nxt else None,
    )


def answer(db: Session, user: UserRow, session_id: int, body: QuizAnswer) -> QuizFeedback:
    """Grade one answer, update mastery, stars, the FSRS card and the session (A16, S7, A14)."""
    from src.practice.answers import record_answer

    row = _owned(db, user, session_id)
    if row.status != QuizSessionStatus.active.value:
        raise AppError("QUIZ_NOT_READY", "This session is not running", 409)
    logs = _answered(db, row)
    if body.question_id not in row.question_ids:
        raise AppError("NOT_FOUND", "Question not in this session", 404)
    if body.question_id in {log.question_id for log in logs}:
        raise AppError("ALREADY_ANSWERED", "This question was answered", 409)
    question = db.get(QuestionRow, body.question_id)
    credit = grading.grade_objective(Question.model_validate(question), body.answer)
    log = record_answer(
        db,
        user,
        AnswerLogCreate(
            source=AnswerSource.quiz_game,
            question_id=question.id,
            asset_id=question.asset_id,
            quiz_session_id=row.id,
            answer=body.answer,
            credit=credit,
            certainty=body.certainty,
            time_ms=body.time_ms,
        ),
        commit=False,
    )
    _review_card(db, user, question, credit, body)
    row.answered += 1
    row.correct = round(row.correct + log.credit, 3)
    wrong = sum(1 for one in [*logs, log] if one.credit < 0.5)
    stop = row.wrong_streak_limit is not None and wrong >= row.wrong_streak_limit
    if stop or row.answered >= len(row.question_ids):
        _finish(db, user, row)
    db.commit()
    nxt = _next_of(db, row)
    return QuizFeedback(
        question_id=question.id,
        credit=log.credit,
        correct=log.credit >= 1,
        correct_answer=question.correct_answer,
        explanation=question.explanation or "",
        answered=row.answered,
        total=len(row.question_ids),
        finished=row.status == QuizSessionStatus.finished.value,
        next_session_id=nxt.id if nxt else None,
    )


def _review_card(
    db: Session, user: UserRow, question: QuestionRow, credit: float, body: QuizAnswer
) -> None:
    card = db.scalar(
        select(ReviewCardRow).where(
            ReviewCardRow.user_id == user.id, ReviewCardRow.question_id == question.id
        )
    )
    if card is None:
        card = ReviewCardRow(user_id=user.id, question_id=question.id, asset_id=question.asset_id)
        db.add(card)
    now = utcnow()
    sure = body.certainty is not None and body.certainty.value == "sure"
    grade = fsrs.grade_of(credit, sure, fast=(body.time_ms or FAST_MS) < FAST_MS)
    state, stability, difficulty, due = fsrs.review(
        CardState(card.state or "new"),
        card.stability or 0,
        card.difficulty or 0,
        _aware(card.last_review_at),
        now,
        grade,
    )
    card.state, card.stability, card.difficulty = state.value, stability, difficulty
    card.due_at, card.last_review_at = due, now
    card.reps = (card.reps or 0) + 1
    card.lapses = (card.lapses or 0) + (grade == fsrs.AGAIN)


def _finish(db: Session, user: UserRow, row: QuizSessionRow) -> None:
    """End a session: its minutes count as study time, gaps over 10 minutes cut (A22)."""
    from src.progress import study_time

    row.status, row.finished_at = QuizSessionStatus.finished.value, utcnow()
    started = _aware(row.started_at) or _aware(row.created_at)
    times = [_aware(log.created_at) for log in _answered(db, row)]
    for a, b in study_time.session_intervals(started, _aware(row.finished_at), times):
        study_time._add(
            db, user, StudyTimeSource.quiz_game, a, b, ref_id=row.id, book_id=row.book_id
        )


def leave(db: Session, user: UserRow, session_id: int) -> QuizSummary:
    """The student leaves (or the session ended): the summary card, results per Course."""
    row = _owned(db, user, session_id)
    if row.status == QuizSessionStatus.active.value:
        _finish(db, user, row)
        db.commit()
    nxt = _next_of(db, row)
    courses = _per_course(db, [row.id])
    return QuizSummary(
        session=QuizSession.model_validate(row),
        score=round(100 * row.correct / row.answered, 1) if row.answered else 0,
        courses=courses.get(row.id, []),
        next_session_id=nxt.id if nxt else None,
    )


def _per_course(db: Session, session_ids: list[int]) -> dict[int, list[QuizCourseResult]]:
    rows = db.execute(
        select(
            AnswerLogRow.quiz_session_id,
            AnswerLogRow.course_id,
            func.count(),
            func.sum(AnswerLogRow.credit),
        )
        .where(AnswerLogRow.quiz_session_id.in_(session_ids))
        .group_by(AnswerLogRow.quiz_session_id, AnswerLogRow.course_id)
    ).all()
    found: dict[int, list[QuizCourseResult]] = {}
    for session_id, course_id, count, total in rows:
        found.setdefault(session_id, []).append(
            QuizCourseResult(course_id=course_id, answered=count, correct=round(total or 0, 3))
        )
    return found


def records(db: Session, user: UserRow, course_id: int | None = None) -> list[QuizRecord]:
    """Quiz records: one per finished session and Course, newest first; in "all Books" mode
    every answer counts for its own Course (Quiz game step 4)."""
    sessions = db.scalars(
        select(QuizSessionRow)
        .where(
            QuizSessionRow.user_id == user.id,
            QuizSessionRow.status == QuizSessionStatus.finished.value,
        )
        .order_by(QuizSessionRow.finished_at.desc(), QuizSessionRow.id.desc())
    ).all()
    by_session = _per_course(db, [s.id for s in sessions])
    found = []
    for session in sessions:
        for result in by_session.get(session.id, []):
            if course_id is not None and result.course_id != course_id:
                continue
            found.append(
                QuizRecord(
                    session_id=session.id,
                    mode=session.mode,
                    finished_at=session.finished_at,
                    course_id=result.course_id,
                    answered=result.answered,
                    correct=result.correct,
                    score=round(100 * result.correct / result.answered, 1),
                )
            )
    return found


# --- Due cards → review missions (A05) ---------------------------------------------------------


def due_cards(db: Session, user: UserRow, until: datetime) -> dict[int, int]:
    """Due cards per Book, only for Books (or assets) the student chose to schedule."""
    rows = db.execute(
        select(BookRow.id, func.count())
        .select_from(ReviewCardRow)
        .join(AssetRow, AssetRow.id == ReviewCardRow.asset_id)
        .join(BookRow, BookRow.id == AssetRow.book_id)
        .join(CourseRow, CourseRow.id == BookRow.course_id)
        .where(
            ReviewCardRow.user_id == user.id,
            ReviewCardRow.due_at <= until,
            BookRow.deleted_at.is_(None),
            AssetRow.deleted_at.is_(None),
            CourseRow.archived.is_(False),
            (BookRow.schedule.is_(True)) | (AssetRow.schedule.is_(True)),
        )
        .group_by(BookRow.id)
    ).all()
    return {book_id: count for book_id, count in rows}
