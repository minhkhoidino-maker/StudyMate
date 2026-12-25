"""Quiz game "Luyện liên tục" (A14, v2 WP15).

Sessions of up to 15 questions from one Book or all Books, picked by `picker.py`; each answer is
graded by rules (A16), goes through seam S7 (mastery, luck checks, stars) and updates the
question's FSRS card. While a session runs the next one is prepared (lazy job, or when it is
asked for); it can start 30 s after the last one ended at the earliest. "3 wrong answers and it
stops" ends a session at the third wrong answer. Results count per Course (quiz records), the
minutes count as study time (A22), and due cards come back as review missions (A05).
"""

import logging
import random
import re
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, LLMError, get_llm, load_prompt
from src.ai.mode import ai_available
from src.auth import ai_key
from src.books.access import visible_book_ids
from src.books.assets import (
    asset_for_ai,
    asset_format,
    asset_text,
    ensure_image_read,
    is_ai_content_asset,
)
from src.core import jobs
from src.core.errors import AppError
from src.db import SessionLocal, utcnow
from src.exams import checks, grading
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
    QuizGameBatch,
    QuizMode,
    QuizQuestion,
    QuizRecord,
    QuizRecordDetail,
    QuizRecordItem,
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
    LectureLessonRow,
    LectureRow,
    LectureUnitRow,
    MasteryStateRow,
    QuestionRow,
    QuizSessionRow,
    ReviewCardRow,
    UserRow,
)
from src.practice import fsrs, mastery, picker
from src.safeguards.source_tag import source_tag

SESSION_SIZE = 15
MIN_PREP_S = 30  # the progress bar between two sessions
SURVIVAL_WRONG = 3
# v2.21: Quiz Game uses multiple_choice and true_false only (fill_blank removed)
GAME_TYPES = (QuestionType.multiple_choice, QuestionType.true_false)
FAST_MS = 8000  # a sure right answer faster than this is "easy" for FSRS
QUIZ_SOURCE_BUDGET = 6000  # fits cleanly within 8000 TPM limits (e.g. Groq free tier)
QUIZ_PER_SOURCE_CHARS = 1800
QUIZ_TIMEOUT_FLOOR_S = 90.0
_SOURCE_TAG_RE = re.compile(r"</?source[^>]*>")
_LOG = logging.getLogger(__name__)
_PREGEN_INFLIGHT: set[int] = set()


def _aware(moment: datetime | None) -> datetime | None:
    from datetime import UTC

    return None if moment is None else moment if moment.tzinfo else moment.replace(tzinfo=UTC)


# --- The pool ----------------------------------------------------------------------------------


def _llm(db: Session, user: UserRow) -> LLMClient:
    """Use the student's own key if configured, else hard tier (with automatic fallback).
    Enforces a generous timeout floor so `.env` LLM_TIMEOUT_S=20 never cuts quiz calls short."""
    from src.lecture.service import _raise_timeout_floor

    user_key = ai_key.chat_key(db, user)
    if user_key:
        client = get_llm(user_key=user_key)
    else:
        try:
            client = get_llm(tier="hard")
        except TypeError:
            client = get_llm()
    _raise_timeout_floor(client, QUIZ_TIMEOUT_FLOOR_S)
    return client


def _target_count(assets: list[AssetRow], sources: list[str]) -> int:
    """Proportional question count (1–15) based on actual content length & flashcard items so
    short lessons never force repetitive or padded questions."""
    body_words = sum(len(_SOURCE_TAG_RE.sub(" ", s).split()) for s in sources)
    card_items = sum(
        len((a.content or {}).get("cards") or []) + len((a.content or {}).get("items") or [])
        for a in assets
    )
    if body_words < 25 and card_items < 2:
        return max(1, min(2, card_items or 1))
    estimated = max(round(body_words / 50), card_items, 3)
    return max(3, min(SESSION_SIZE, estimated))


def _resolve_lecture_scope(
    db: Session,
    user: UserRow,
    lecture_id: int | None,
    unit_id: int | None,
    lesson_id: int | None,
) -> tuple[int | None, LectureUnitRow | None, LectureLessonRow | None]:
    """Verify visibility and resolve lecture/unit/lesson rows when scoped."""
    from src.lecture.service import _visible

    if lesson_id is not None:
        lesson = db.get(LectureLessonRow, lesson_id)
        if lesson is None:
            raise AppError("NOT_FOUND", "Lesson not found", 404)
        _visible(db, user, lesson.lecture_id)
        return lesson.lecture_id, None, lesson
    if unit_id is not None:
        unit = db.get(LectureUnitRow, unit_id)
        if unit is None:
            raise AppError("NOT_FOUND", "Unit not found", 404)
        _visible(db, user, unit.lecture_id)
        return unit.lecture_id, unit, None
    if lecture_id is not None:
        _visible(db, user, lecture_id)
    return lecture_id, None, None


def _assets(
    db: Session,
    user: UserRow,
    mode: QuizMode,
    book_id: int | None,
    lecture_id: int | None = None,
    *,
    unit_id: int | None = None,
    lesson_id: int | None = None,
) -> list[AssetRow]:
    """The assets questions may come from (lesson, unit, lecture, one book, or all books)."""
    if lesson_id is not None or unit_id is not None or lecture_id is not None:
        from src.lecture.service import _placeholder, _visible

        lec_id, unit, lesson = _resolve_lecture_scope(db, user, lecture_id, unit_id, lesson_id)
        lec = _visible(db, user, lec_id)
        scoped_aids: list[int] = []
        if lesson is not None:
            scoped_aids = list(lesson.asset_ids or [])
        elif unit is not None:
            unit_lessons = db.scalars(
                select(LectureLessonRow).where(LectureLessonRow.unit_id == unit.id)
            ).all()
            seen: set[int] = set()
            for aid in [
                *(unit.asset_ids or []),
                *(a for ls in unit_lessons for a in (ls.asset_ids or [])),
            ]:
                if aid not in seen:
                    seen.add(aid)
                    scoped_aids.append(aid)
        if scoped_aids:
            rows = db.scalars(
                select(AssetRow)
                .where(AssetRow.id.in_(scoped_aids), AssetRow.deleted_at.is_(None))
                .order_by(AssetRow.book_id, AssetRow.id)
            ).all()
            filtered = [r for r in rows if not _placeholder(r)]
            if filtered:
                return filtered
        if not lec.book_ids:
            return []
        rows = db.scalars(
            select(AssetRow)
            .where(AssetRow.book_id.in_(lec.book_ids), AssetRow.deleted_at.is_(None))
            .order_by(AssetRow.book_id, AssetRow.id)
        ).all()
        return [r for r in rows if not _placeholder(r)]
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


def _is_valid_game_question(row: QuestionRow) -> bool:
    """Only accept valid MC (4 distinct options) or single/multi-statement True/False rows."""
    if row.type == QuestionType.true_false.value:
        opts = [str(o or "").strip() for o in (row.options or []) if str(o or "").strip()]
        if not opts or [o.lower() for o in opts] == ["true", "false"]:
            return row.correct_answer in ("true", "false")
        parts = (row.correct_answer or "").split("|")
        return (
            2 <= len(opts) <= 4
            and len(set(opts)) == len(opts)
            and len(parts) == len(opts)
            and all(p in ("true", "false") for p in parts)
        )
    if row.type == QuestionType.multiple_choice.value:
        opts = [str(o or "").strip() for o in (row.options or []) if str(o or "").strip()]
        return len(opts) == 4 and len(set(opts)) == 4 and row.correct_answer in opts
    return False


def _pool(
    db: Session,
    user: UserRow,
    assets: list[AssetRow],
    *,
    lecture_id: int | None = None,
    unit_id: int | None = None,
    lesson_id: int | None = None,
    refresh: bool = False,
    reuse_cached: bool = False,
    allow_ai: bool = True,
) -> tuple[list[QuestionRow], int]:
    """AI-authored MC/TF questions for these assets, scaled to actual content size."""
    ids = [a.id for a in assets]
    if not ids:
        return [], 0

    sources, focus_mode, exercise_aids = _quiz_sources(
        db, assets, lecture_id, unit_id=unit_id, lesson_id=lesson_id, user=user
    )
    target = _target_count(assets, sources) if sources else 0
    target_lang = checks.dominant_language(sources, fallback=user.language or "en")

    def found() -> list[QuestionRow]:
        raw = list(
            db.scalars(
                select(QuestionRow).where(
                    QuestionRow.asset_id.in_(ids),
                    QuestionRow.type.in_([t.value for t in GAME_TYPES]),
                    QuestionRow.status != QuestionStatus.rejected.value,
                    QuestionRow.by_ai.is_(True),
                )
            )
        )
        return [
            r
            for r in raw
            if _is_valid_game_question(r)
            and checks.question_matches_language(
                r.text,
                r.options,
                r.explanation,
                target_lang,
                qtype=r.type,
            )
        ]

    rows = found()
    desired_ex = 0
    if exercise_aids and target > 0 and focus_mode != "none":
        share = {"heavy_exercise": 0.9, "mixed_exercise": 0.65, "light_exercise": 0.45}.get(
            focus_mode, 0.0
        )
        desired_ex = min(target, max(1, round(target * share))) if share > 0 else 0
    need_topup = (len(rows) == 0) if reuse_cached else (len(rows) < target)
    if allow_ai and target > 0 and (refresh or need_topup):
        wanted = target if refresh else max(target - len(rows), 1)
        _generate_with_ai(
            db,
            user,
            assets,
            sources=sources,
            wanted=wanted,
            known={_norm(r.text) for r in rows},
            asked_texts=[r.text for r in rows[-15:]],
            lecture_id=lecture_id,
            have_cached=len(rows) if not refresh else 0,
            target_lang=target_lang,
            focus_mode=focus_mode,
        )
        rows = found()
    if desired_ex > 0 and len(rows) > target:
        ex_pool = [r for r in rows if r.asset_id in exercise_aids]
        other_pool = [r for r in rows if r.asset_id not in exercise_aids]
        picked_ex = ex_pool[: max(desired_ex, target - len(other_pool))]
        rows = picked_ex + other_pool[: max(0, target - len(picked_ex))]
    return rows, max(1, target) if rows else 0


def ready_status(
    db: Session,
    user: UserRow,
    *,
    mode: QuizMode = QuizMode.all_books,
    book_id: int | None = None,
    lecture_id: int | None = None,
    unit_id: int | None = None,
    lesson_id: int | None = None,
) -> dict[str, int | bool]:
    """Check cached Quiz Game readiness without calling AI."""
    if lesson_id is not None or unit_id is not None or lecture_id is not None:
        lecture_id, _, _ = _resolve_lecture_scope(db, user, lecture_id, unit_id, lesson_id)
    elif mode == QuizMode.one_book and book_id is not None:
        from src.books.service import get_book_for

        get_book_for(db, user, book_id)
    assets = _assets(db, user, mode, book_id, lecture_id, unit_id=unit_id, lesson_id=lesson_id)
    rows, _ = _pool(
        db,
        user,
        assets,
        lecture_id=lecture_id,
        unit_id=unit_id,
        lesson_id=lesson_id,
        allow_ai=False,
    )
    generating = lecture_id is not None and lecture_id in _PREGEN_INFLIGHT
    return {"ready": len(rows) > 0, "count": len(rows), "generating": generating}


def pregenerate_for_lecture(user_id: int, lecture_id: int) -> None:
    """Background task: pre-generate Quiz Game questions right after a lecture is created."""
    if lecture_id in _PREGEN_INFLIGHT:
        return
    _PREGEN_INFLIGHT.add(lecture_id)
    try:
        with SessionLocal() as db:
            user = db.get(UserRow, user_id)
            if user is None or not ai_available(user):
                return
            assets = _assets(db, user, QuizMode.all_books, None, lecture_id)
            if not assets:
                return
            _pool(db, user, assets, lecture_id=lecture_id, allow_ai=True)
            db.commit()
    except AppError as exc:
        _LOG.info("Background quiz pregen skipped for lecture %s: %s", lecture_id, exc.message)
    except Exception:
        _LOG.exception("Background quiz pregen failed for lecture %s", lecture_id)
    finally:
        _PREGEN_INFLIGHT.discard(lecture_id)


def _norm(text: str) -> str:
    return " ".join(grading.normalize(text).split())


def _quiz_sources(
    db: Session,
    assets: list[AssetRow],
    lecture_id: int | None,
    *,
    unit_id: int | None = None,
    lesson_id: int | None = None,
    user: UserRow | None = None,
) -> tuple[list[str], str, set[int]]:
    """Build `<source>` blocks, prioritizing exercise/formula content within budget."""
    raw_asset_scores: dict[int, float] = {}
    for a in assets:
        raw_body = asset_text(a).strip()
        fmt = str((a.content or {}).get("format") or "")
        raw_asset_scores[a.id] = checks.exercise_signal(raw_body, a.title, fmt) if raw_body else 0.0
    exercise_aids = {
        aid for aid, score in raw_asset_scores.items() if score >= checks.EXERCISE_THRESHOLD
    }

    candidates: list[tuple[int, int, str, str, float, str]] = []
    covered: set[int] = set()
    allowed_asset_ids: set[int] | None = None

    if lesson_id is not None:
        lessons = db.scalars(
            select(LectureLessonRow).where(LectureLessonRow.id == lesson_id)
        ).all()
        allowed_asset_ids = {
            aid for ls in lessons for aid in (ls.asset_ids or [])
        }
    elif unit_id is not None:
        lessons = db.scalars(
            select(LectureLessonRow)
            .where(LectureLessonRow.unit_id == unit_id)
            .order_by(LectureLessonRow.position, LectureLessonRow.id)
        ).all()
        unit = db.get(LectureUnitRow, unit_id)
        allowed_asset_ids = set(unit.asset_ids or []) if unit else set()
        allowed_asset_ids.update(aid for ls in lessons for aid in (ls.asset_ids or []))
    elif lecture_id is not None:
        lessons = db.scalars(
            select(LectureLessonRow)
            .where(LectureLessonRow.lecture_id == lecture_id)
            .order_by(LectureLessonRow.id)
        ).all()
    else:
        lessons = []

    if lessons:
        asset_ids_set = {a.id for a in assets}
        for ls in lessons:
            if not (ls.content_markdown and ls.content_markdown.strip()):
                continue
            matched = [aid for aid in (ls.asset_ids or []) if aid in asset_ids_set]
            rep_aid = next(
                (aid for aid in matched if aid in exercise_aids),
                matched[0] if matched else assets[0].id,
            )
            body = ls.content_markdown.strip()
            ex_score = checks.exercise_signal(body, ls.title)
            candidates.append((len(candidates), rep_aid, ls.title, body, ex_score, "lesson"))
            covered.update(ls.asset_ids or [])

    for a in assets:
        if allowed_asset_ids is not None and allowed_asset_ids and a.id not in allowed_asset_ids:
            continue
        if allowed_asset_ids is not None and not allowed_asset_ids and candidates:
            continue
        a = ensure_image_read(db, user, a)
        if not is_ai_content_asset(a, db=db):
            continue
        body = asset_for_ai(a, db=db).strip()
        if not body:
            continue
        ex_score = raw_asset_scores.get(a.id, 0.0)
        if a.id in covered and candidates and ex_score < checks.EXERCISE_THRESHOLD:
            continue
        candidates.append((len(candidates), a.id, a.title, body, ex_score, asset_format(a)))

    candidates.sort(
        key=lambda item: (0 if item[4] >= checks.EXERCISE_THRESHOLD else 1, -item[4], item[0])
    )
    sources: list[str] = []
    chosen_scores: list[tuple[int, float]] = []
    budget = QUIZ_SOURCE_BUDGET
    for _, aid, title, body, ex_score, src_type in candidates:
        chunk = checks.smart_excerpt(body, min(QUIZ_PER_SOURCE_CHARS, max(350, budget)))
        if not chunk:
            continue
        chunk_score = max(ex_score, checks.exercise_signal(chunk, title))
        attrs: dict[str, object] = {"id": aid, "file": title, "page": 1, "type": src_type}
        if chunk_score >= checks.EXERCISE_THRESHOLD:
            attrs["kind"] = "exercise"
        sources.append(source_tag(chunk, **attrs))
        chosen_scores.append((len(chunk), chunk_score))
        budget -= len(chunk)
        if budget <= 0:
            break
    focus_mode, _ = checks.exercise_profile(chosen_scores)
    return sources, focus_mode, exercise_aids


def _generate_with_ai(
    db: Session,
    user: UserRow,
    assets: list[AssetRow],
    *,
    sources: list[str],
    wanted: int,
    known: set[str],
    asked_texts: list[str],
    lecture_id: int | None,
    have_cached: int,
    target_lang: str,
    focus_mode: str = "none",
) -> int:
    """Ask AI to author conceptual MC & True/False questions grounded in the student's materials."""
    if not ai_available(user):
        if have_cached >= 1:
            return 0
        raise AppError(
            "AI_UNAVAILABLE",
            "AI is turned off. Please enable AI in Settings to generate Quiz Game questions.",
            503,
            {"reason": "disabled"},
        )

    if not sources or wanted <= 0:
        return 0

    lang_name = "Vietnamese" if target_lang == "vi" else "English"
    header = [
        f"Requested questions (maximum — fewer if material has fewer distinct concepts): {wanted}",
        f"Student level: {getattr(user, 'learner_level', None) or 'university'}",
        f"Target language: {lang_name}",
    ]
    if focus_mode == "heavy_exercise":
        header.append(
            "Material focus: EXERCISE_HEAVY — generate ~85-100% applied calculation, "
            "formula application, code-tracing, or problem-solving questions."
        )
    elif focus_mode == "mixed_exercise":
        header.append(
            "Material focus: MIXED_WITH_EXERCISES — prioritize `kind=\"exercise\"` sources: "
            "make ~60-70% quick problem-solving/formula questions and ~30-40% conceptual."
        )
    elif focus_mode == "light_exercise":
        header.append(
            "Material focus: LIGHT_EXERCISE — prioritize `kind=\"exercise\"` sources cleanly: "
            "make ~40-50% quick problem-solving/formula questions and ~50-60% conceptual."
        )
    if lecture_id is not None:
        lec = db.get(LectureRow, lecture_id)
        if lec is not None:
            header.append(f"Lecture: {lec.title}")
    if asked_texts:
        header.append("Already asked (do not repeat):")
        header.extend(f"- {t[:140]}" for t in asked_texts[:12])

    prompt_body = "\n".join(header) + "\n\n" + "\n\n".join(sources)
    try:
        batch = _llm(db, user).generate_json(load_prompt("quiz_game"), prompt_body, QuizGameBatch)
    except LLMError as exc:
        if have_cached >= 1:
            return 0
        raise AppError(
            "AI_UNAVAILABLE",
            "AI timed out or is temporarily busy while making quiz questions. Please try again.",
            503,
            {"reason": "error", "detail": str(exc)[:180]},
        ) from exc

    by_id = {a.id: a for a in assets}
    fallback_asset = assets[0]
    added = 0
    for draft in batch.questions:
        stem = draft.text.strip()
        if not stem or _norm(stem) in known:
            continue
        asset = by_id.get(draft.asset_id) if draft.asset_id else fallback_asset
        asset = asset or fallback_asset

        if draft.type == "true_false":
            norm_tf = checks.normalize_true_false(draft.options, draft.correct_answer)
            if norm_tf is None:
                continue
            options, correct = norm_tf
        else:
            norm_mc = checks.normalize_multiple_choice(draft.options, draft.correct_answer)
            if norm_mc is None:
                continue
            options, correct = norm_mc

        expl = (draft.explanation or "").strip()[:600]
        if not checks.question_matches_language(
            stem, options, expl, target_lang, qtype=draft.type
        ):
            continue

        known.add(_norm(stem))
        db.add(
            QuestionRow(
                exam_id=None,
                asset_id=asset.id,
                book_id=asset.book_id,
                position=0,
                type=draft.type,
                text=stem[:600],
                options=options,
                correct_answer=correct,
                explanation=expl,
                topic=(draft.topic or asset.title or "")[:120],
                source_chunk_id=None,
                difficulty_elo=0.0,
                gen_confidence=0.95,
                by_ai=True,
                status=QuestionStatus.verified.value,
            )
        )
        added += 1
    if added:
        db.flush()
    return added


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


def _fill(
    db: Session,
    user: UserRow,
    row: QuizSessionRow,
    avoid: list[int],
    *,
    unit_id: int | None = None,
    lesson_id: int | None = None,
    refresh: bool = False,
    reuse_cached: bool = False,
    allow_ai: bool = True,
) -> None:
    """Pick the session's questions now (A14), sized to match available content."""
    mode = QuizMode(row.mode)
    assets = _assets(
        db, user, mode, row.book_id, row.lecture_id, unit_id=unit_id, lesson_id=lesson_id
    )
    rows, target = _pool(
        db,
        user,
        assets,
        lecture_id=row.lecture_id,
        unit_id=unit_id,
        lesson_id=lesson_id,
        refresh=refresh,
        reuse_cached=reuse_cached,
        allow_ai=allow_ai,
    )
    now = utcnow()
    candidates = [c for c in _candidates(db, user, rows, now) if c[0] not in avoid]
    if not candidates and rows:
        candidates = _candidates(db, user, rows, now)
    recent = [] if reuse_cached else _recent(db, user)
    picked = picker.pick(
        candidates,
        min(SESSION_SIZE, target or SESSION_SIZE),
        recent,
        seed=random.randrange(2**31),
        mix_courses=mode != QuizMode.one_book and row.lecture_id is None,
    )
    if not picked and candidates and recent:
        picked = picker.pick(
            candidates,
            min(SESSION_SIZE, target or SESSION_SIZE),
            [],
            seed=random.randrange(2**31),
            mix_courses=mode != QuizMode.one_book and row.lecture_id is None,
        )
    row.question_ids = picked
    row.prepared_at = now


# --- Sessions ----------------------------------------------------------------------------------


def _owned(db: Session, user: UserRow, session_id: int) -> QuizSessionRow:
    row = db.get(QuizSessionRow, session_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "Quiz session not found", 404)
    return row


def start(db: Session, user: UserRow, body: QuizStart) -> QuizSessionView:
    """A new sitting: the first session starts at once, the next one is prepared meanwhile."""
    scoped_lecture_id = body.lecture_id
    if body.lesson_id is not None or body.unit_id is not None or body.lecture_id is not None:
        scoped_lecture_id, _, _ = _resolve_lecture_scope(
            db, user, body.lecture_id, body.unit_id, body.lesson_id
        )
    elif body.mode == QuizMode.one_book:
        from src.books.service import get_book_for

        if body.book_id is None:
            raise AppError("VALIDATION_ERROR", "Choose a Book for one-Book mode", 422)
        get_book_for(db, user, body.book_id)
    scoped_book = (
        body.book_id
        if body.mode == QuizMode.one_book and scoped_lecture_id is None
        else None
    )
    row = QuizSessionRow(
        user_id=user.id,
        mode=body.mode.value,
        book_id=scoped_book,
        lecture_id=scoped_lecture_id,
        number=1,
        status=QuizSessionStatus.active.value,
        wrong_streak_limit=SURVIVAL_WRONG if body.mode == QuizMode.survival else None,
        timer=body.timer,
        started_at=utcnow(),
    )
    db.add(row)
    db.flush()
    _fill(
        db,
        user,
        row,
        [],
        unit_id=body.unit_id,
        lesson_id=body.lesson_id,
        refresh=body.refresh,
        reuse_cached=body.reuse_cached,
    )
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
        lecture_id=row.lecture_id,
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
    """Fill a session that is still being prepared from cached questions only (no background AI)."""
    if row.status != QuizSessionStatus.preparing.value:
        return
    before = _previous_of(db, row)
    _fill(db, user, row, list(before.question_ids) if before else [], allow_ai=False)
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
        try:
            prepare(db, user, row)
        except AppError:
            continue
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
    if question is None:
        raise AppError("NOT_FOUND", "Question not found", 404)
    try:
        credit = grading.grade_objective(Question.model_validate(question), body.answer)
    except ValidationError:
        # Defensive fallback for legacy malformed MC rows (e.g. 3 options saved before v2.21 fix)
        given = body.answer.strip()
        credit = (
            1.0
            if given and grading.normalize(given) == grading.normalize(question.correct_answer)
            else 0.0
        )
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


def record_detail(
    db: Session, user: UserRow, session_id: int, course_id: int | None = None
) -> QuizRecordDetail:
    """Detailed per-question review of a Quiz Game session (Quiz game)."""
    row = _owned(db, user, session_id)
    logs = _answered(db, row)
    if course_id is not None:
        logs = [lg for lg in logs if lg.course_id == course_id]
    q_ids = [lg.question_id for lg in logs if lg.question_id is not None]
    q_map: dict[int, QuestionRow] = {}
    if q_ids:
        q_map = {
            q.id: q
            for q in db.scalars(select(QuestionRow).where(QuestionRow.id.in_(q_ids))).all()
        }
    items: list[QuizRecordItem] = []
    for lg in logs:
        if lg.question_id is None:
            continue
        q = q_map.get(lg.question_id)
        if q is None:
            continue
        items.append(
            QuizRecordItem(
                question_id=q.id,
                type=q.type,
                text=q.text,
                options=list(q.options or []),
                student_answer=lg.answer or "",
                correct_answer=q.correct_answer or "",
                explanation=q.explanation or "",
                credit=round(lg.credit, 3),
                right=lg.credit >= 0.5,
                course_id=lg.course_id,
            )
        )
    answered = len(logs)
    correct = round(sum(lg.credit for lg in logs), 3)
    score = round(100 * correct / answered, 1) if answered else 0.0
    return QuizRecordDetail(
        session_id=row.id,
        mode=row.mode,
        finished_at=row.finished_at,
        answered=answered,
        correct=correct,
        score=score,
        items=items,
    )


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
