"""Exams from Books and assets (v2 WP08): the rules write the questions (A07), the exam gets a
level and a star value (A09), and wrong answers go back into a Book as a quiz or flash cards.

Specs: docs/v2/04 Algorithms/A07, A09 and docs/v2/03 Features/Exam module.md. Exams from Library
files (`service.create_exam`) keep their own way until the Library goes."""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, LLMError, get_llm, load_prompt
from src.ai.mode import ai_available
from src.auth import ai_key
from src.books import blend
from src.books.assets import (
    asset_for_ai,
    asset_format,
    asset_text,
    create_asset,
    ensure_image_read,
    get_asset_for,
    is_ai_content_asset,
)
from src.books.service import get_book_for, owned_course
from src.core.errors import AppError
from src.exams import checks, difficulty
from src.exams.grading import default_rubric, is_vietnamese, key_words, normalize
from src.lecture.service import _visible as _visible_lecture
from src.models.schemas import (
    AssetCreate,
    AssetOrigin,
    ChangedBy,
    Difficulty,
    ExamAiBatch,
    ExamCreate,
    ExamStatus,
    QuestionDraft,
    QuestionStatus,
    QuestionType,
    RubricCriterion,
    WrongAnswersAsset,
)
from src.models.tables import (
    AnswerLogRow,
    AssetRow,
    AttemptRow,
    BookRow,
    ExamRow,
    LectureLessonRow,
    LectureRow,
    LectureUnitRow,
    QuestionRow,
    UserRow,
)
from src.progress.mastery import weak_topics
from src.safeguards.source_tag import source_tag

MIN_QUESTIONS = 5  # the smallest exam
PAST_SHARE = 0.3  # at most this part of a personalized exam repeats earlier mistakes
MAX_HISTORY = 500
EXAM_BATCH_MAX = 12
EXAM_SOURCE_BUDGET = 9000
EXAM_PER_SOURCE_CHARS = 2200
EXAM_TIMEOUT_FLOOR_S = 90.0
_TYPE_WEIGHTS: dict[QuestionType, float] = {
    QuestionType.multiple_choice: 0.45,
    QuestionType.true_false: 0.25,
    QuestionType.short_answer: 0.18,
    QuestionType.essay: 0.12,
}
_TYPE_ORDER: dict[QuestionType, int] = {
    QuestionType.multiple_choice: 0,
    QuestionType.true_false: 1,
    QuestionType.short_answer: 2,
    QuestionType.essay: 3,
}
_LOG = logging.getLogger(__name__)


# --- Sources -------------------------------------------------------------------------------------


def source_assets(db: Session, user: UserRow, body: ExamCreate) -> list[AssetRow]:
    """The assets an exam is made from: chosen assets, Books, a Course, or a Lecture."""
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
    if body.source_lecture_id:
        lec = _visible_lecture(db, user, body.source_lecture_id)
        lec_asset_ids: list[int] = []
        lesson_q = select(LectureLessonRow).where(LectureLessonRow.lecture_id == lec.id)
        if body.source_lesson_ids:
            lesson_q = lesson_q.where(LectureLessonRow.id.in_(body.source_lesson_ids))
        elif body.source_unit_ids:
            lesson_q = lesson_q.where(LectureLessonRow.unit_id.in_(body.source_unit_ids))
        for ls in db.scalars(lesson_q.order_by(LectureLessonRow.position, LectureLessonRow.id)):
            lec_asset_ids.extend(ls.asset_ids or [])
        if not body.source_lesson_ids:
            unit_q = select(LectureUnitRow).where(LectureUnitRow.lecture_id == lec.id)
            if body.source_unit_ids:
                unit_q = unit_q.where(LectureUnitRow.id.in_(body.source_unit_ids))
            for u in db.scalars(unit_q.order_by(LectureUnitRow.position, LectureUnitRow.id)):
                lec_asset_ids.extend(u.asset_ids or [])
        if lec_asset_ids:
            q = select(AssetRow).where(
                AssetRow.id.in_(lec_asset_ids), AssetRow.deleted_at.is_(None)
            )
            found |= {asset.id: asset for asset in db.scalars(q.order_by(AssetRow.id))}
        elif not body.source_unit_ids and not body.source_lesson_ids:
            book_ids += list(lec.book_ids or [])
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


# --- AI exam generation (matches Quiz Game quality; MC / TF / Short / Essay) ----------------


def _llm(db: Session, user: UserRow) -> LLMClient:
    """Use the student's own key if configured, else hard tier with generous timeout floor."""
    from src.lecture.service import _raise_timeout_floor

    user_key = ai_key.chat_key(db, user)
    if user_key:
        client = get_llm(user_key=user_key)
    else:
        try:
            client = get_llm(tier="hard")
        except TypeError:
            client = get_llm()
    _raise_timeout_floor(client, EXAM_TIMEOUT_FLOOR_S)
    return client


def _allocate_counts(total: int, types: list[QuestionType]) -> dict[QuestionType, int]:
    """Allocate `total` questions across `types` using realistic exam weights."""
    clean = [t for t in dict.fromkeys(types) if t in _TYPE_WEIGHTS]
    if not clean:
        clean = [QuestionType.multiple_choice]
    ordered = sorted(clean, key=lambda t: _TYPE_ORDER[t])
    if total <= len(ordered):
        return {t: 1 for t in ordered[:total]}
    counts = {t: 1 for t in ordered}
    rem = total - len(ordered)
    weight_sum = sum(_TYPE_WEIGHTS[t] for t in ordered) or 1.0
    raw = {t: rem * _TYPE_WEIGHTS[t] / weight_sum for t in ordered}
    for t in ordered:
        add = int(raw[t])
        counts[t] += add
        rem -= add
    for t in sorted(ordered, key=lambda k: (-(raw[k] - int(raw[k])), _TYPE_ORDER[k]))[:rem]:
        counts[t] += 1
    return counts


def _exam_sources(
    db: Session,
    assets: list[AssetRow],
    weak_ids: set[int],
    user: UserRow | None = None,
    lecture_id: int | None = None,
    unit_ids: list[int] | None = None,
    lesson_ids: list[int] | None = None,
) -> tuple[list[str], dict[int, float], str, set[int]]:
    """Build `<source>` blocks: weak & exercise/formula sources prioritized within budget."""
    ordered_assets = sorted(assets, key=lambda a: (0 if a.id in weak_ids else 1, a.id))
    book_ids = list({a.book_id for a in ordered_assets})
    asset_hard = {
        a.id: float((a.measure or {}).get("difficulty") or 0.5) for a in ordered_assets
    }
    raw_asset_scores: dict[int, float] = {}
    for a in ordered_assets:
        raw_body = asset_text(a).strip()
        fmt = str((a.content or {}).get("format") or "")
        raw_asset_scores[a.id] = checks.exercise_signal(raw_body, a.title, fmt) if raw_body else 0.0
    exercise_aids = {
        aid for aid, score in raw_asset_scores.items() if score >= checks.EXERCISE_THRESHOLD
    }

    candidates: list[tuple[int, int, str, str, float, str]] = []
    covered: set[int] = set()

    if lecture_id:
        lesson_q = select(LectureLessonRow).where(LectureLessonRow.lecture_id == lecture_id)
        if lesson_ids:
            lesson_q = lesson_q.where(LectureLessonRow.id.in_(lesson_ids))
        elif unit_ids:
            lesson_q = lesson_q.where(LectureLessonRow.unit_id.in_(unit_ids))
        lessons = db.scalars(
            lesson_q.order_by(LectureLessonRow.position, LectureLessonRow.id)
        ).all()
        asset_ids_set = {a.id for a in ordered_assets}
        for ls in lessons:
            md = (ls.content_markdown or "").strip()
            if not md:
                continue
            matched_aids = [aid for aid in (ls.asset_ids or []) if aid in asset_ids_set]
            covered.update(matched_aids)
            ex_score = max(
                (raw_asset_scores.get(aid, 0.0) for aid in matched_aids),
                default=0.0,
            )
            candidates.append(
                (
                    len(candidates),
                    matched_aids[0] if matched_aids else -ls.id,
                    ls.title or "Lecture Lesson",
                    md,
                    ex_score,
                    "lecture_lesson",
                )
            )
    elif book_ids and ordered_assets:
        lectures = db.scalars(
            select(LectureRow)
            .where(LectureRow.user_id == ordered_assets[0].user_id)
            .order_by(LectureRow.id.desc())
        ).all()
        lec_ids = [lec.id for lec in lectures if set(lec.book_ids or []) & set(book_ids)]
        if lec_ids:
            lessons = db.scalars(
                select(LectureLessonRow)
                .where(LectureLessonRow.lecture_id.in_(lec_ids))
                .order_by(LectureLessonRow.id)
            ).all()
            asset_ids_set = {a.id for a in ordered_assets}
            for ls in lessons:
                if not (ls.content_markdown and ls.content_markdown.strip()):
                    continue
                matched_aids = [aid for aid in (ls.asset_ids or []) if aid in asset_ids_set]
                if not matched_aids:
                    continue
                body = ls.content_markdown.strip()
                ex_score = checks.exercise_signal(body, ls.title)
                rep_aid = next(
                    (aid for aid in matched_aids if aid in exercise_aids), matched_aids[0]
                )
                candidates.append((len(candidates), rep_aid, ls.title, body, ex_score, "lesson"))
                covered.update(matched_aids)

    for a in ordered_assets:
        a = ensure_image_read(db, user, a)
        if not is_ai_content_asset(a, db=db):
            continue
        body = asset_for_ai(a, db=db).strip()
        if not body:
            continue
        ex_score = raw_asset_scores.get(a.id, 0.0)
        # Keep un-covered assets, plus exercise-rich raw assets not already covered cleanly
        if a.id in covered and candidates and ex_score < checks.EXERCISE_THRESHOLD:
            continue
        candidates.append((len(candidates), a.id, a.title, body, ex_score, asset_format(a)))

    candidates.sort(
        key=lambda item: (
            0 if item[1] in weak_ids else 1,
            0 if item[4] >= checks.EXERCISE_THRESHOLD else 1,
            -item[4],
            item[0],
        )
    )
    sources: list[str] = []
    chosen_scores: list[tuple[int, float]] = []
    budget = EXAM_SOURCE_BUDGET
    for _, aid, title, body, ex_score, src_type in candidates:
        chunk = checks.smart_excerpt(body, min(EXAM_PER_SOURCE_CHARS, max(350, budget)))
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
    return sources, asset_hard, focus_mode, exercise_aids


def _normalize_rubric(raw: list[RubricCriterion], vietnamese: bool) -> list[RubricCriterion]:
    """Ensure essay rubric has 2–4 distinct criteria whose weights add up to 100."""
    clean: list[RubricCriterion] = []
    seen: set[str] = set()
    for c in raw or []:
        name = (c.name or "").strip()
        if not name or checks.normalize(name) in seen or c.weight <= 0:
            continue
        seen.add(checks.normalize(name))
        clean.append(RubricCriterion(name=name[:120], weight=c.weight))
    if not (2 <= len(clean) <= 4):
        return default_rubric(vietnamese)
    total = sum(c.weight for c in clean)
    if total != 100:
        scaled = [max(1, round(c.weight * 100 / total)) for c in clean]
        scaled[0] += 100 - sum(scaled)
        if any(w <= 0 for w in scaled):
            return default_rubric(vietnamese)
        clean = [RubricCriterion(name=c.name, weight=w) for c, w in zip(clean, scaled, strict=True)]
    return clean


def _generate_with_ai(
    db: Session,
    user: UserRow,
    assets: list[AssetRow],
    *,
    sources: list[str],
    asset_hard: dict[int, float],
    counts: dict[QuestionType, int],
    aim: Difficulty,
    topic: str | None,
    taken: list[str],
    target_lang: str,
    focus_mode: str = "none",
    exercise_aids: set[int] | None = None,
) -> list[QuestionDraft]:
    """Generate personalized exam questions via AI in batches, keeping essays last."""
    if not ai_available(user):
        raise AppError(
            "AI_UNAVAILABLE",
            "AI is turned off. Please enable AI in Settings to generate an exam.",
            503,
            {"reason": "disabled"},
        )
    if not sources:
        raise AppError(
            "NOT_ENOUGH_CONTENT",
            "Not enough content for an exam: add notes to these Books or assets first",
            422,
            {"questions": 0, "needed": MIN_QUESTIONS},
        )

    total_wanted = sum(counts.values())
    if total_wanted <= 0:
        return []

    by_id = {a.id: a for a in assets}
    fallback_asset = assets[0]
    seen = {checks.dedupe_key(t) for t in taken}
    asked_texts = list(taken[-15:])
    remaining = dict(counts)
    collected: list[QuestionDraft] = []
    client = _llm(db, user)
    prompt_tmpl = load_prompt("exam_from_books")

    ex_set = set(exercise_aids or ())
    ex_share = {"heavy_exercise": 0.9, "mixed_exercise": 0.65, "light_exercise": 0.45}.get(
        focus_mode, 0.0
    )
    desired_ex_total = round(total_wanted * ex_share) if ex_share > 0 else 0
    collected_ex = 0

    for _round in range(5):
        left_total = sum(v for v in remaining.values() if v > 0)
        if left_total <= 0:
            break
        batch_cap = min(EXAM_BATCH_MAX, left_total)
        # Proportional slice for this call
        batch_counts: dict[QuestionType, int] = {}
        assigned = 0
        active_types = [
            t for t in sorted(remaining, key=lambda k: _TYPE_ORDER[k]) if remaining[t] > 0
        ]
        for t in active_types:
            share = max(1, round(remaining[t] * batch_cap / left_total))
            take_n = min(remaining[t], share, batch_cap - assigned)
            if take_n > 0:
                batch_counts[t] = take_n
                assigned += take_n
        while assigned < batch_cap:
            added_one = False
            for t in active_types:
                cur = batch_counts.get(t, 0)
                if cur < remaining[t] and assigned < batch_cap:
                    batch_counts[t] = cur + 1
                    assigned += 1
                    added_one = True
            if not added_one:
                break

        target_desc = ", ".join(f"{t.value}: {n}" for t, n in batch_counts.items())
        lang_name = "Vietnamese" if target_lang == "vi" else "English"
        header = [
            f"Target counts ({sum(batch_counts.values())} total): {target_desc}",
            f"Difficulty: {aim.value}",
            f"Student level: {getattr(user, 'learner_level', None) or 'university'}",
            f"Target language: {lang_name}",
        ]
        batch_total = sum(batch_counts.values())
        if focus_mode == "heavy_exercise":
            header.append(
                "Material focus: EXERCISE_HEAVY — write ~85-100% applied problem-solving, "
                "formula calculation, worked variations, or edge-case questions."
            )
        elif focus_mode == "mixed_exercise":
            header.append(
                "Material focus: MIXED_WITH_EXERCISES — prioritize `kind=\"exercise\"` sources: "
                "write ~60-70% applied exercise/formula questions and ~30-40% conceptual."
            )
        elif focus_mode == "light_exercise":
            header.append(
                "Material focus: LIGHT_EXERCISE — include `kind=\"exercise\"` sources cleanly: "
                "write ~40-50% applied exercise/formula questions and ~50-60% conceptual."
            )
        if desired_ex_total > 0 and batch_total > 0:
            rem_ex = max(0, desired_ex_total - collected_ex)
            batch_ex = min(batch_total, max(rem_ex, round(batch_total * ex_share)))
            header.append(
                f"Target exercise/formula questions in this batch: {batch_ex} of {batch_total}"
            )
        if topic:
            header.append(f"Topic focus (must stay on this topic): {topic}")
        if asked_texts:
            header.append("Already asked (do not repeat):")
            header.extend(f"- {t[:140]}" for t in asked_texts[-15:])
        prompt_body = "\n".join(header) + "\n\n" + "\n\n".join(sources)

        try:
            batch = client.generate_json(prompt_tmpl, prompt_body, ExamAiBatch)
        except LLMError as exc:
            if collected:
                _LOG.warning("Exam AI batch failed after %d questions: %s", len(collected), exc)
                break
            raise AppError(
                "AI_UNAVAILABLE",
                "AI timed out or is temporarily busy while creating exam questions.",
                503,
                {"reason": "error", "detail": str(exc)[:180]},
            ) from exc

        added_round = 0
        for item in batch.questions:
            qtype = QuestionType(item.type)
            if qtype not in remaining:
                continue
            stem = item.text.strip()
            key = checks.dedupe_key(stem)
            if not stem or key in seen:
                continue
            asset = by_id.get(item.asset_id) if item.asset_id else fallback_asset
            asset = asset or fallback_asset

            options: list[str] = []
            correct = item.correct_answer.strip()
            rubric: list[RubricCriterion] = []
            if qtype == QuestionType.multiple_choice:
                norm_mc = checks.normalize_multiple_choice(item.options, correct)
                if norm_mc is None:
                    continue
                options, correct = norm_mc
            elif qtype == QuestionType.true_false:
                norm_tf = checks.normalize_true_false(item.options, correct)
                if norm_tf is None:
                    continue
                options, correct = norm_tf
            elif not correct:
                continue
            elif qtype == QuestionType.essay:
                rubric = _normalize_rubric(item.rubric, target_lang == "vi")

            expl = (item.explanation or "").strip()[:1400]
            if not checks.question_matches_language(
                stem,
                options,
                expl,
                target_lang,
                rubric_names=[r.name for r in rubric],
                correct_answer=correct,
                qtype=qtype.value,
            ):
                continue

            seen.add(key)
            asked_texts.append(stem)
            hard = asset_hard.get(asset.id, 0.5)
            collected.append(
                QuestionDraft(
                    type=qtype,
                    text=stem[:1200],
                    options=options,
                    correct_answer=correct[:2500],
                    explanation=expl,
                    topic=(item.topic or asset.title or "")[:120],
                    rubric=rubric,
                    asset_id=asset.id,
                    book_id=asset.book_id,
                    difficulty=difficulty.estimate(hard, qtype),
                    confidence=0.95,
                    reused=False,
                )
            )
            remaining[qtype] = max(0, remaining[qtype] - 1)
            if (
                asset.id in ex_set
                or checks.exercise_signal(f"{stem}\n{correct}") >= checks.EXERCISE_THRESHOLD
            ):
                collected_ex += 1
            added_round += 1
            if len(collected) >= total_wanted:
                break
        if added_round == 0:
            break

    return collected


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
    """Create a draft exam from Books, assets, or a Course using AI-authored questions."""
    _blocked(body)
    assets = source_assets(db, user, body)
    settings = body.settings
    types = [t for t in dict.fromkeys(settings.types) if t != QuestionType.fill_blank]
    if not types:
        raise AppError(
            "VALIDATION_ERROR",
            "Choose at least one question type (fill_blank is not supported)",
            422,
        )
    wanted = settings.num_questions
    weak: set[int] = set()
    again: list[QuestionRow] = []
    if settings.personalized:
        ids = [asset.id for asset in assets]
        weak = {state.asset_id for state in weak_topics(db, user)} & set(ids)
        again = past_mistakes(db, user, ids, types)[: int(wanted * PAST_SHARE)]

    sources, asset_hard, focus_mode, exercise_aids = _exam_sources(
        db,
        assets,
        weak,
        user=user,
        lecture_id=body.source_lecture_id,
        unit_ids=body.source_unit_ids,
        lesson_ids=body.source_lesson_ids,
    )
    plain_words = sum(len(s.split()) for s in sources)
    if not sources or plain_words < 15:
        raise AppError(
            "NOT_ENOUGH_CONTENT",
            "Not enough content for an exam: add more to these assets or allow more question types",
            422,
            {"questions": 0, "needed": MIN_QUESTIONS},
        )
    target_lang = checks.dominant_language(sources, fallback=user.language or "en")
    if again:
        again = [
            row
            for row in again
            if checks.question_matches_language(
                row.text,
                row.options,
                row.explanation,
                target_lang,
                rubric_names=[
                    c.get("name", "") for c in (row.rubric or []) if isinstance(c, dict)
                ],
                correct_answer=row.correct_answer,
                qtype=row.type,
            )
        ]
    if body.topic:
        topic_words = key_words(body.topic)
        joined = normalize(" ".join(sources))
        if topic_words and not all(w in joined for w in topic_words):
            raise AppError(
                "NOT_ENOUGH_CONTENT", f"Nothing about “{body.topic}” in these sources", 422
            )
    needed = max(0, wanted - len(again))
    counts = _allocate_counts(needed, types) if needed > 0 else {}
    picked = (
        _generate_with_ai(
            db,
            user,
            assets,
            sources=sources,
            asset_hard=asset_hard,
            counts=counts,
            aim=_wanted_difficulty(body),
            topic=body.topic,
            taken=[row.text for row in again],
            target_lang=target_lang,
            focus_mode=focus_mode,
            exercise_aids=exercise_aids,
        )
        if needed > 0
        else []
    )
    if len(picked) + len(again) < MIN_QUESTIONS:
        raise AppError(
            "NOT_ENOUGH_CONTENT",
            "Not enough content for an exam: add more to these assets or allow more question types",
            422,
            {"questions": len(picked) + len(again), "needed": MIN_QUESTIONS},
        )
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
    combined: list[tuple[int, int, dict[str, Any]]] = []
    for idx, draft in enumerate(picked):
        combined.append((_TYPE_ORDER.get(draft.type, 9), idx, _fields(draft, off)))
    for idx, row in enumerate(again, start=len(picked)):
        copied = {field: getattr(row, field) for field in COPIED}
        combined.append((_TYPE_ORDER.get(QuestionType(row.type), 9), idx, copied))
    combined.sort(key=lambda item: (item[0], item[1]))
    for position, (_, _, cols) in enumerate(combined):
        db.add(QuestionRow(exam_id=exam.id, position=position, **cols))
    db.flush()
    rate(db, user, exam)
    db.commit()
    return exam


def another(
    db: Session, user: UserRow, asset: AssetRow, row: QuestionRow, others: list[QuestionRow]
) -> dict[str, Any]:
    """The fields of a different question of the same type from the same asset (EXM-04)."""
    kind = QuestionType(row.type)
    if kind == QuestionType.fill_blank:
        kind = QuestionType.multiple_choice
    sources, asset_hard, focus_mode, exercise_aids = _exam_sources(
        db, [asset], set(), user=user
    )
    target_lang = checks.dominant_language(sources, fallback=user.language or "en")
    found = _generate_with_ai(
        db,
        user,
        [asset],
        sources=sources,
        asset_hard=asset_hard,
        counts={kind: 1},
        aim=Difficulty.mixed,
        topic=None,
        taken=[other.text for other in others],
        target_lang=target_lang,
        focus_mode=focus_mode,
        exercise_aids=exercise_aids,
    )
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
        opts = [str(o or "").strip() for o in (row.get("options") or []) if str(o or "").strip()]
        if len(opts) >= 2 and [o.lower() for o in opts] != ["true", "false"]:
            ans_parts = str(row["correct_answer"]).split("|")
            lines = [
                f"{chr(97 + idx)}) {opt}"
                for idx, opt in enumerate(opts)
            ]
            true_lbl = "Đúng" if vietnamese else "True"
            false_lbl = "Sai" if vietnamese else "False"
            ans_lines = [
                f"{chr(97 + idx)}) "
                f"{true_lbl if idx < len(ans_parts) and ans_parts[idx] == 'true' else false_lbl}"
                for idx in range(len(opts))
            ]
            return f"{text}\n" + "\n".join(lines), " · ".join(ans_lines)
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
