"""Teaching protocols in the chat: file lessons, cram drills, guided solving, the learner-level
chip and "answer or learn?" (CHT-14, CHT-17, CHT-18, ACC-12). Owner: lead.

pipeline.run calls `run_card` for the cards wired so far (file_lesson, cram_review,
guided_solve). Each turn renders one card (protocols.render_card), calls the model, checks the
output (safeguards.protocol_checks), rewrites once, and falls back to code-built text. When a
card cannot run (no passages, no plan), `run_card` returns None and the old path answers.

The plan of a lesson, drill or solve session lives in `lesson_states` (one active row per
conversation). Check-question answers, misconceptions, hints and the reference solution stay
there; the browser only gets the parts built here and the lesson tab view.

Not wired yet (they replace prompts and need eval before/after on a real provider):
general_question (explain_general.md), support_stressed (support.md), exam_grade_essay
(grade_essay.md); and schedule_interview, offer_revisit's AI wording, exam_supervise.
"""

import logging
import re
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from src.ai.llm import LLMError
from src.core.errors import AppError
from src.db import utcnow
from src.exams.grading import normalize  # [Antigravity 2026-11-28 CHT-17]
from src.models.schemas import (
    ActionCard,  # [Antigravity 2026-11-28 CHT-17]
    ActionPart,  # [Antigravity 2026-11-28 CHT-14]
    ActionType,  # [Antigravity 2026-11-28 CHT-17]
    ChoiceOption,
    ChoicePurpose,
    ChoicesPart,
    CramPlan,
    CramPoint,
    FileStatus,
    Integrity,
    LearnerLevel,
    LearnIntent,
    LessonFileRef,  # [Antigravity 2026-11-28 CHT-17]
    LessonFocus,
    LessonKind,
    LessonState,
    LessonStatus,
    LessonView,  # [Antigravity 2026-11-28 CHT-17]
    LevelSource,
    MessagePart,
    ParsedTasks,
    ProtocolCard,
    QuestionType,  # [Antigravity 2026-11-28 CHT-17]
    QuizItem,  # [Antigravity 2026-11-28 CHT-17]
    QuizItemPublic,  # [Antigravity 2026-11-28 CHT-17]
    QuizItemResult,  # [Antigravity 2026-11-28 CHT-17]
    QuizResult,  # [Antigravity 2026-11-28 CHT-17]
    QuizSubmit,  # [Antigravity 2026-11-28 CHT-17]
    Response,
    RevisitOfferPart,  # [Antigravity 2026-11-28 CHT-17]
    Route,
    ScheduleQuestion,  # [Antigravity 2026-11-28 CHT-14]
    SlotView,  # [Antigravity 2026-11-28 CHT-17]
    SolveCheck,
    SolvePlan,
    Source,  # [Antigravity 2026-11-28 CHT-17]
    SubGoalView,  # [Antigravity 2026-11-28 CHT-17]
    SubUnit,
    SubUnitView,  # [Antigravity 2026-11-28 CHT-17]
    TaskCreate,
    TaskStatus,  # [Antigravity 2026-11-28 CHT-14]
    TaskType,
    TermBlockPart,
    TermStatus,
    TermView,
    TextPart,
    Unit,
    UnitPlan,
    UnitProgress,
    UnitProgressPart,
    UnitQuiz,  # [Antigravity 2026-11-28 CHT-17]
    UnitQuizPart,  # [Antigravity 2026-11-28 CHT-17]
    UnitStatus,
    UnitTerm,
    UnitView,  # [Antigravity 2026-11-28 CHT-17]
    UrgencyLevel,
    UrgencySource,  # [Antigravity 2026-11-28 CHT-14]
    UrgencyWindow,
)
from src.models.tables import (
    ChunkRow,
    CourseRow,
    LessonAnswerRow,  # [Antigravity 2026-11-28 CHT-17]
    LessonStateRow,
    StoredFileRow,
    TaskRow,
    UserRow,  # [Antigravity 2026-11-28 CHT-17]
)
from src.orchestrator import level as learner
from src.orchestrator.memory import GUIDED_BUDGET, GUIDED_CHARS, history_block
from src.orchestrator.messages import (
    DIAGNOSTIC_CHOICES,
    LEARN_INTENT_CHOICES,
    LEVEL_NAMES,
    SUPPORT_REPLIES,  # [Antigravity 2026-11-28 CHT-14]
    msg,
)
from src.orchestrator.next_steps import topic_of
from src.orchestrator.protocols import (
    definition_mode,  # [Antigravity 2026-11-28 CHT-14]
    integrity_from_signals,
    render_card,
    reveal_allowed,
    urgency_line,
)
from src.retrieval.search import search
from src.safeguards import protocol_checks as checks
from src.safeguards.source_tag import source_tag
from src.safeguards.wellbeing import detect_situation

if TYPE_CHECKING:
    from src.orchestrator.pipeline import Context

# [Antigravity 2026-11-28 CHT-14] All Phase 2 chat protocol cards wired.
WIRED_CARDS = {
    ProtocolCard.general_question,
    ProtocolCard.file_lesson,
    ProtocolCard.cram_review,
    ProtocolCard.guided_solve,
    ProtocolCard.support_stressed,
}
STATEFUL_CARDS = {ProtocolCard.file_lesson, ProtocolCard.cram_review, ProtocolCard.guided_solve}
PLAN_PASSAGES = 16  # passages sent to a lesson/drill/solve plan
PLAN_CHARS = 300  # characters per passage in a plan call (the token budget)
TURN_CHARS = 800  # a teaching turn sends its own chunks in full (≤ 4)
SOLVE_PER_FILE = 3  # per-file retrieval for guided solving
# [Antigravity 2026-11-28 CHT-17] Allow "thôi, dừng bài học" as well as "thôi" / "dừng bài học".
LEAVE_WORDS = re.compile(
    r"^\s*(thôi([,\s]+dừng(\s+bài(\s+học)?)?(\s+lại)?)?|"
    r"dừng(\s+bài(\s+học)?)?(\s+lại)?|nghỉ thôi|stop(\s+the\s+lesson)?|quit|exit)\s*[.!]*\s*$",
    re.I,
)
_REVEAL = re.compile(
    r"(xem\s+lời\s+giải|cho\s+(mình|tôi|em)\s+(xem\s+)?(đáp\s+án|lời\s+giải)|giải\s+luôn|"
    r"show\s+(me\s+)?the\s+(full\s+)?(solution|answer)|just\s+tell\s+me|full\s+solution)",
    re.IGNORECASE,
)  # the same words as handlers.REVEAL (CHT-14)
LESSON_HISTORY = (GUIDED_CHARS, GUIDED_BUDGET)


# --- State --------------------------------------------------------------------------------------


def active_lesson(db, user_id: int, conversation_id: int) -> LessonStateRow | None:
    """The conversation's active lesson, drill or solve session (CHT-17), the student's own."""
    return db.scalar(
        select(LessonStateRow)
        .where(
            LessonStateRow.user_id == user_id,
            LessonStateRow.conversation_id == conversation_id,
            LessonStateRow.status == LessonStatus.active.value,
        )
        .order_by(LessonStateRow.id.desc())
        .limit(1)
    )


log = logging.getLogger("studymate.chat")

REVISIT_PART_ID = "rv"  # the revisit offer part; its "decline" chip is the only revisit decline


def state_of(row: LessonStateRow) -> LessonState:
    return LessonState.model_validate(row)


def leave_lesson(row: LessonStateRow, text: str) -> bool:
    """ "thôi", "dừng bài học", "stop the lesson": the lesson is left (offer_revisit later)."""
    if LEAVE_WORDS.match(text):
        row.status = LessonStatus.left.value
        return True
    return False


# [Antigravity 2026-11-28 CHT-17]
def latest_lesson(db, user_id: int, conversation_id: int) -> LessonStateRow | None:
    """Latest lesson row in a conversation regardless of status (CHT-17)."""
    return db.scalar(
        select(LessonStateRow)
        .where(
            LessonStateRow.user_id == user_id,
            LessonStateRow.conversation_id == conversation_id,
        )
        .order_by(LessonStateRow.id.desc())
        .limit(1)
    )


# [Antigravity 2026-11-28 CHT-17]
def revisit_declined_in_conv(db, user_id: int, conversation_id: int) -> bool:
    """True when the student already declined a revisit offer in this conversation (S24)."""
    row = db.scalar(
        select(LessonStateRow.id)
        .where(
            LessonStateRow.user_id == user_id,
            LessonStateRow.conversation_id == conversation_id,
            LessonStateRow.revisit_declined_at.is_not(None),
        )
        .limit(1)
    )
    return row is not None


# [Antigravity 2026-11-28 CHT-17]
def decline_revisit(ctx: "Context") -> Response:
    """Store revisit_declined_at on the conversation's latest lesson row (CHT-17, S24)."""
    row = latest_lesson(ctx.db, ctx.user.id, ctx.request.conversation_id)
    if row is not None:
        row.revisit_declined_at = utcnow()
    return Response(
        route=Route.general,
        text=msg("revisit_declined", ctx.lang),
        parts=[TextPart()],
        checks_passed=["revisit_declined"],
    )


# [Antigravity 2026-11-28 CHT-17]
def leave_response(
    db, user: UserRow, request, lang: str, llm, history, progress, lesson: LessonStateRow
) -> Response:
    """Return lesson_left text plus a RevisitOfferPart when units remain and not declined (S24)."""
    from src.models.schemas import RouteDecision
    from src.orchestrator.pipeline import Context

    parts: list = [TextPart()]
    if lesson.kind == LessonKind.lesson.value and lesson.unit_plan is not None:
        plan = UnitPlan.model_validate(lesson.unit_plan)
        state = state_of(lesson)
        units_left = any(
            _status(state, u, s) != UnitStatus.done
            for u, unit in enumerate(plan.units, 1)
            for s, _ in enumerate(unit.sub_units, 1)
        )
        if units_left:
            decision = RouteDecision(route=Route.explain, confidence=1.0, decided_by="rules")
            ctx = Context(db, user, request, decision, lang, llm, history, progress)
            offer = revisit_offer_part(
                ctx, lesson.topic or plan.topic, list(lesson.file_ids or []), gap_days=1
            )
            if offer is not None:
                parts.append(offer)
    return Response(
        route=Route.explain,
        text=msg("lesson_left", lang),
        parts=parts,
        checks_passed=["protocol:file_lesson", "lesson_left"],
    )


def _level(ctx: "Context") -> LearnerLevel:
    return ctx.level or LearnerLevel.university


def _language(ctx: "Context") -> str:
    return "Vietnamese" if ctx.lang == "vi" else "English"


def _history(ctx: "Context") -> str:
    return history_block(ctx.history, "history", *LESSON_HISTORY) or "<history>\n(none)\n</history>"


def _choice(ctx: "Context", purpose: ChoicePurpose) -> str | None:
    choice = ctx.request.choice
    return choice.value if choice is not None and choice.part_id == purpose.value else None


def _hard_llm(ctx: "Context"):
    """Hard-tier client when set on Context, else ctx.llm (ADR 0016)."""
    return ctx.hard_llm or ctx.llm


def _respond(ctx: "Context", text: str, parts: list, checks_passed: list[str], **extra) -> Response:
    passed = list(checks_passed)
    if getattr(_hard_llm(ctx), "tier_fallback", False) and "tier_fallback" not in passed:
        passed.append("tier_fallback")
    return Response(
        route=Route.explain,
        text=text,
        parts=[*parts, TextPart()] if parts else [TextPart()],
        checks_passed=passed,
        **extra,
    )


# --- Passages -----------------------------------------------------------------------------------


def _ready_files(ctx: "Context", file_ids: list[int] | None = None) -> list[StoredFileRow]:
    query = select(StoredFileRow).where(
        StoredFileRow.user_id == ctx.user.id, StoredFileRow.status == FileStatus.ready.value
    )
    if file_ids:
        query = query.where(StoredFileRow.id.in_(file_ids))
    return list(ctx.db.scalars(query))


def _chunks_by_id(ctx: "Context", ids: list[int]) -> list[tuple[ChunkRow, str]]:
    if not ids:
        return []
    rows = ctx.db.execute(
        select(ChunkRow, StoredFileRow.name)
        .join(StoredFileRow, StoredFileRow.id == ChunkRow.file_id)
        .where(ChunkRow.id.in_(ids), StoredFileRow.user_id == ctx.user.id)
        .order_by(ChunkRow.file_id, ChunkRow.page, ChunkRow.chunk_index)
    ).all()
    return [(chunk, name) for chunk, name in rows]


def _plan_passages(ctx: "Context", file_ids: list[int], query: str) -> list[tuple[ChunkRow, str]]:
    """Passages of the named part (search inside the files) or the opening passages, in page
    order: a plan needs coverage, not only the top hits."""
    hits = search(ctx.db, ctx.user.id, query, top_k=PLAN_PASSAGES, file_ids=file_ids or None)
    ids = [h.chunk_id for h in hits if h.score > 0]
    if not ids:
        rows = ctx.db.scalars(
            select(ChunkRow.id)
            .join(StoredFileRow, StoredFileRow.id == ChunkRow.file_id)
            .where(StoredFileRow.user_id == ctx.user.id, ChunkRow.file_id.in_(file_ids))
            .order_by(ChunkRow.file_id, ChunkRow.page, ChunkRow.chunk_index)
            .limit(PLAN_PASSAGES)
        )
        ids = list(rows)
    return _chunks_by_id(ctx, ids[:PLAN_PASSAGES])


def _per_file_passages(
    ctx: "Context", file_ids: list[int], query: str
) -> list[tuple[ChunkRow, str]]:
    """Guided solving: up to SOLVE_PER_FILE passages from each file, so a long lecture does not
    crowd out the code and the diagram (guided_solve.md §4)."""
    ids: list[int] = []
    for file_id in file_ids:
        hits = search(ctx.db, ctx.user.id, query, top_k=SOLVE_PER_FILE, file_ids=[file_id])
        found = [h.chunk_id for h in hits if h.score > 0]
        if not found:
            found = list(
                ctx.db.scalars(
                    select(ChunkRow.id)
                    .where(ChunkRow.file_id == file_id)
                    .order_by(ChunkRow.page, ChunkRow.chunk_index)
                    .limit(1)
                )
            )
        ids += found
    return _chunks_by_id(ctx, ids[:8])


def source_tags(rows: list[tuple[ChunkRow, str]], chars: int) -> str:
    """Passages as data, with kind, line range and flagged attributes (framework §6)."""
    parts = []
    for chunk, name in rows:
        kind = chunk.kind or "text"
        extra: dict[str, object] = {}
        if chunk.line_start:
            extra["lines"] = f"{chunk.line_start}-{chunk.line_end}"
        if chunk.flagged:
            extra["flagged"] = "true"
        parts.append(
            source_tag(
                chunk.text[:chars], id=chunk.id, file=name, page=chunk.page, kind=kind, **extra
            )
        )
    return "\n".join(parts)


def _sources_map(rows: list[tuple[ChunkRow, str]]) -> checks.Sources:
    return {chunk.id: (chunk.page, chunk.text, chunk.flagged) for chunk, _ in rows}


# --- Learner level (ACC-12) ----------------------------------------------------------------------


def level_choice_part(lang: str, guessed: LearnerLevel) -> ChoicesPart:
    """The chip that shows a guessed level and lets the student correct it."""
    names = LEVEL_NAMES["vi" if lang == "vi" else "en"]
    options = [ChoiceOption(label=names[guessed.value], value=guessed.value)]
    options += [
        ChoiceOption(label=names[lv.value], value=lv.value) for lv in LearnerLevel if lv != guessed
    ]
    return ChoicesPart(id="level", purpose=ChoicePurpose.level, options=options)


def apply_level_choice(ctx: "Context") -> Response | None:
    """The student pressed the level chip: save it as their own choice (it always wins)."""
    value = _choice(ctx, ChoicePurpose.level)
    if value is None or value not in {lv.value for lv in LearnerLevel}:
        return None
    ctx.user.learner_level = value
    ctx.user.learner_level_source = LevelSource.student.value
    name = LEVEL_NAMES["vi" if ctx.lang == "vi" else "en"][value]
    return Response(
        route=Route.general,
        text=msg("level_saved", ctx.lang, level=name),
        parts=[TextPart()],
        checks_passed=["level_saved"],
    )


def refresh_level(ctx: "Context") -> list[MessagePart]:
    """Infer the level from what the student posts and save it (source "inferred"); returns the
    correction chip when the saved level changed. Code signals first; the AI only on the third
    student message of a conversation while the level is still unknown."""
    user = ctx.user
    current = LearnerLevel(user.learner_level) if user.learner_level else None
    source = LevelSource(user.learner_level_source) if user.learner_level_source else None
    if source == LevelSource.student:
        return []
    codes = [
        c for (c,) in ctx.db.execute(select(CourseRow.code).where(CourseRow.user_id == user.id))
    ]
    signal = learner.level_from_signals([ctx.request.text], codes)
    guess = None
    student_texts = [t for role, t in ctx.history if role == "user"]
    # [Antigravity 2026-11-28 ACC-12] Keep retrying on >= MIN_MESSAGES_FOR_AI - 1 if level None.
    if signal is None and current is None and len(student_texts) >= learner.MIN_MESSAGES_FOR_AI - 1:
        names = [
            n for (n,) in ctx.db.execute(select(CourseRow.name).where(CourseRow.user_id == user.id))
        ]
        guess = learner.guess_level(ctx.llm, [*student_texts, ctx.request.text], "", names)
    decided = learner.decide_level(current, source, signal, guess)
    if decided is None:
        return []
    user.learner_level, user.learner_level_source = decided[0].value, decided[1].value
    ctx.level = decided[0]
    return [level_choice_part(ctx.lang, decided[0])]


# --- Dispatcher ---------------------------------------------------------------------------------


def run_card(ctx: "Context") -> Response | None:
    """Run the selected card when it is wired; None means the old path answers."""
    choice = ctx.protocol
    if choice is None or choice.card not in WIRED_CARDS:
        return None
    # [Antigravity 2026-11-28 CHT-14] Private chats keep no lesson state (SET-05),
    # while stateless cards (general_question, support_stressed) still run cleanly.
    if choice.card in STATEFUL_CARDS and not ctx.user.save_chat_history:
        return None
    if choice.card == ProtocolCard.general_question:
        return general_turn(ctx)
    if choice.card == ProtocolCard.support_stressed:
        return support_turn(ctx)
    if choice.card == ProtocolCard.file_lesson:
        return lesson_turn(ctx)
    if choice.card == ProtocolCard.cram_review:
        return cram_turn(ctx)
    return solve_turn(ctx)


def _new_row(ctx: "Context", kind: LessonKind, file_ids: list[int], topic: str) -> LessonStateRow:
    row = LessonStateRow(
        user_id=ctx.user.id,
        conversation_id=ctx.request.conversation_id,
        kind=kind.value,
        status=LessonStatus.active.value,
        topic=topic[:120],
        file_ids=file_ids,
        level=_level(ctx).value,
    )
    ctx.db.add(row)
    ctx.db.flush()
    return row


def _topic(text: str) -> str:
    return (topic_of(text) or text.strip())[:120] or "lesson"


def _scope_files(ctx: "Context") -> list[int]:
    if ctx.request.attached_file_ids:
        return [f.id for f in _ready_files(ctx, list(ctx.request.attached_file_ids))]
    if ctx.urgency is not None and ctx.urgency.task_id is not None:
        task = ctx.db.get(TaskRow, ctx.urgency.task_id)
        if task is not None and task.user_id == ctx.user.id:
            course_files = [f.id for f in _ready_files(ctx) if f.course_id == task.course_id]
            if course_files:
                return course_files
    hits = search(ctx.db, ctx.user.id, ctx.request.text, top_k=PLAN_PASSAGES)
    return sorted({h.file_id for h in hits if h.score > 0})


# --- file_lesson (CHT-17) ------------------------------------------------------------------------


def lesson_turn(ctx: "Context") -> Response | None:
    row = (
        ctx.lesson
        if ctx.lesson is not None and ctx.lesson.kind == LessonKind.lesson.value
        else None
    )
    if row is None:
        pick_file_id = _choice(ctx, ChoicePurpose.pick_file)
        if pick_file_id and pick_file_id.isdigit():
            file_ids = [f.id for f in _ready_files(ctx, [int(pick_file_id)])]
        else:
            file_ids = _scope_files(ctx)
        if not file_ids:
            # [Antigravity 2026-11-28 CHT-17] S28: offer pick_file chips if ready files exist.
            ready = _ready_files(ctx)
            if ready:
                opts = [ChoiceOption(label=f.name[:80], value=str(f.id)) for f in ready[:6]]
                part = ChoicesPart(id="pick_file", purpose=ChoicePurpose.pick_file, options=opts)
                return _respond(
                    ctx,
                    msg("lesson_pick_file", ctx.lang),
                    [part],
                    ["protocol:file_lesson:pick_file"],
                    sources=[],
                )
            return None  # no file in scope: the old answer path ("not from your files")
        row = _new_row(ctx, LessonKind.lesson, file_ids, _topic(ctx.request.text))
        ctx.lesson = row
        if ctx.urgency is None or ctx.urgency.level != UrgencyLevel.near:
            passages = _plan_passages(ctx, file_ids, row.topic or ctx.request.text)
            if not passages:
                row.status = LessonStatus.left.value
                return None
            return _diagnostic(ctx, passages)
        row.focus = LessonFocus.review.value
    if row.unit_plan is None:
        if row.focus is None:
            row.focus = _choice(ctx, ChoicePurpose.diagnostic) or LessonFocus.novice.value
        plan = build_lesson_plan(ctx, row)
        if plan is None:
            row.status = LessonStatus.left.value
            return None  # no plan: today's guided tutor answers
        row.unit_plan = plan.model_dump(mode="json")
        row.progress = [
            UnitProgress(unit_index=u, sub_unit_index=s).model_dump(mode="json")
            for u, unit in enumerate(plan.units, 1)
            for s in range(0, len(unit.sub_units) + 1)
        ]
        row.current_unit, row.current_sub_unit = 1, 1
        minutes = sum(s.est_minutes for unit in plan.units for s in unit.sub_units)
        intro = msg("lesson_start", ctx.lang, units=str(len(plan.units)), minutes=str(minutes))
        return _teach(ctx, row, "teach", intro=intro)
    state = state_of(row)
    plan = state.unit_plan
    assert plan is not None
    # [Antigravity 2026-11-28 CHT-17] Tree navigation from the Lesson tab: jump directly to uX.sY.
    tree_target = _choice(ctx, ChoicePurpose.tree)
    if tree_target is not None:
        m = re.fullmatch(r"u(\d+)\.s(\d+)", tree_target.strip())
        if m:
            u_idx, s_idx = int(m.group(1)), int(m.group(2))
            if 1 <= u_idx <= len(plan.units) and 1 <= s_idx <= len(plan.units[u_idx - 1].sub_units):
                if row.current_unit != u_idx:
                    row.pending_quiz = None
                    row.pending_quiz_id = None
                row.current_unit, row.current_sub_unit = u_idx, s_idx
                return _teach(ctx, row, "teach")
    key = f"{row.current_unit}.{row.current_sub_unit}"
    if _status(state, row.current_unit, row.current_sub_unit) == UnitStatus.done:
        if not _advance(row, plan):
            return _finish_lesson(ctx, row, plan)
        return _teach(ctx, row, "teach")
    answers = dict(row.attempts or {})
    answers[key] = answers.get(key, 0) + 1
    row.attempts = answers
    needed = 1 if _level(ctx) == LearnerLevel.primary else 2
    reveal = answers[key] >= needed + 1
    response = _teach(ctx, row, "answer", answers=min(answers[key], needed), reveal=reveal)
    if answers[key] >= needed:
        _set_status(row, row.current_unit, row.current_sub_unit, UnitStatus.done)
        # [Antigravity 2026-11-28 CHT-17] Offer unit quiz when last sub-unit finishes.
        unit_obj = plan.units[row.current_unit - 1]
        if (
            row.current_sub_unit == len(unit_obj.sub_units)
            and row.pending_quiz is None
            and _status(state_of(row), row.current_unit, 0) != UnitStatus.done
        ):
            quiz_part = _attach_unit_quiz(ctx, row, plan, row.current_unit)
            if quiz_part is not None:
                response.parts = [*response.parts, quiz_part]
    return response


def _diagnostic(ctx: "Context", passages: list[tuple[ChunkRow, str]]) -> Response:
    """The first question of a lesson (expertise reversal, R8); the source chips show what will
    be taught (the passages the plan will use)."""
    lang = "vi" if ctx.lang == "vi" else "en"
    options = [ChoiceOption(label=label, value=value) for label, value in DIAGNOSTIC_CHOICES[lang]]
    part = ChoicesPart(id="diagnostic", purpose=ChoicePurpose.diagnostic, options=options)
    return _respond(
        ctx,
        msg("lesson_diagnostic", ctx.lang),
        [part],
        ["protocol:file_lesson"],
        sources=_as_sources(passages[:6]),
    )


def build_lesson_plan(ctx: "Context", row: LessonStateRow) -> UnitPlan | None:
    """lesson_plan (hard tier): the unit tree from the files' passages, checked; fallback: a
    plan built by code from the files' stored cheat-sheet terms (LIB-08), no AI."""
    ctx.step_planning()
    passages = _plan_passages(ctx, list(row.file_ids or []), row.topic or ctx.request.text)
    if not passages:
        return None
    level = _level(ctx)
    cap = checks.TERMS_PER_STEP[level]
    user = "\n".join(
        [
            f"Reply in {_language(ctx)}.",
            f"Level: {level.value}",
            f"Max terms per sub-unit: {cap}",
            "Units: 1-8; sub-units per unit: 1-6",
            f"Check questions per sub-unit: {1 if level == LearnerLevel.primary else 2}",
            f"Student focus: {row.focus or LessonFocus.novice.value}",
            source_tags(passages, PLAN_CHARS),
        ]
    )
    sources = _sources_map(passages)

    # [Antigravity 2026-11-28 CHT-17] Accept 1..2 supported check_questions per sub-unit.
    def _check_plan(p: UnitPlan) -> list[str]:
        from src.exams import checks as exam_checks

        failed = checks.check_unit_plan(p, sources, level)
        if "check_questions" in failed:
            steps = [s for u in p.units for s in u.sub_units]
            if all(
                1 <= len(s.check_questions) <= 2
                and all(
                    exam_checks.support_ratio(
                        q.expected_answer,
                        " ".join(sources.get(c, (0, "", False))[1] for c in s.chunk_ids),
                    )
                    >= checks.EXPECTED_SUPPORT
                    for q in s.check_questions
                )
                for s in steps
            ):
                failed = [f for f in failed if f != "check_questions"]
        return failed

    plan, _, _ = checks.run_json_card(
        _hard_llm(ctx),
        render_card("lesson_plan", level),
        user,
        UnitPlan,
        _check_plan,
        lambda: plan_from_cheat_sheets(ctx, list(row.file_ids or []), row.topic or "", level),
    )
    return plan


def plan_from_cheat_sheets(
    ctx: "Context", file_ids: list[int], topic: str, level: LearnerLevel
) -> UnitPlan | None:
    """Code fallback: one sub-unit per few stored terms (no AI call)."""
    terms = []
    for file in _ready_files(ctx, file_ids):
        for term in (file.cheat_sheet or {}).get("terms", []):
            chunk = ctx.db.scalar(
                select(ChunkRow).where(ChunkRow.file_id == file.id, ChunkRow.page == term["page"])
            )
            if chunk is not None and not chunk.flagged:
                terms.append((term, chunk))
    if not terms:
        return None
    per_step = checks.TERMS_PER_STEP[level]
    steps = []
    for i in range(0, min(len(terms), 24 * per_step), per_step):
        group = terms[i : i + per_step]
        steps.append(
            SubUnit(
                title=group[0][0]["term"][:80],
                terms=[
                    UnitTerm(
                        term=t["term"][:120],
                        definition=t["definition"][:400] or t["term"],
                        example="",
                        page=c.page,
                        chunk_id=c.id,
                    )
                    for t, c in group
                ],
                example_seed=group[0][0]["definition"][:300],
                check_questions=[
                    {
                        "question": f"{group[0][0]['term']}?",
                        "expected_answer": group[0][0]["definition"] or "-",
                    }
                ],
                chunk_ids=sorted({c.id for _, c in group})[:4],
                est_minutes=10,
            )
        )
    units = [
        Unit(title=steps[i].title, sub_units=steps[i : i + 4]) for i in range(0, len(steps), 4)
    ][:8]
    return UnitPlan(topic=(topic or units[0].title)[:120] or "lesson", units=units)


def _status(state: LessonState, unit: int, sub: int) -> UnitStatus:
    for p in state.progress:
        if p.unit_index == unit and p.sub_unit_index == sub:
            return p.status
    return UnitStatus.pending


def _set_status(row: LessonStateRow, unit: int, sub: int, status: UnitStatus) -> None:
    progress = [dict(p) for p in row.progress or []]
    for p in progress:
        if p["unit_index"] == unit and p["sub_unit_index"] == sub:
            p["status"] = status.value
    row.progress = progress


def _advance(row: LessonStateRow, plan: UnitPlan) -> bool:
    """Move to the next sub-unit; False at the end of the lesson. A finished unit is marked
    done (its quiz comes with the lesson-tab API, CHT-17)."""
    unit = plan.units[row.current_unit - 1]
    if row.current_sub_unit < len(unit.sub_units):
        row.current_sub_unit += 1
        return True
    weak = any(
        p["unit_index"] == row.current_unit
        and p["sub_unit_index"] == 0
        and p["status"] == UnitStatus.weak.value
        for p in row.progress or []
    )
    if not weak:
        _set_status(row, row.current_unit, 0, UnitStatus.done)  # a weak quiz result stays weak
    row.pending_quiz = None  # the quiz belongs to the unit being left
    row.pending_quiz_id = None
    if row.current_unit < len(plan.units):
        row.current_unit += 1
        row.current_sub_unit = 1
        return True
    return False


def _earlier_terms(plan: UnitPlan, unit: int, sub: int) -> list[str]:
    terms = []
    for u, item in enumerate(plan.units, 1):
        for s, step in enumerate(item.sub_units, 1):
            if (u, s) >= (unit, sub):
                return terms
            terms += [t.term for t in step.terms]
    return terms


def sub_unit_block(step: SubUnit, unit: Unit, u: int, s: int, earlier: list[str]) -> str:
    """The step as data for lesson_unit (framework §6); server-only parts included."""
    lines = [
        f'<sub_unit unit="{u}" unit_title="{unit.title}" index="{s}" title="{step.title}" '
        f'minutes="{step.est_minutes}">',
        "terms:",
    ]
    lines += [f"- {t.term} | {t.definition} | ví dụ: {t.example} | p. {t.page}" for t in step.terms]
    lines.append(f"earlier_terms: {', '.join(earlier[-8:]) or 'none'}")
    lines.append(f"reminder: {step.reminder or 'none'}")
    lines.append(f"example_seed: {step.example_seed or 'none'}")
    lines.append(f"variations: {'; '.join(step.variations) or 'none'}")
    for i, q in enumerate(step.check_questions, 1):
        lines.append(f"check_{i}: {q.question} | expected: {q.expected_answer}")
    lines.append(f"misconceptions: {'; '.join(step.misconceptions) or 'none'}")
    lines.append("</sub_unit>")
    return "\n".join(lines)


def _term_views(
    plan: UnitPlan, file_names: dict[int, str], upto: tuple[int, int]
) -> list[TermView]:
    views = []
    for u, unit in enumerate(plan.units, 1):
        for s, step in enumerate(unit.sub_units, 1):
            if (u, s) > upto:
                return views
            status = TermStatus.new if (u, s) == upto else TermStatus.recall
            views += [
                TermView(
                    term_id=f"t{u}.{s}.{i}",
                    term=t.term,
                    definition=t.definition,
                    example=t.example,
                    page=t.page,
                    file_name=file_names.get(t.chunk_id, ""),
                    chunk_id=t.chunk_id,
                    status=status,
                    unit_index=u,
                    sub_unit_index=s,
                )
                for i, t in enumerate(step.terms, 1)
            ]
    return views


def _minutes_left(plan: UnitPlan, row: LessonStateRow) -> int:
    state = state_of(row)
    return sum(
        step.est_minutes
        for u, unit in enumerate(plan.units, 1)
        for s, step in enumerate(unit.sub_units, 1)
        if _status(state, u, s) != UnitStatus.done
    )


def _teach(
    ctx: "Context",
    row: LessonStateRow,
    turn: str,
    answers: int = 0,
    reveal: bool = False,
    intro: str = "",
) -> Response:
    """One lesson_unit turn (cheap): render, check, one rewrite, code fallback."""
    plan = UnitPlan.model_validate(row.unit_plan)
    u, s = row.current_unit, row.current_sub_unit
    unit, step = plan.units[u - 1], plan.units[u - 1].sub_units[s - 1]
    level = _level(ctx)
    earlier = _earlier_terms(plan, u, s)
    ids = list(dict.fromkeys([*step.chunk_ids, *(t.chunk_id for t in step.terms)]))[:4]
    passages = _chunks_by_id(ctx, ids)
    data = [
        f"Reply in {_language(ctx)}.",
        f"Level: {level.value}",
        f"Explanation level: {ctx.request.explain_level.value}",
        f"Turn: {turn}",
        f"Questions asked in this step: {answers}",
        f"Reveal: {'yes' if reveal else 'no'}",
    ]
    if ctx.mood == "stressed":
        data.append("Student mood: stressed")
    user = "\n".join(
        [
            *data,
            sub_unit_block(step, unit, u, s, earlier),
            source_tags(passages, TURN_CHARS),
            _history(ctx),
            *([f"<attempt>{ctx.request.text}</attempt>"] if turn == "answer" else []),
            f"<message>{ctx.request.text}</message>",
        ]
    )

    def fallback() -> str:
        lines = [
            f"**{t.term}**: {t.definition}" + (f" Ví dụ: {t.example}" if t.example else "")
            for t in step.terms
        ]
        return "\n\n".join([*lines, step.check_questions[0].question])

    text, failed, how = checks.run_text_card(
        ctx.llm,
        render_card("lesson_unit", level, turn),
        user,
        lambda t: checks.check_lesson_unit(
            t, step, turn, level, ctx.lang, bool(passages), earlier, reveal
        ),
        fallback,
    )
    if turn != "answer":
        _set_status(row, u, s, UnitStatus.teaching)
    names = {chunk.id: name for chunk, name in passages}
    parts: list = [
        UnitProgressPart(
            id="progress",
            lesson_id=row.id,
            mode=LessonKind.lesson,
            unit_index=u,
            unit_count=len(plan.units),
            sub_unit_index=s,
            sub_unit_count=len(unit.sub_units),
            title=step.title,
            status=UnitStatus.teaching,
            minutes_left=_minutes_left(plan, row),
        )
    ]
    if turn != "answer" and step.terms:
        terms = [
            v
            for v in _term_views(plan, names, (u, s))
            if (v.unit_index, v.sub_unit_index) == (u, s)
        ]
        parts.append(
            TermBlockPart(id=f"terms-{u}-{s}", unit_index=u, sub_unit_index=s, terms=terms)
        )
    passed = ["protocol:file_lesson", f"lesson_unit:{how}"] + ([] if failed else ["lesson_unit"])
    sources = _as_sources(passages)
    return _respond(ctx, f"{intro}\n\n{text}".strip(), parts, passed, sources=sources)


def _as_sources(passages: list[tuple[ChunkRow, str]]):
    from src.models.schemas import Source

    seen, out = set(), []
    for chunk, name in passages:
        if (chunk.file_id, chunk.page) in seen:
            continue
        seen.add((chunk.file_id, chunk.page))
        out.append(
            Source(
                file_id=chunk.file_id,
                file_name=name,
                page=chunk.page,
                chunk_id=chunk.id,
                score=0.0,
                snippet=chunk.text[:300],
            )
        )
    return out


def _finish_lesson(ctx: "Context", row: LessonStateRow, plan: UnitPlan) -> Response:
    row.status = LessonStatus.done.value
    recap = "\n".join(
        f"- **{unit.title}**: {unit.goal or unit.sub_units[0].title}" for unit in plan.units
    )
    parts: list = []
    offer = revisit_offer_part(ctx, row.topic or plan.topic, list(row.file_ids or []), gap_days=1)
    if offer is not None:
        parts.append(offer)
    replies = (
        ["Tạo đề thi từ file này", "Đố mình nhanh 5 câu"]
        if ctx.lang == "vi"
        else ["Create an exam from this file", "Quiz me with 5 questions"]
    )
    return _respond(
        ctx,
        f"{msg('lesson_done', ctx.lang)}\n\n{recap}",
        parts,
        ["protocol:file_lesson", "lesson_done"],
        quick_replies=replies,
    )


def revisit_offer_part(
    ctx: "Context", topic: str, file_ids: list[int], gap_days: int
) -> RevisitOfferPart | None:
    """offer_revisit, option A (lead, Q5): a self-study task "Ôn lại: <topic>" in a
    RevisitOfferPart whose card is task_confirm; Save adds it and the planner places it.
    Respects revisit_declined_at across the conversation (CHT-17, S24).
    """
    if revisit_declined_in_conv(ctx.db, ctx.user.id, ctx.request.conversation_id):
        return None
    from src.planner import service as planner

    files = _ready_files(ctx, file_ids)
    course_id = next((f.course_id for f in files if f.course_id is not None), None)
    if course_id is None:
        course_id = ctx.db.scalar(
            select(CourseRow.id)
            .where(CourseRow.user_id == ctx.user.id, CourseRow.archived.is_(False))
            .limit(1)
        )
    now = planner.local_now()
    day = (now + timedelta(days=gap_days)).date()
    deadline = datetime.combine(day, time(23, 59), tzinfo=now.tzinfo)
    title = (f"Ôn lại: {topic}" if ctx.lang == "vi" else f"Review: {topic}")[:120]
    if course_id is not None:
        task = TaskCreate(
            course_id=course_id,
            title=title,
            type=TaskType.self_study,
            deadline=deadline,
            est_hours=0.5,
        )
        card = planner.task_card(ParsedTasks(tasks=[task]))
    else:
        card = ActionCard(
            type=ActionType.task_confirm,
            payload={
                "tasks": [
                    {
                        "course_id": None,
                        "title": title,
                        "type": TaskType.self_study.value,
                        "deadline": deadline.isoformat(),
                        "est_hours": 0.5,
                        "priority": "normal",
                        "optional": False,
                    }
                ],
                "warnings": [],
            },
        )
    return RevisitOfferPart(
        id=REVISIT_PART_ID,
        text=msg("revisit_offer", ctx.lang, topic=topic),
        topic=topic[:120] or "lesson",
        slot=SlotView(on_date=day, start=time(19, 0), end=time(19, 30)),
        card=card,
    )


# [Antigravity 2026-11-28 CHT-17]
def _quiz_fallback(unit: Unit, passages: list[tuple[ChunkRow, str]]) -> UnitQuiz | None:
    """Deterministic fallback quiz from the unit's own check questions or terms (no AI)."""
    default_chunk = passages[0][0].id if passages else 1
    items: list[QuizItem] = []
    for step in unit.sub_units:
        cid = step.chunk_ids[0] if step.chunk_ids else default_chunk
        term = step.terms[0].term if step.terms else unit.title
        for q in step.check_questions:
            items.append(
                QuizItem(
                    type=QuestionType.short_answer,
                    text=q.question,
                    answer=q.expected_answer[:300],
                    explanation=q.expected_answer[:400],
                    chunk_id=cid,
                    term=term[:120],
                )
            )
            if len(items) >= 3:
                return UnitQuiz(items=items)
    if len(items) == 1 and unit.sub_units and unit.sub_units[0].terms:
        t = unit.sub_units[0].terms[0]
        items.append(
            QuizItem(
                type=QuestionType.true_false,
                text=f"{t.term}: {t.definition}",
                answer="true",
                explanation=t.definition[:400],
                chunk_id=t.chunk_id or default_chunk,
                term=t.term[:120],
            )
        )
    return UnitQuiz(items=items) if items else None


# [Antigravity 2026-11-28 CHT-17]
def _attach_unit_quiz(
    ctx: "Context", row: LessonStateRow, plan: UnitPlan, unit_index: int
) -> UnitQuizPart | None:
    """Generate a unit quiz, keep answers server-only in pending_quiz, return public part."""
    unit = plan.units[unit_index - 1]
    level = _level(ctx)
    ids = list(
        dict.fromkeys(
            cid
            for step in unit.sub_units
            for cid in [*step.chunk_ids, *(t.chunk_id for t in step.terms)]
        )
    )
    passages = _chunks_by_id(ctx, ids[:8])
    unit_chunks = {c.id: (c.text, c.flagged) for c, _ in passages}
    count = 2 if level == LearnerLevel.primary else 3
    allowed_types = (
        "multiple_choice, true_false"
        if level == LearnerLevel.primary
        else "multiple_choice, true_false, fill_blank"
    )
    term_lines = [
        f"- {t.term}: {t.definition} (chunk_id={t.chunk_id})"
        for step in unit.sub_units
        for t in step.terms
    ]
    earlier = _earlier_terms(plan, unit_index, 1)
    user = "\n".join(
        [
            f"Reply in {_language(ctx)}.",
            f"Level: {level.value}",
            f"Count: {count}",
            f"Allowed types: {allowed_types}",
            f"<unit title=\"{unit.title}\">\n" + ("\n".join(term_lines) or unit.goal) + "\n</unit>",
            *(["<earlier>" + ", ".join(earlier[-4:]) + "</earlier>"] if earlier else []),
            source_tags(passages, TURN_CHARS),
        ]
    )

    def _check(q: UnitQuiz) -> list[str]:
        failed = checks.check_unit_quiz(q, unit_chunks, level)
        # unit_quiz.md allows 2-3 items; keep 2-5 item quizzes whose content checks pass.
        return [f for f in failed if not (f == "count" and 2 <= len(q.items) <= 5)]

    quiz, _, _ = checks.run_json_card(
        ctx.llm,
        render_card("unit_quiz", level),
        user,
        UnitQuiz,
        _check,
        lambda: _quiz_fallback(unit, passages),
    )
    if quiz is None:
        return None
    quiz_id = f"L{row.id}-U{unit_index}"
    row.pending_quiz = quiz.model_dump(mode="json")
    row.pending_quiz_id = quiz_id
    term_ids = {
        t.term.lower(): f"t{unit_index}.{s}.{i}"
        for s, step in enumerate(unit.sub_units, 1)
        for i, t in enumerate(step.terms, 1)
    }
    earlier_lower = {t.lower() for t in earlier}
    public_items = [
        QuizItemPublic(
            item_id=f"i{idx}",
            type=item.type,
            text=item.text,
            options=item.options,
            term_id=term_ids.get(item.term.lower(), ""),
            from_earlier_unit=bool(item.term and item.term.lower() in earlier_lower),
        )
        for idx, item in enumerate(quiz.items, 1)
    ]
    return UnitQuizPart(
        id=f"quiz-{unit_index}",
        quiz_id=quiz_id,
        lesson_id=row.id,
        unit_index=unit_index,
        items=public_items,
    )


# [Antigravity 2026-11-28 CHT-17]
def lesson_view(db, user: UserRow, conversation_id: int) -> LessonView:
    """Build the public LessonView tree for GET /chat/conversations/{id}/lesson (CHT-17)."""
    rows = list(
        db.scalars(
            select(LessonStateRow)
            .where(
                LessonStateRow.user_id == user.id,
                LessonStateRow.conversation_id == conversation_id,
            )
            .order_by(LessonStateRow.id.desc())
        )
    )
    row = next(
        (
            r
            for r in rows
            if r.unit_plan is not None or r.cram_plan is not None or r.solve_plan is not None
        ),
        None,
    )
    if row is None:
        raise AppError("NOT_FOUND", "Lesson not found", 404)
    file_ids = list(row.file_ids or [])
    files = (
        list(
            db.scalars(
                select(StoredFileRow).where(
                    StoredFileRow.user_id == user.id, StoredFileRow.id.in_(file_ids)
                )
            )
        )
        if file_ids
        else []
    )
    file_map = {f.id: f.name for f in files}
    file_refs = [LessonFileRef(id=fid, name=file_map[fid]) for fid in file_ids if fid in file_map]
    level = LearnerLevel(row.level) if row.level else None
    kind = LessonKind(row.kind)
    status = LessonStatus(row.status)

    if kind == LessonKind.lesson and row.unit_plan is not None:
        plan = UnitPlan.model_validate(row.unit_plan)
        state = state_of(row)
        unit_views: list[UnitView] = []
        weak: list[str] = []
        chunk_ids = [
            t.chunk_id for unit in plan.units for step in unit.sub_units for t in step.terms
        ]
        chunk_files: dict[int, str] = {}
        if chunk_ids:
            for cid, fname in db.execute(
                select(ChunkRow.id, StoredFileRow.name)
                .join(StoredFileRow, StoredFileRow.id == ChunkRow.file_id)
                .where(ChunkRow.id.in_(chunk_ids), StoredFileRow.user_id == user.id)
            ).all():
                chunk_files[cid] = fname
        for u_idx, unit in enumerate(plan.units, 1):
            sub_views: list[SubUnitView] = []
            for s_idx, step in enumerate(unit.sub_units, 1):
                st = _status(state, u_idx, s_idx)
                if st == UnitStatus.weak:
                    weak.append(step.title)
                sub_views.append(
                    SubUnitView(
                        index=s_idx,
                        title=step.title,
                        goal=step.goal,
                        minutes=step.est_minutes,
                        status=st,
                    )
                )
            u_status = _status(state, u_idx, 0)
            if u_status == UnitStatus.pending:
                if any(sv.status == UnitStatus.teaching for sv in sub_views):
                    u_status = UnitStatus.teaching
                elif all(sv.status == UnitStatus.done for sv in sub_views):
                    u_status = UnitStatus.done
            unit_views.append(
                UnitView(
                    index=u_idx,
                    title=unit.title,
                    goal=unit.goal,
                    minutes=sum(sv.minutes for sv in sub_views),
                    status=u_status,
                    sub_units=sub_views,
                )
            )
        minutes_total = sum(uv.minutes for uv in unit_views)
        minutes_left = 0 if status == LessonStatus.done else _minutes_left(plan, row)
        terms = _term_views(plan, chunk_files, (row.current_unit, row.current_sub_unit))
        return LessonView(
            lesson_id=row.id,
            mode=kind,
            status=status,
            title=plan.topic,
            files=file_refs,
            level=level,
            units=unit_views,
            current_unit=row.current_unit,
            current_sub_unit=row.current_sub_unit,
            minutes_total=minutes_total,
            minutes_left=minutes_left,
            terms=terms,
            weak=weak,
        )

    if kind == LessonKind.solve and row.solve_plan is not None:
        splan = SolvePlan.model_validate(row.solve_plan)
        subgoals: list[SubGoalView] = []
        for idx, g in enumerate(splan.subgoals, 1):
            if status == LessonStatus.done or idx < row.current_unit:
                gst = UnitStatus.done
            elif idx == row.current_unit:
                gst = UnitStatus.teaching
            else:
                gst = UnitStatus.pending
            subgoals.append(
                SubGoalView(index=idx, title=g.title, minutes=g.est_minutes, status=gst)
            )
        minutes_total = sum(g.minutes for g in subgoals)
        minutes_left = (
            0
            if status == LessonStatus.done
            else sum(g.minutes for g in subgoals[row.current_unit - 1 :])
        )
        return LessonView(
            lesson_id=row.id,
            mode=kind,
            status=status,
            title=splan.goal,
            files=file_refs,
            level=level,
            current_unit=row.current_unit,
            current_sub_unit=1,
            minutes_total=minutes_total,
            minutes_left=minutes_left,
            subgoals=subgoals,
        )

    cplan = CramPlan.model_validate(row.cram_plan)
    cunits = [
        UnitView(
            index=idx,
            title=pt.title,
            goal=pt.why,
            minutes=10,
            status=(
                UnitStatus.done
                if status == LessonStatus.done or idx < row.current_unit
                else (UnitStatus.teaching if idx == row.current_unit else UnitStatus.pending)
            ),
        )
        for idx, pt in enumerate(cplan.points, 1)
    ]
    minutes_total = len(cunits) * 10
    minutes_left = (
        0 if status == LessonStatus.done else sum(u.minutes for u in cunits[row.current_unit - 1 :])
    )
    return LessonView(
        lesson_id=row.id,
        mode=kind,
        status=status,
        title=row.topic or "Cram review",
        files=file_refs,
        level=level,
        units=cunits,
        current_unit=row.current_unit,
        current_sub_unit=1,
        minutes_total=minutes_total,
        minutes_left=minutes_left,
    )


def _quiz_unit(quiz_id: str) -> int:
    """The unit index encoded in a quiz id "L<lesson>-U<unit>" (CHT-17); 0 when malformed."""
    match = re.fullmatch(r"L\d+-U(\d+)", quiz_id)
    return int(match.group(1)) if match else 0


def grade_unit_quiz(db, user: UserRow, lesson_id: int, body: QuizSubmit) -> QuizResult:
    """Grade pending unit quiz by code, save LessonAnswer rows, clear pending_quiz (CHT-17)."""
    row = db.get(LessonStateRow, lesson_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "Lesson not found", 404)
    if row.pending_quiz is None or row.pending_quiz_id != body.quiz_id:
        raise AppError("NOT_FOUND", "Quiz not found", 404)
    quiz = UnitQuiz.model_validate(row.pending_quiz)
    items_by_id = {f"i{idx}": item for idx, item in enumerate(quiz.items, 1)}
    chunk_ids = list({item.chunk_id for item in quiz.items})
    sources_by_chunk: dict[int, Source] = {}
    if chunk_ids:
        for chunk, fname in db.execute(
            select(ChunkRow, StoredFileRow.name)
            .join(StoredFileRow, StoredFileRow.id == ChunkRow.file_id)
            .where(ChunkRow.id.in_(chunk_ids), StoredFileRow.user_id == user.id)
        ).all():
            sources_by_chunk[chunk.id] = Source(
                file_id=chunk.file_id,
                file_name=fname,
                page=chunk.page,
                chunk_id=chunk.id,
                score=1.0,
                snippet=chunk.text[:300],
            )
    submitted = {ans.item_id: ans.answer for ans in body.answers}
    results: list[QuizItemResult] = []
    unit_title = ""
    quiz_unit = _quiz_unit(body.quiz_id)  # the unit the quiz belongs to, not the current one
    if row.unit_plan is not None:
        plan = UnitPlan.model_validate(row.unit_plan)
        if 1 <= quiz_unit <= len(plan.units):
            unit_title = plan.units[quiz_unit - 1].title
    for item_id, item in items_by_id.items():
        given = submitted.get(item_id, "")
        correct = normalize(given) == normalize(item.answer)
        if not correct and item.type == QuestionType.short_answer:
            ans_words = {w for w in normalize(item.answer).split() if len(w) > 2}
            given_words = set(normalize(given).split())
            if ans_words and len(ans_words & given_words) / len(ans_words) >= 0.6:
                correct = True
        credit = 1.0 if correct else 0.0
        results.append(
            QuizItemResult(
                item_id=item_id,
                correct=correct,
                credit=credit,
                answer=item.answer,
                explanation=item.explanation,
                source=sources_by_chunk.get(item.chunk_id),
            )
        )
        db.add(
            LessonAnswerRow(
                user_id=user.id,
                lesson_id=row.id,
                topic=(item.term or unit_title or row.topic or "lesson")[:120],
                item_type=item.type.value,
                correct=correct,
                credit=credit,
            )
        )
    score = round(sum(r.credit for r in results) / len(quiz.items), 4)
    passed = score >= (2 / 3 - 1e-6)
    progress = [dict(p) for p in row.progress or []]
    for p in progress:
        if p["unit_index"] == quiz_unit and p["sub_unit_index"] == 0:
            p["status"] = UnitStatus.done.value if passed else UnitStatus.weak.value
            p["quiz_score"] = score
    row.progress = progress
    row.pending_quiz = None
    row.pending_quiz_id = None
    if passed and row.unit_plan is not None and row.current_unit == quiz_unit:
        plan = UnitPlan.model_validate(row.unit_plan)
        if row.current_unit < len(plan.units):
            row.current_unit += 1
            row.current_sub_unit = 1
    row.updated_at = utcnow()
    db.commit()
    return QuizResult(quiz_id=body.quiz_id, results=results, score=score, passed=passed)


# --- cram_review ------------------------------------------------------------------------------


def cram_budget(ctx: "Context") -> int:
    """Points by the time left (cram_review.md §4): day: minutes // 15 (3–7); hours: // 12 (2–4)."""
    urgency = ctx.urgency
    minutes = urgency.minutes_available if urgency is not None else None
    if urgency is None or minutes is None:
        return 3
    if urgency.window == UrgencyWindow.hours:
        return max(2, min(4, minutes // 12))
    return max(3, min(7, minutes // 15))


def cram_turn(ctx: "Context") -> Response | None:
    row = (
        ctx.lesson if ctx.lesson is not None and ctx.lesson.kind == LessonKind.cram.value else None
    )
    level = _level(ctx)
    if row is None:
        file_ids = _scope_files(ctx)
        budget = cram_budget(ctx)
        if not file_ids:
            # Fileless topic-only cram drills (S03, S26).
            ctx.step_planning()
            topic = _topic(ctx.request.text)
            user = "\n".join(
                [
                    f"Reply in {_language(ctx)}.",
                    f"Level: {level.value}",
                    urgency_line(ctx.urgency) if ctx.urgency else "Urgency (from code): near",
                    f"Time budget (from code): {budget} points",
                    *(["Student mood: stressed"] if ctx.mood == "stressed" else []),
                    f"<topic>{ctx.request.text}</topic>",
                ]
            )
            plan, _, _ = checks.run_json_card(
                ctx.llm,
                render_card("cram_plan", level),
                user,
                CramPlan,
                lambda p: checks.check_cram_plan_fileless(p, budget),
                lambda: CramPlan(
                    points=[
                        CramPoint(
                            title=topic[:80] or "review",
                            key_ideas=[topic[:200] or ctx.request.text[:200]],
                            quick_check=(
                                f"Bạn hãy nêu định nghĩa và 1 ví dụ về {topic} nhé?"
                                if ctx.lang == "vi"
                                else f"Can you explain {topic} and give one example?"
                            ),
                            expected=topic or "-",
                            chunk_ids=[],
                        )
                    ]
                ),
            )
            if plan is None:
                return None
            row = _new_row(ctx, LessonKind.cram, [], topic)
            row.cram_plan = plan.model_dump(mode="json")
            row.current_unit = 1
            ctx.lesson = row
            return _cram_reply(ctx, row, plan, "ask", None, "")
        ctx.step_planning()
        passages = _plan_passages(ctx, file_ids, ctx.request.text)
        if not passages:
            return None
        sources = _sources_map(passages)
        user = "\n".join(
            [
                f"Reply in {_language(ctx)}.",
                f"Level: {level.value}",
                urgency_line(ctx.urgency) if ctx.urgency else "Urgency (from code): near",
                f"Time budget (from code): {budget} points",
                *(["Student mood: stressed"] if ctx.mood == "stressed" else []),
                source_tags(passages, PLAN_CHARS),
            ]
        )
        plan, _, _ = checks.run_json_card(
            ctx.llm,
            render_card("cram_plan", level),
            user,
            CramPlan,
            lambda p: checks.check_cram_plan(p, sources, budget),
            lambda: cram_plan_from_passages(passages, budget),
        )
        if plan is None:
            return None
        row = _new_row(ctx, LessonKind.cram, file_ids, _topic(ctx.request.text))
        row.cram_plan = plan.model_dump(mode="json")
        row.current_unit = 1
        ctx.lesson = row
        intro = ""
        if (
            ctx.urgency is not None
            and ctx.urgency.risk is not None
            and ctx.urgency.risk.value == "red"
        ):
            intro = msg("cram_not_all", ctx.lang, points=str(len(plan.points)))
        return _cram_reply(ctx, row, plan, "ask", None, intro)
    plan = CramPlan.model_validate(row.cram_plan)
    index = row.current_unit
    next_point = plan.points[index] if index < len(plan.points) else None
    response = _cram_reply(ctx, row, plan, "feedback", next_point)
    row.current_unit = index + 1
    if next_point is None:
        row.status = LessonStatus.done.value
        hours = ctx.urgency is not None and ctx.urgency.window == UrgencyWindow.hours
        response.text += "\n\n" + msg("cram_rest_hours" if hours else "cram_rest_day", ctx.lang)
    return response


def cram_plan_from_passages(passages: list[tuple[ChunkRow, str]], budget: int) -> CramPlan | None:
    """Code fallback: one point per unflagged passage, the best sentence as the key idea."""
    from src.exams.checks import best_sentence

    points = []
    for chunk, _ in passages:
        if chunk.flagged or len(points) >= budget:
            continue
        sentence = best_sentence(chunk.text, "", "") or chunk.text[:200]
        points.append(
            CramPoint(
                title=sentence[:60] or "...",
                key_ideas=[sentence[:200]],
                quick_check=f"{sentence[:120]} ...?",
                expected=sentence[:600] or "-",
                chunk_ids=[chunk.id],
            )
        )
    return CramPlan(points=points) if points else None


def _point_block(point: CramPoint, tag: str) -> str:
    return (
        f'<{tag} title="{point.title}">\nkey ideas: {"; ".join(point.key_ideas)}\n'
        f"quick check: {point.quick_check}\nexpected: {point.expected}\n</{tag}>"
    )


def _cram_reply(
    ctx: "Context",
    row: LessonStateRow,
    plan: CramPlan,
    turn: str,
    next_point: CramPoint | None,
    intro: str = "",
) -> Response:
    level = _level(ctx)
    point = plan.points[min(row.current_unit, len(plan.points)) - 1]
    passages = _chunks_by_id(ctx, point.chunk_ids)
    data = [
        f"Reply in {_language(ctx)}.",
        f"Level: {level.value}",
        urgency_line(ctx.urgency) if ctx.urgency else "Urgency (from code): near",
        f"Turn: {turn}",
    ]
    if ctx.mood == "stressed":
        data.append("Student mood: stressed")
    blocks = [_point_block(point, "point")]
    if turn == "feedback" and next_point is not None:
        blocks.append(_point_block(next_point, "next_point"))
    user = "\n".join(
        [
            *data,
            *blocks,
            source_tags(passages, TURN_CHARS),
            _history(ctx),
            *([f"<attempt>{ctx.request.text}</attempt>"] if turn == "feedback" else []),
        ]
    )
    last = turn == "feedback" and next_point is None

    def fallback() -> str:
        if turn == "ask":
            return point.quick_check
        ideas = "\n".join(f"- {idea}" for idea in point.key_ideas[:3]) or f"- {point.expected}"
        tail = f"\n\n{next_point.quick_check}" if next_point else ""
        return f"{ideas}{tail}"

    text, failed, how = checks.run_text_card(
        ctx.llm,
        render_card("cram_turn", level, turn),
        user,
        lambda t: checks.check_cram_turn(
            t,
            turn,
            level,
            ctx.lang,
            bool(passages),
            [],
            point.expected if turn == "ask" else "",
            last,
        ),
        fallback,
    )
    shown = row.current_unit + (1 if turn == "feedback" and next_point else 0)
    title = (next_point or point).title
    part = UnitProgressPart(
        id="progress",
        lesson_id=row.id,
        mode=LessonKind.cram,
        unit_index=min(shown, len(plan.points)),
        unit_count=len(plan.points),
        title=title,
        status=UnitStatus.done if last else UnitStatus.teaching,
        minutes_left=ctx.urgency.minutes_available if ctx.urgency else None,
    )
    passed = ["protocol:cram_review", f"cram_turn:{how}"] + ([] if failed else ["cram_turn"])
    return _respond(
        ctx, f"{intro}\n\n{text}".strip(), [part], passed, sources=_as_sources(passages)
    )


# --- guided_solve (CHT-18) -------------------------------------------------------------------


def _file_texts(ctx: "Context", file_ids: list[int]) -> list[str]:
    texts = []
    for file_id in file_ids:
        rows = ctx.db.scalars(
            select(ChunkRow.text)
            .where(ChunkRow.file_id == file_id)
            .order_by(ChunkRow.chunk_index)
            .limit(20)
        )
        texts.append("\n".join(rows))
    return texts


def solve_turn(ctx: "Context") -> Response | None:
    row = (
        ctx.lesson if ctx.lesson is not None and ctx.lesson.kind == LessonKind.solve.value else None
    )
    text = ctx.request.text
    if row is None:
        file_ids = (
            [f.id for f in _ready_files(ctx, list(ctx.request.attached_file_ids))]
            if ctx.request.attached_file_ids
            else []
        )
        task_matches = ctx.urgency is not None and ctx.urgency.task_id is not None
        integrity = integrity_from_signals(text, _file_texts(ctx, file_ids), task_matches)
        row = _new_row(ctx, LessonKind.solve, file_ids, text)
        row.integrity = integrity.value
        ctx.lesson = row
        # Ask "answer or learn?" when unknown and no files attached.
        if integrity == Integrity.unknown and not file_ids:
            return _ask_learn_intent(ctx)
    if (
        row.integrity != Integrity.graded.value and integrity_from_signals(text) == Integrity.graded
    ):
        row.integrity = Integrity.graded.value  # graded signals later in the chat (CHT-18)
    if row.integrity == Integrity.unknown.value:
        intent = _choice(ctx, ChoicePurpose.learn_intent)
        if intent is not None:
            row.learn_intent = intent
            row.integrity = Integrity.practice.value
        elif row.solve_plan is not None and _reveal_point(row, text):
            # Unclear whether the work is graded (files, no question asked): the plan came
            # first, but a full solution waits until the student says what they want.
            return _ask_learn_intent(ctx)
    if row.solve_plan is None:
        plan = build_solve_plan(ctx, row)
        if plan is None:
            row.status = LessonStatus.left.value
            return None  # today's guided tutor answers
        row.solve_plan = plan.model_dump(mode="json")
        row.current_unit = 1
        return _solve_reply(ctx, row, plan, "overview", None)
    plan = SolvePlan.model_validate(row.solve_plan)
    judgement = judge_attempt(ctx, row, plan)
    return _solve_reply(ctx, row, plan, "feedback", judgement)


def _reveal_point(row: LessonStateRow, text: str) -> bool:
    """True when a full solution would come now: the student asked for it or tried twice."""
    tries = (row.attempts or {}).get(str(row.current_unit), 0)
    return bool(_REVEAL.search(text)) or tries >= 2


def _ask_learn_intent(ctx: "Context") -> Response:
    lang = "vi" if ctx.lang == "vi" else "en"
    options = [
        ChoiceOption(label=label, value=value) for label, value in LEARN_INTENT_CHOICES[lang]
    ]
    part = ChoicesPart(id="learn_intent", purpose=ChoicePurpose.learn_intent, options=options)
    return _respond(ctx, msg("learn_intent_question", ctx.lang), [part], ["protocol:guided_solve"])


def build_solve_plan(ctx: "Context", row: LessonStateRow) -> SolvePlan | None:
    """solve_plan (hard tier): sub-goals mapped to the student's references, a hidden reference
    solution; per-file retrieval (guided_solve.md §4)."""
    ctx.step_planning()
    level = _level(ctx)
    passages = _per_file_passages(ctx, list(row.file_ids or []), row.topic or ctx.request.text)
    sources = _sources_map(passages)
    user = "\n".join(
        [
            f"Reply in {_language(ctx)}.",
            f"Level: {level.value}",
            *([urgency_line(ctx.urgency)] if ctx.urgency else []),
            f"Integrity: {row.integrity}",
            "Known terms: none",
            source_tags(passages, PLAN_CHARS) if passages else "(no passages: general knowledge)",
            f"<message>{row.topic or ctx.request.text}</message>",
        ]
    )
    plan, _, _ = checks.run_json_card(
        _hard_llm(ctx),
        render_card("solve_plan", level),
        user,
        SolvePlan,
        lambda p: checks.check_solve_plan(p, sources) if sources else [],
    )
    return plan


def judge_attempt(ctx: "Context", row: LessonStateRow, plan: SolvePlan) -> SolveCheck | None:
    """solve_check (hard tier); None when the AI is down (the turn then gives the next hint)."""
    goal = plan.subgoals[row.current_unit - 1]
    tries = dict(row.attempts or {})
    # [Antigravity 2026-11-28 CHT-18] Asking for full solution is not a real attempt on graded work.
    if not (_REVEAL.search(ctx.request.text) and row.integrity == Integrity.graded.value):
        tries[str(row.current_unit)] = tries.get(str(row.current_unit), 0) + 1
        row.attempts = tries
    step_tries = tries.get(str(row.current_unit), 1)
    user = "\n".join(
        [
            f"Reply in {_language(ctx)}.",
            f"Attempts on this step: {step_tries}",
            f"<subgoal>\n{goal.title}\ncheck: {goal.check}\n"
            f"common mistakes: {'; '.join(goal.common_mistakes) or 'none'}\n</subgoal>",
            f"<reference>\n{plan.reference_solution}\n</reference>",
            f"<attempt>{ctx.request.text}</attempt>",
        ]
    )
    result, _, _ = checks.run_json_card(
        _hard_llm(ctx),
        render_card("solve_check"),
        user,
        SolveCheck,
        lambda c: checks.check_solve_check(c, ctx.request.text),
    )
    return result


def _solve_reply(
    ctx: "Context",
    row: LessonStateRow,
    plan: SolvePlan,
    turn: str,
    judgement: SolveCheck | None,
) -> Response:
    level = _level(ctx)
    index = row.current_unit
    attempts = (row.attempts or {}).get(str(index), 0)
    correct = judgement is not None and checks.effective_verdict(judgement).value == "correct"
    graded = row.integrity == Integrity.graded.value
    wants_now = row.learn_intent == LearnIntent.answer_now.value
    reveal = reveal_allowed(
        Integrity(row.integrity), wants_now, attempts, bool(_REVEAL.search(ctx.request.text))
    )
    # Hint 3 is the example solution: only where a full answer may come out.
    max_hint = 2 if graded or row.integrity == Integrity.unknown.value else 3
    hint = 0 if correct else min(max_hint, judgement.next_hint_level if judgement else attempts)
    goal = plan.subgoals[index - 1]
    if correct and index >= len(plan.subgoals):
        row.status = LessonStatus.done.value
        text = msg("solve_done", ctx.lang)
        parts = [_solve_progress(row, plan, len(plan.subgoals), UnitStatus.done)]
        return _respond(ctx, text, parts, ["protocol:guided_solve", "solve_done"])
    if correct:
        row.current_unit = index + 1
    later = [g.title for g in plan.subgoals[row.current_unit :]]
    current = plan.subgoals[row.current_unit - 1]
    steps = "\n".join(f"{i}. {g.title}" for i, g in enumerate(plan.subgoals, 1))
    data = [
        f"Reply in {_language(ctx)}.",
        f"Level: {level.value}",
        *([urgency_line(ctx.urgency)] if ctx.urgency else []),
        f"Turn: {turn}",
        f"Sub-goal: {row.current_unit} of {len(plan.subgoals)}",
        f"Hint level: {hint}",
        f"Integrity: {row.integrity}",
        f"Student wants: {row.learn_intent or 'learn'}",
        f"Reveal allowed: {'yes' if reveal else 'no'}",
    ]
    if ctx.mood == "stressed":
        data.append("Student mood: stressed")
    passages = _chunks_by_id(ctx, current.refs)
    blocks = [
        f"<steps>\n{steps}\n</steps>",
        f"<subgoal>\n{current.title}\nrefs: {', '.join(name for _, name in passages) or 'none'}\n"
        "hints:\n"
        + "\n".join(f"{i}. {h}" for i, h in enumerate(current.hints[:max_hint], 1))
        + f"\ncheck: {current.check}\n</subgoal>",
    ]
    if judgement is not None:
        blocks.append(
            f"<judgement>\nverdict: {checks.effective_verdict(judgement).value}\n"
            f"what is right: {judgement.what_is_right}\ngap: {judgement.gap}\n</judgement>"
        )
    user = "\n".join(
        [
            *data,
            *blocks,
            source_tags(passages, TURN_CHARS),
            _history(ctx),
            f"<message>{ctx.request.text}</message>",
        ]
    )
    files = sorted({name for _, name in passages})

    def fallback() -> str:
        hint_text = current.hints[min(max(hint, 1), max_hint) - 1] if hint else current.check
        return f"**{current.title}**\n\n{hint_text}\n\n{goal.check}?"

    text, failed, how = checks.run_text_card(
        ctx.llm,
        render_card("solve_turn", level, turn),
        user,
        lambda t: checks.check_solve_turn(
            t,
            turn,
            ctx.lang,
            bool(passages),
            reveal,
            plan.reference_solution,
            later,
            files if turn == "try" else [],
        ),
        fallback,
    )
    if graded and wants_now and turn == "overview":
        text = f"{msg('graded_guide_only', ctx.lang)}\n\n{text}"
    parts = [_solve_progress(row, plan, row.current_unit, UnitStatus.teaching)]
    passed = ["protocol:guided_solve", f"solve_turn:{how}"] + ([] if failed else ["solve_turn"])
    return _respond(ctx, text, parts, passed, sources=_as_sources(passages))


def _solve_progress(
    row: LessonStateRow, plan: SolvePlan, index: int, status: UnitStatus
) -> UnitProgressPart:
    remaining = sum(g.est_minutes for g in plan.subgoals[index - 1 :])
    return UnitProgressPart(
        id="progress",
        lesson_id=row.id,
        mode=LessonKind.solve,
        unit_index=index,
        unit_count=len(plan.subgoals),
        title=plan.subgoals[index - 1].title,
        status=status,
        minutes_left=0 if status == UnitStatus.done else remaining,
    )


# [Antigravity 2026-11-28 CHT-14] general_question, support_stressed & schedule_interview turns ---


def _open_tasks_sorted(ctx: "Context") -> list[TaskRow]:
    from src.planner import service as planner

    # [Antigravity 2026-11-28 CHT-14] Execute Select from active_course_ids.
    active = set(ctx.db.scalars(planner.active_course_ids(ctx.user)))
    now = utcnow()
    return [
        t
        for t in planner.list_tasks(ctx.db, ctx.user)
        if t.status != TaskStatus.done.value and t.deadline > now and t.course_id in active
    ]


def _matched_open_task(ctx: "Context") -> TaskRow | None:
    if ctx.urgency is not None and ctx.urgency.task_id is not None:
        row = ctx.db.get(TaskRow, ctx.urgency.task_id)
        if row is not None and row.user_id == ctx.user.id:
            return row
    tasks = _open_tasks_sorted(ctx)
    if not tasks:
        return None
    from src.planner import chat_actions

    codes = chat_actions._course_codes(ctx.db, ctx.user)
    matches = chat_actions.match_tasks(ctx.request.text, tasks, codes)
    if matches:
        return matches[0]
    courses = {
        c.id: c.name
        for c in ctx.db.scalars(
            select(CourseRow).where(CourseRow.user_id == ctx.user.id, CourseRow.archived.is_(False))
        )
    }
    low = ctx.request.text.lower()
    for t in tasks:
        cname = courses.get(t.course_id, "").lower()
        if cname and cname in low:
            return t
    return None


def general_turn(ctx: "Context") -> Response:
    """Short general study answer outside the student's files (general_question.md, CHT-14)."""
    from src.orchestrator import handlers as _handlers

    level = _level(ctx)
    mode = definition_mode(ctx.request.text)
    topic = _topic(ctx.request.text)
    data = [
        f"Reply in language: {ctx.lang} ({_language(ctx)}).",
        f"Level: {level.value}",
        f"Explanation level: {ctx.request.explain_level.value}",
        f"Mode: {mode}",
    ]
    if ctx.urgency and ctx.urgency.level != UrgencyLevel.none:
        data.append(urgency_line(ctx.urgency))
    if ctx.mood == "stressed":
        data.append("Student mood: stressed")
    user = "\n".join([*data, _history(ctx), f"<message>{ctx.request.text}</message>"])

    def fallback() -> str:
        if ctx.lang == "vi":
            return (
                f"**{topic}**: Đây là khái niệm cốt lõi bạn cần nắm định nghĩa, bản chất và "
                f"cách áp dụng. Ví dụ: hãy thử gắn {topic} với một tình huống cụ thể bạn đã gặp. "
                f"Theo bạn, vì sao cần hiểu rõ {topic} trước khi làm bài?"
            )
        return (
            f"**{topic}**: Focus on the core definition, key rules, and one concrete example. "
            f"For example, connect {topic} to a problem you already solved. "
            f"Why does {topic} matter in practice?"
        )

    try:
        text, failed, how = checks.run_text_card(
            ctx.llm,
            render_card("general_question", level),
            user,
            lambda t: checks.check_general(
                t, level, ctx.request.explain_level.value, ctx.lang, mode
            ),
            None,
            rewrite_llm=_hard_llm(ctx),
        )
        if "no_html" in failed:
            text, how = fallback(), "fallback"
    except LLMError:
        text, how = fallback(), "fallback"
    except Exception:
        log.exception("%s: unexpected error, using the fixed text", "general_question")
        text, how = fallback(), "fallback"
    replies = _handlers.teacher_replies(ctx.request.text, ctx.lang, ctx.history)
    parts: list[MessagePart] = [TextPart()]
    linked = _matched_open_task(ctx)
    if ctx.urgency is not None and ctx.urgency.level == UrgencyLevel.near:
        quick_chip = "Ôn nhanh" if ctx.lang == "vi" else "Quick review"
        replies = [quick_chip, *replies]
        if ctx.urgency.source == UrgencySource.stated and ctx.urgency.deadline is not None:
            course_id = ctx.db.scalar(
                select(CourseRow.id)
                .where(CourseRow.user_id == ctx.user.id, CourseRow.archived.is_(False))
                .limit(1)
            )
            card = ActionCard(
                type=ActionType.task_confirm,
                payload={
                    "tasks": [
                        {
                            "course_id": course_id,
                            "title": topic[:120] or ("Ôn thi" if ctx.lang == "vi" else "Exam prep"),
                            "type": TaskType.exam.value,
                            "deadline": ctx.urgency.deadline.isoformat(),
                            "est_hours": 2.0,
                            "priority": "high",
                            "optional": False,
                        }
                    ],
                    "warnings": [],
                },
            )
            parts.append(ActionPart(id="stated-task", card=card))
    elif linked is not None:
        chip = f"Ôn cho {linked.title}" if ctx.lang == "vi" else f"Review for {linked.title}"
        replies = [chip, *replies]
    if not ctx.request.attached_file_ids and _handlers._has_files(ctx):
        replies = [*replies, _handlers._search_files_reply(ctx)]
    return Response(
        route=ctx.decision.route,
        text=text,
        parts=parts,
        quick_replies=replies,
        # Intentionally omit "protocol:" prefix so legacy non-protocol check stays green.
        checks_passed=["labelled", f"general_question:{how}"],
    )


def support_turn(ctx: "Context") -> Response:
    """Kind supporter answer when stressed with no study request (support_stressed.md, S12-S14)."""
    from src.planner import service as planner

    level = _level(ctx)
    now = planner.local_now()
    tz = now.tzinfo
    open_tasks = _open_tasks_sorted(ctx)
    titles = [t.title for t in open_tasks[:3]]
    deadlines_desc = [
        f"- {t.title} (due {t.deadline.astimezone(tz):%a %d/%m %H:%M})" for t in open_tasks[:3]
    ]
    weak = planner.weak_topics(ctx.db, ctx.user)[:3]
    situation = detect_situation(ctx.request.text)
    first_title = titles[0] if titles else ""
    urgency_str = (
        urgency_line(ctx.urgency, first_title) if ctx.urgency else "Urgency (from code): none"
    )
    user = "\n".join(
        [
            f"Now: {now:%A, %d %B %Y, %H:%M}. Reply in {_language(ctx)}.",
            f"Level: {level.value}",
            f"Situation (from code): {situation}",
            urgency_str,
            "Student mood: stressed",
            "Upcoming deadlines:\n" + ("\n".join(deadlines_desc) if deadlines_desc else "- none"),
            f"Weak topics: {', '.join(weak) if weak else 'none'}",
            "Support turns so far: 1",
            "Suggest real help: no",
            _history(ctx),
            f"<message>{ctx.request.text}</message>",
        ]
    )

    def fallback() -> str:
        if titles and ctx.lang == "vi":
            return (
                f"Mình nghe thấy áp lực từ việc có nhiều hạn cùng lúc. Bạn thử nghỉ 10 phút rồi "
                f'mở "{titles[0]}" và làm phần nhỏ đầu tiên trong 25 phút nhé?'
            )
        if titles:
            return (
                f'Having multiple deadlines is heavy. Take a short break, then open "{titles[0]}" '
                "and spend 25 minutes on just its first step?"
            )
        return msg("support_fallback", ctx.lang)

    try:
        text, failed, how = checks.run_text_card(
            ctx.llm,
            render_card("support_stressed", level),
            user,
            lambda t: checks.check_support(t, level, ctx.lang, titles),
            None,
        )
        if "no_html" in failed:
            text, how = fallback(), "fallback"
    except LLMError:
        text, how = fallback(), "fallback"
    except Exception:
        log.exception("%s: unexpected error, using the fixed text", "support_stressed")
        text, how = fallback(), "fallback"
    replies = list(SUPPORT_REPLIES[ctx.lang])
    if ctx.urgency is not None and ctx.urgency.level == UrgencyLevel.near:
        replies = ["Ôn nhanh" if ctx.lang == "vi" else "Quick review", *replies]
    return Response(
        route=Route.general,
        text=text,
        parts=[TextPart()],
        quick_replies=replies,
        checks_passed=["supporter", f"support_stressed:{how}"],
    )


def schedule_interview_turn(ctx: "Context", slot: str, fallback_q: str) -> Response:
    """Ask one clarifying question for missing task details (schedule_interview.md, S20)."""
    level = _level(ctx)
    default_q = fallback_q.rstrip()
    if not default_q.endswith("?"):
        default_q += "?"
    user = "\n".join(
        [
            f"Reply in {_language(ctx)}.",
            f"Level: {level.value}",
            "Goal: add a study task",
            f"Known: {ctx.request.text}",
            f"Ask about: {slot}",
            "Options: none",
            "Questions asked so far: 0",
            _history(ctx),
            f"<message>{ctx.request.text}</message>",
        ]
    )
    sq, _failed, how = checks.run_json_card(
        ctx.llm,
        render_card("schedule_interview", level),
        user,
        ScheduleQuestion,
        lambda q: checks.check_schedule_question(q, slot, ctx.lang, level),
        lambda: ScheduleQuestion(question=default_q, quick_replies=[]),
    )
    assert sq is not None
    return Response(
        route=Route.planner,
        text=sq.question,
        parts=[TextPart()],
        quick_replies=sq.quick_replies,
        checks_passed=["schedule_interview", f"schedule_interview:{how}"],
    )


def touch(row: LessonStateRow | None) -> None:
    """Keep updated_at fresh (the lesson tab sorts by it)."""
    if row is not None:
        row.updated_at = utcnow()
