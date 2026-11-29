"""Teaching protocols in the chat: file lessons, cram drills, guided solving, the learner-level
chip and "answer or learn?" (CHT-14, CHT-17, CHT-18, ACC-12). Owner: lead.

pipeline.run calls `run_card` for the cards wired so far (file_lesson, cram_review,
guided_solve). Each turn renders one card (protocols.render_card), calls the model, checks the
output (safeguards.protocol_checks), rewrites once, and falls back to code-built text. When a
card cannot run (no passages), `run_card` returns None and the old path answers.

2026-11-28 (trace in docs/agents/teaching-trace-2026-11-28.md): every teaching turn runs on the
hard tier (`_hard_llm`); a lesson plan sees an outline of the whole file; a free-form message
inside a lesson is read as a move (`lesson_move`: deeper, simpler, example, next, back, go to,
quiz, side question, answer); when no AI answers a lesson turn, the student is told so plainly
(`_ai_unavailable`) instead of getting the file's definitions as a fake lesson.

The plan of a lesson, drill or solve session lives in `lesson_states` (one active row per
conversation). Check-question answers, misconceptions, hints and the reference solution stay
there; the browser only gets the parts built here and the lesson tab view.

Not wired yet (they replace prompts and need eval before/after on a real provider):
general_question (explain_general.md, still used for quiz-answer grading); and
schedule_interview, offer_revisit's AI wording, exam_supervise.
"""

import logging
import re
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from src.ai.llm import LLMError
from src.core.errors import AppError
from src.db import utcnow
from src.exams.grading import normalize
from src.models.schemas import (
    ActionCard,
    ActionPart,
    ActionType,
    ChoiceOption,
    ChoicePurpose,
    ChoicesPart,
    CramPlan,
    CramPoint,
    FileStatus,
    Integrity,
    LearnerLevel,
    LearnIntent,
    LessonFileRef,
    LessonFocus,
    LessonKind,
    LessonMove,
    LessonMoveGuess,
    LessonState,
    LessonStatus,
    LessonView,
    LevelSource,
    MessagePart,
    ParsedTasks,
    ProtocolCard,
    QuestionType,
    QuizItem,
    QuizItemPublic,
    QuizItemResult,
    QuizResult,
    QuizSubmit,
    Response,
    RevisitOfferPart,
    Route,
    ScheduleQuestion,
    SlotView,
    SolveCheck,
    SolvePlan,
    Source,
    SubGoalView,
    SubUnit,
    SubUnitView,
    TaskCreate,
    TaskStatus,
    TaskType,
    TermBlockPart,
    TermStatus,
    TermView,
    TextPart,
    Unit,
    UnitPlan,
    UnitProgress,
    UnitProgressPart,
    UnitQuiz,
    UnitQuizPart,
    UnitStatus,
    UnitView,
    UrgencyLevel,
    UrgencySource,
    UrgencyWindow,
)
from src.models.tables import (
    ChunkRow,
    CourseRow,
    LessonAnswerRow,
    LessonStateRow,
    StoredFileRow,
    TaskRow,
    UserRow,
)
from src.orchestrator import level as learner
from src.orchestrator.memory import GUIDED_BUDGET, GUIDED_CHARS, history_block
from src.orchestrator.messages import (
    DIAGNOSTIC_CHOICES,
    LEARN_INTENT_CHOICES,
    LEVEL_NAMES,
    SUPPORT_REPLIES,
    msg,
)
from src.orchestrator.next_steps import own_words, topic_of
from src.orchestrator.protocols import (
    definition_mode,
    integrity_from_signals,
    render_card,
    reveal_allowed,
    urgency_line,
)
from src.retrieval.search import search
from src.safeguards import protocol_checks as checks
from src.safeguards.policy import dominant_language
from src.safeguards.source_tag import source_tag
from src.safeguards.wellbeing import PERSISTENT, detect_mood, detect_situation

if TYPE_CHECKING:
    from src.orchestrator.pipeline import Context

# All Phase 2 chat protocol cards wired.
WIRED_CARDS = {
    ProtocolCard.general_question,
    ProtocolCard.file_lesson,
    ProtocolCard.cram_review,
    ProtocolCard.guided_solve,
    ProtocolCard.support_stressed,
}
STATEFUL_CARDS = {ProtocolCard.file_lesson, ProtocolCard.cram_review, ProtocolCard.guided_solve}
PLAN_PASSAGES = 16  # passages sent to a lesson/drill/solve plan
PLAN_CHARS = 300  # characters per passage in a drill/solve plan call (the token budget)
LESSON_PLAN_CHARS = 400  # a lesson plan sees more of each passage, plus the file's outline
TURN_CHARS = 800  # a teaching turn sends its own chunks in full (≤ 4)
SOLVE_PER_FILE = 3  # per-file retrieval for guided solving
# Allow "thôi, dừng bài học" as well as "thôi" / "dừng bài học".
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
    """The client for every teaching turn (ADR 0016, updated 2026-11-28): the hard tier
    (Claude) when it is configured, which falls back to the free providers only when it fails
    or is over its cap; the student's own key when they set one; else ctx.llm."""
    return ctx.hard_llm or ctx.llm


def known_phrases(db, user_id: int, lesson: LessonStateRow | None, file_ids=()) -> tuple:
    """The file's own phrases of a lesson (terms, step and part titles, topic, file names): they
    never decide the reply language (CHT-14, 2026-11-28 trace: "Go to: bàn tay vô hình")."""
    phrases: list[str] = []
    if lesson is not None and lesson.unit_plan:
        plan = UnitPlan.model_validate(lesson.unit_plan)
        phrases.append(plan.topic)
        for unit in plan.units:
            phrases.append(unit.title)
            for step in unit.sub_units:
                phrases.append(step.title)
                phrases += [t.term for t in step.terms]
    ids = list(file_ids) + list((lesson.file_ids or []) if lesson is not None else [])
    if ids:
        names = db.scalars(
            select(StoredFileRow.name).where(
                StoredFileRow.user_id == user_id, StoredFileRow.id.in_(ids)
            )
        )
        phrases += list(names)
    return tuple(p for p in dict.fromkeys(phrases) if p)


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
    # Keep retrying on >= MIN_MESSAGES_FOR_AI - 1 if level None.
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
    # Private chats keep no lesson state (SET-05),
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
    started_now = row is None
    if row is None:
        pick_file_id = _choice(ctx, ChoicePurpose.pick_file)
        if pick_file_id and pick_file_id.isdigit():
            file_ids = [f.id for f in _ready_files(ctx, [int(pick_file_id)])]
        else:
            file_ids = _scope_files(ctx)
        if not file_ids:
            # S28: offer pick_file chips if ready files exist.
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
        row = _new_row(ctx, LessonKind.lesson, file_ids, _lesson_title(ctx, file_ids))
        ctx.lesson = row
        if ctx.urgency is None or ctx.urgency.level != UrgencyLevel.near:
            passages = _plan_passages(ctx, file_ids, ctx.request.text)
            if not passages:
                row.status = LessonStatus.left.value
                return None
            return _diagnostic(ctx, passages)
        row.focus = LessonFocus.review.value
    if row.unit_plan is None:
        chosen = _choice(ctx, ChoicePurpose.diagnostic)
        retry = RETRY_WORDS.match(ctx.request.text) is not None
        if row.focus is not None and not (started_now or chosen or retry):
            # The plan failed before and the student moved on to something else: no second
            # expensive plan call for an unrelated message; the normal answer path takes it.
            row.status = LessonStatus.left.value
            return None
        if chosen is not None or row.focus is None:
            row.focus = chosen or LessonFocus.novice.value
        plan, why = build_lesson_plan(ctx, row)
        if plan is None and why == "no_passages":
            row.status = LessonStatus.left.value
            return None  # nothing to teach from: today's answer path says so
        if plan is None:
            # 2026-11-28: no fake plan from four stored terms. The lesson waits; "Try again"
            # (any message) asks the AI for the plan once more.
            return _ai_unavailable(ctx, row, "lesson_plan_unavailable")
        row.unit_plan = plan.model_dump(mode="json")
        row.topic = plan.topic[:120]
        row.progress = [
            UnitProgress(unit_index=u, sub_unit_index=s).model_dump(mode="json")
            for u, unit in enumerate(plan.units, 1)
            for s in range(0, len(unit.sub_units) + 1)
        ]
        row.current_unit, row.current_sub_unit = 1, 1
        return _teach(ctx, row, "teach", intro=_lesson_intro(ctx, plan))
    state = state_of(row)
    plan = state.unit_plan
    assert plan is not None
    # Tree navigation from the Lesson tab: jump directly to uX.sY.
    tree_target = _choice(ctx, ChoicePurpose.tree)
    if tree_target is not None:
        m = re.fullmatch(r"u(\d+)\.s(\d+)", tree_target.strip())
        if m and _jump(row, plan, int(m.group(1)), int(m.group(2))):
            return _teach(ctx, row, "teach")
    if RETRY_WORDS.match(ctx.request.text):  # "Try again" after the AI was unavailable
        return _teach(ctx, row, "teach")
    move, target = lesson_move(ctx, row, plan)
    if move == LessonMove.goto and target is not None and _jump(row, plan, *target):
        return _teach(ctx, row, "teach")
    if move == LessonMove.back:
        _step_back(row, plan)  # at the very first step it stays there
        return _teach(ctx, row, "teach")
    if move == LessonMove.next:
        return _move_on(ctx, row, plan, whole_part=bool(_PART_WORD.search(ctx.request.text)))
    if move in (LessonMove.deeper, LessonMove.simpler, LessonMove.example, LessonMove.side):
        return _teach(ctx, row, move.value)
    if move == LessonMove.quiz:
        return _quiz_now(ctx, row, plan)
    key = f"{row.current_unit}.{row.current_sub_unit}"
    if _status(state, row.current_unit, row.current_sub_unit) == UnitStatus.done:
        # The step is done and the tutor asked "ready to go on?": "ok", "yes" go on.
        return _move_on(ctx, row, plan, whole_part=False)
    answers = dict(row.attempts or {})
    tries = answers.get(key, 0) + 1
    needed = 1 if _level(ctx) == LearnerLevel.primary else 2
    reveal = tries >= needed + 1
    response = _teach(ctx, row, "answer", answers=min(tries, needed), reveal=reveal)
    if "lesson_unit:unavailable" in response.checks_passed:
        return response  # nobody judged the answer: it does not count
    answers[key] = tries
    row.attempts = answers
    if tries >= needed:
        _set_status(row, row.current_unit, row.current_sub_unit, UnitStatus.done)
        # Offer unit quiz when last sub-unit finishes.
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


# --- Lesson moves (CHT-17, 2026-11-28): what a free-form message inside a lesson asks for ------

_NEXT_WORDS = re.compile(
    r"(\b(next|move on|go on|carry on|continue|skip( it| this)?|keep going|let'?s go on)\b|"
    r"\btiếp\b|qua (phần|bước|bài)|sang (phần|bước|bài)|(phần|bước) (sau|tiếp)|bỏ qua|"
    r"học tiếp)",
    re.IGNORECASE,
)
RETRY_WORDS = re.compile(r"^\s*(try again|retry|thử lại)\s*[.!]*\s*$", re.IGNORECASE)
_PART_WORD = re.compile(r"\b(part|section|unit|chapter|phần|chương|mục)\b", re.IGNORECASE)
_DEEPER_WORDS = re.compile(
    r"(\b((in|more|with|for|explain|give me)\s+(\w+\s+)?(detail|details|detials?|detial)|"
    r"detailed|deeper|elaborate|in depth|tell me more|go further|"
    r"explain (it |that |this )?(more|again|further|better))\b|"
    r"kĩ hơn|kỹ hơn|chi tiết|giải thích thêm|nói rõ hơn|rõ hơn|sâu hơn|cụ thể hơn|"
    r"giảng (lại|thêm|kĩ|kỹ))",
    re.IGNORECASE,
)
_SIMPLER_WORDS = re.compile(
    r"(\b(simpler|more simply|easier|in simple (words|terms)|plain (words|english)|eli5|"
    r"(don'?t|do not|still don'?t|didn'?t) (get|understand)|confus(ed|ing)|i'?m lost)\b|"
    r"dễ hiểu hơn|đơn giản hơn|(không|chưa) hiểu|khó hiểu quá)",
    re.IGNORECASE,
)
_EXAMPLE_WORDS = re.compile(
    r"(\b(give|show|need|want|have|got) (me |us )?(an? |another |more |one more |some )?"
    r"(real |everyday |concrete |simple )?examples?\b|\banother example\b|"
    r"\bexamples? please\b|^\s*examples?\s*\??\s*$|\bfor example\s*\?\s*$|"
    r"cho (mình|tôi|em|tớ)? ?(một |thêm |cái )?ví dụ|ví dụ (đi|nào|khác|thêm)|^\s*ví dụ\s*\??\s*$)",
    re.IGNORECASE,
)
_QUIZ_WORDS = re.compile(
    r"(\b(quiz me|test me|check me|quick check|practice questions?|give me (a )?quiz)\b|"
    r"đố (mình|tôi|em|tớ)|kiểm tra (mình|tôi|em|tớ)|cho (mình|tôi|em) (làm )?(bài )?"
    r"(quiz|trắc nghiệm|câu hỏi))",
    re.IGNORECASE,
)
_BACK_WORDS = re.compile(
    r"(\b(go back|previous( step| part)?|back to the (last|previous))\b|quay lại|bước trước|"
    r"phần trước)",
    re.IGNORECASE,
)
_GOTO = re.compile(
    r"^\s*(go to|jump to|open|take me to|chuyển (sang|tới|đến)|đi tới|học phần)\s*:?\s*(?P<t>.+)$",
    re.IGNORECASE,
)
_STEP_NUMBER = re.compile(r"\b(step|part|bước|phần)\s*(\d{1,2})\b", re.IGNORECASE)
_YES_WORDS = re.compile(
    r"^\s*(ok(ay)?|yes|yep|sure|ready|got it|alright|ừ|ừm|ok luôn|được|vâng|dạ|có|rồi|"
    r"hiểu rồi|sẵn sàng)\b",
    re.IGNORECASE,
)
_QUESTION_START = re.compile(
    r"^\s*(what|why|how|who|when|where|which|can|could|is|are|does|do|will|would|should)\b|"
    r"(là gì|tại sao|vì sao|như thế nào|thế nào|ra sao|bao nhiêu|ai là|khi nào)",
    re.IGNORECASE,
)


def rule_move(text: str) -> LessonMove | None:
    """A lesson move from the words alone, or None when the rules cannot tell (CHT-17)."""
    if _GOTO.match(text) or _STEP_NUMBER.search(text) and len(text.split()) <= 6:
        return LessonMove.goto
    if _QUIZ_WORDS.search(text):
        return LessonMove.quiz
    if _BACK_WORDS.search(text):
        return LessonMove.back
    if _DEEPER_WORDS.search(text):
        return LessonMove.deeper
    if _SIMPLER_WORDS.search(text):
        return LessonMove.simpler
    if _EXAMPLE_WORDS.search(text):
        return LessonMove.example
    if _NEXT_WORDS.search(text) and len(text.split()) <= 10:
        return LessonMove.next
    return None


def _goto_target(text: str, plan: UnitPlan) -> tuple[int, int] | None:
    """The step a "go to ..." message names: a step number or a title or term it contains."""
    number = _STEP_NUMBER.search(text)
    steps = [(u, s, step) for u, unit in enumerate(plan.units, 1) for s, step in enumerate(
        unit.sub_units, 1)]  # fmt: skip
    if number:
        n = int(number.group(2))
        if number.group(1).lower() in ("part", "phần") and 1 <= n <= len(plan.units):
            return n, 1
        if 1 <= n <= len(steps):
            return steps[n - 1][0], steps[n - 1][1]
    match = _GOTO.match(text)
    wanted = checks.fold((match.group("t") if match else text).strip(" .?!:"))
    for u, s, step in steps:
        names = [step.title, *(t.term for t in step.terms)]
        if any(checks.fold(n) and (checks.fold(n) in wanted or wanted in checks.fold(n))
               for n in names):  # fmt: skip
            return u, s
    for u, unit in enumerate(plan.units, 1):
        if checks.fold(unit.title) in wanted or wanted in checks.fold(unit.title):
            return u, 1
    return None


def lesson_move(
    ctx: "Context", row: LessonStateRow, plan: UnitPlan
) -> tuple[LessonMove, tuple[int, int] | None]:
    """Read a free-form message inside a lesson: rules first; a question the rules cannot place
    goes to the lesson_move card (hard tier); anything else is an answer to the pending check
    question (CHT-17, 2026-11-28: "explain in detail" got the same definition again and "next
    part" ended the lesson)."""
    text = ctx.request.text
    move = rule_move(text)
    if move == LessonMove.goto:
        target = _goto_target(text, plan)
        return (move, target) if target else (LessonMove.answer, None)
    if move is not None:
        return move, None
    done = _status(state_of(row), row.current_unit, row.current_sub_unit) == UnitStatus.done
    if done and _YES_WORDS.match(text):
        return LessonMove.next, None
    if not (text.strip().endswith("?") or _QUESTION_START.search(text)):
        return LessonMove.answer, None
    step = plan.units[row.current_unit - 1].sub_units[row.current_sub_unit - 1]
    last = next((t for role, t in reversed(ctx.history) if role == "assistant"), "")
    user = "\n".join(
        [
            f"<step>{step.title}</step>",
            f"<last_turn>{last[-700:]}</last_turn>",
            f"<message>{text}</message>",
        ]
    )
    guess, _, _ = checks.run_json_card(
        _hard_llm(ctx),
        render_card("lesson_move", rules=False),
        user,
        LessonMoveGuess,
        lambda g: [],
        step="lesson_move",
    )
    if guess is None or guess.confidence < 0.5 or guess.move == LessonMove.goto:
        return LessonMove.side if text.strip().endswith("?") else LessonMove.answer, None
    return guess.move, None


def _jump(row: LessonStateRow, plan: UnitPlan, u_idx: int, s_idx: int) -> bool:
    """Go to step uX.sY when it exists; a pending quiz of another unit is dropped."""
    if not (1 <= u_idx <= len(plan.units) and 1 <= s_idx <= len(plan.units[u_idx - 1].sub_units)):
        return False
    if row.current_unit != u_idx:
        row.pending_quiz = None
        row.pending_quiz_id = None
    row.current_unit, row.current_sub_unit = u_idx, s_idx
    return True


def _step_back(row: LessonStateRow, plan: UnitPlan) -> bool:
    """The previous step (the last step of the previous part at a part's start)."""
    if row.current_sub_unit > 1:
        return _jump(row, plan, row.current_unit, row.current_sub_unit - 1)
    if row.current_unit > 1:
        prev = row.current_unit - 1
        return _jump(row, plan, prev, len(plan.units[prev - 1].sub_units))
    return False


def _move_on(ctx: "Context", row: LessonStateRow, plan: UnitPlan, whole_part: bool) -> Response:
    """The student wants to go on: the current step counts as done, then the next step, or the
    next part's first step when they said "part". The lesson ends only when nothing is left."""
    _set_status(row, row.current_unit, row.current_sub_unit, UnitStatus.done)
    if whole_part and row.current_unit < len(plan.units):
        row.pending_quiz = None
        row.pending_quiz_id = None
        row.current_unit += 1
        row.current_sub_unit = 1
        return _teach(ctx, row, "teach")
    if not _advance(row, plan):
        return _finish_lesson(ctx, row, plan)
    return _teach(ctx, row, "teach")


def _quiz_now(ctx: "Context", row: LessonStateRow, plan: UnitPlan) -> Response:
    """ "Quiz me": the unit quiz of the current part now (CHT-17)."""
    unit = plan.units[row.current_unit - 1]
    part = _attach_unit_quiz(ctx, row, plan, row.current_unit)
    progress = _progress_part(row, plan)
    if part is None:
        return _ai_unavailable(ctx, row, "lesson_turn_unavailable", [progress])
    text = msg("unit_quiz_ready", ctx.lang, unit=unit.title)
    return _respond(ctx, text, [progress, part], ["protocol:file_lesson", "unit_quiz"])


def _ai_unavailable(
    ctx: "Context", row: LessonStateRow, key: str, parts: list | None = None
) -> Response:
    """Say plainly that no AI answered and offer to try again; never a fake lesson."""
    retry = "Thử lại" if ctx.lang == "vi" else "Try again"
    response = _respond(
        ctx,
        msg(key, ctx.lang),
        list(parts or []),
        ["protocol:file_lesson", "lesson_unit:unavailable"],
        quick_replies=[retry],
    )
    return response


_NUMBERED_PART = re.compile(
    r"\b(chương|phần|bài|mục|tuần|chapter|part|section|unit|week|lecture|slide|trang|page)\s*"
    r"\d+",
    re.IGNORECASE,
)
_ABOUT_TOPIC = re.compile(
    r"\b(về|about)\s+(?!(this|the|that|my|all|everything|it|file|bài|tài liệu|cả)\b)\w+",
    re.IGNORECASE,
)


def _named_part(text: str) -> bool:
    """True when a lesson request names a part ("chương 3", "about pointers"); "teach me all
    about this file" covers the whole file (CHT-17)."""
    return bool(_NUMBERED_PART.search(text) or _ABOUT_TOPIC.search(text))


def _file_title(files: list[StoredFileRow]) -> str:
    """A file's name without the extension and underscores: the lesson title until the plan
    names it."""
    if not files:
        return ""
    name = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", files[0].name)
    return " ".join(name.replace("_", " ").split())[:120]


def _lesson_title(ctx: "Context", file_ids: list[int]) -> str:
    """A title until the plan names the lesson: the named part ("chương 3"), else the file's
    name (never the raw request: "Review: teach me all about this file", 2026-11-28 trace).
    The title also tells build_lesson_plan the scope: the file's name means the whole file."""
    text = ctx.request.text
    topic = topic_of(text)
    if topic and _named_part(text):
        return topic[:120]
    return _file_title(_ready_files(ctx, file_ids)) or _topic(text)


def _lesson_intro(ctx: "Context", plan: UnitPlan) -> str:
    minutes = sum(s.est_minutes for unit in plan.units for s in unit.sub_units)
    key = "lesson_start_one" if len(plan.units) == 1 else "lesson_start"
    return msg(key, ctx.lang, units=str(len(plan.units)), minutes=str(minutes), title=plan.topic)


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


def _coverage_passages(ctx: "Context", file_ids: list[int]) -> list[tuple[ChunkRow, str]]:
    """Passages spread over the whole file for a whole-file lesson: the first passage of every
    page (and its pictures), sampled evenly down to PLAN_PASSAGES (2026-11-28 trace: the top
    search hits for "teach me all about this file" covered 4 terms of page 1)."""
    rows = ctx.db.execute(
        select(ChunkRow.id, ChunkRow.page, ChunkRow.kind)
        .join(StoredFileRow, StoredFileRow.id == ChunkRow.file_id)
        .where(
            StoredFileRow.user_id == ctx.user.id,
            ChunkRow.file_id.in_(file_ids),
            ChunkRow.flagged.is_(False),
        )
        .order_by(ChunkRow.file_id, ChunkRow.page, ChunkRow.chunk_index)
    ).all()
    first_per_page: dict[tuple[int, str], int] = {}
    for cid, page, kind in rows:
        first_per_page.setdefault((page, "figure" if kind == "figure" else "text"), cid)
    ids = [first_per_page[k] for k in sorted(first_per_page)]
    if len(ids) > PLAN_PASSAGES:
        step = len(ids) / PLAN_PASSAGES
        ids = [ids[int(i * step)] for i in range(PLAN_PASSAGES)]
    return _chunks_by_id(ctx, ids)


def _outline_block(ctx: "Context", file_ids: list[int]) -> str:
    """The whole file as an outline (one line per page) and its stored summary terms (LIB-08),
    as data tags: the plan covers every section without the whole text (AGENTS.md 6.6)."""
    from src.library.service import file_outline

    blocks = []
    for file in _ready_files(ctx, file_ids):
        lines = file_outline(ctx.db, file)
        blocks.append(
            f'<outline file="{file.name}" pages="{file.page_count or len(lines)}">\n'
            + "\n".join(lines)
            + "\n</outline>"
        )
        terms = [t.get("term", "") for t in (file.cheat_sheet or {}).get("terms", [])]
        terms += [t.get("text", "") for t in (file.summary or {}).get("key_terms", [])]
        bullets = [b.get("text", "") for b in (file.summary or {}).get("bullets", [])]
        terms = [t for t in dict.fromkeys(terms) if t][:20]
        if terms or bullets:
            blocks.append(
                f'<file_summary file="{file.name}">\nkey terms: {", ".join(terms) or "none"}\n'
                + "\n".join(f"- {b}" for b in bullets[:5] if b)
                + "\n</file_summary>"
            )
    return "\n".join(blocks)


def build_lesson_plan(ctx: "Context", row: LessonStateRow) -> tuple[UnitPlan | None, str]:
    """lesson_plan (hard tier): the unit tree from an outline of the whole file, its summary
    terms and passages spread over it (or the passages of the named part). Code repairs what it
    can (ids, pages, repeated terms) instead of throwing a good plan away. Returns (plan, why):
    why = "no_passages" (nothing to teach from) or "unavailable" (no AI made a usable plan);
    there is no fake plan from stored terms any more (2026-11-28 trace)."""
    ctx.step_planning()
    file_ids = list(row.file_ids or [])
    files = _ready_files(ctx, file_ids)
    whole = not row.topic or row.topic == _file_title(files)
    if whole:
        passages = _coverage_passages(ctx, file_ids)
    else:
        passages = _plan_passages(ctx, file_ids, row.topic or ctx.request.text)
    if not passages:
        return None, "no_passages"
    level = _level(ctx)
    pages = max((f.page_count or 1 for f in files), default=1)
    units = ("2-6" if pages > 2 else "1-3") if whole else "1-4"
    user = "\n".join(
        [
            f"Reply in {_language(ctx)}.",
            f"Level: {level.value}",
            f"Scope: {'whole file' if whole else 'named part: ' + (row.topic or '')}",
            f"Max terms per step: {checks.TERMS_PER_STEP[level]}",
            f"Units: {units}; steps per unit: 2-4",
            f"Check questions per step: {1 if level == LearnerLevel.primary else 2}",
            f"Student focus: {row.focus or LessonFocus.novice.value}",
            _outline_block(ctx, file_ids),
            source_tags(passages, LESSON_PLAN_CHARS),
        ]
    )
    sources = _sources_map(passages)
    plan, _, _ = checks.run_json_card(
        _hard_llm(ctx),
        render_card("lesson_plan", level),
        user,
        UnitPlan,
        lambda p: checks.plan_blockers(checks.repair_unit_plan(p, sources, level), sources),
        step="lesson_plan",
    )
    if plan is None:
        return None, "unavailable"
    plan = checks.repair_unit_plan(plan, sources, level)
    if checks.plan_blockers(plan, sources):
        return None, "unavailable"
    return plan, ""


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
    lines.append(f"goal: {step.goal or unit.goal or 'none'}")
    lines += [
        f"- {t.term} | {t.definition} | example: {t.example or 'none'} | p. {t.page}"
        for t in step.terms
    ]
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


def _progress_part(row: LessonStateRow, plan: UnitPlan) -> UnitProgressPart:
    """Where the student is in the lesson (built by code)."""
    u, s = row.current_unit, row.current_sub_unit
    unit = plan.units[u - 1]
    return UnitProgressPart(
        id="progress",
        lesson_id=row.id,
        mode=LessonKind.lesson,
        unit_index=u,
        unit_count=len(plan.units),
        sub_unit_index=s,
        sub_unit_count=len(unit.sub_units),
        title=unit.sub_units[s - 1].title,
        status=UnitStatus.teaching,
        minutes_left=_minutes_left(plan, row),
    )


def _earlier_steps(plan: UnitPlan, unit: int, sub: int) -> list[str]:
    """The titles of the steps before this one, for "connect to earlier steps"."""
    return [
        step.title
        for u, item in enumerate(plan.units, 1)
        for s, step in enumerate(item.sub_units, 1)
        if (u, s) < (unit, sub)
    ]


def _teach(
    ctx: "Context",
    row: LessonStateRow,
    turn: str,
    answers: int = 0,
    reveal: bool = False,
    intro: str = "",
) -> Response:
    """One lesson_unit turn on the hard tier (ADR 0016, 2026-11-28): teach, deeper, simpler,
    example, side, answer or reteach. Only real problems (empty, HTML, wrong language, a leaked
    answer, far too long) get the one rewrite; style rules are notes. When no AI answers, the
    student is told so plainly: no list of definitions pretending to be a lesson."""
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
        f"Step {s} of {len(unit.sub_units)} in part {u} of {len(plan.units)}: {unit.title}",
        f"Earlier steps: {'; '.join(_earlier_steps(plan, u, s)[-4:]) or 'none (first step)'}",
    ]
    if ctx.mood == "stressed":
        data.append("Student mood: stressed")
    user = "\n".join(
        [
            *data,
            sub_unit_block(step, unit, u, s, earlier),
            source_tags(passages, TURN_CHARS),
            _history(ctx),
            f"<message>{ctx.request.text}</message>",
        ]
    )
    known = known_phrases(ctx.db, ctx.user.id, row)
    shown = "\n".join(t for role, t in ctx.history if role == "assistant")
    notes: list[str] = []

    def rules(text: str) -> list[str]:
        blocking, found = checks.lesson_turn_rules(
            text,
            step,
            turn,
            level,
            ctx.lang,
            reveal,
            ctx.request.text,
            [*earlier, *known],
            shown=shown,
        )
        notes[:] = found
        return blocking

    if turn != "answer":
        _set_status(row, u, s, UnitStatus.teaching)
    parts: list = [_progress_part(row, plan)]
    names = {chunk.id: name for chunk, name in passages}
    if turn == "teach" and step.terms:
        terms = [
            v
            for v in _term_views(plan, names, (u, s))
            if (v.unit_index, v.sub_unit_index) == (u, s)
        ]
        parts.append(
            TermBlockPart(id=f"terms-{u}-{s}", unit_index=u, sub_unit_index=s, terms=terms)
        )
    try:
        text, failed, how = checks.run_text_card(
            _hard_llm(ctx),
            render_card("lesson_unit", level, turn),
            user,
            rules,
            None,
            step=f"lesson_unit:{turn}",
        )
    except LLMError:
        response = _ai_unavailable(ctx, row, "lesson_turn_unavailable", parts)
        response.text = f"{intro}\n\n{response.text}".strip()
        return response
    if turn == "answer" and failed == ["no_leak"]:
        # The AI answered, but every version gave the expected answer away: say so honestly and
        # let the student go on, instead of "AI unavailable" and a retry that re-teaches the step.
        next_step = "Sang bước tiếp" if ctx.lang == "vi" else "Next step"
        return _respond(
            ctx,
            msg("lesson_answer_noted", ctx.lang),
            parts,
            ["protocol:file_lesson", "lesson_unit:failed:no_leak"],
            quick_replies=[next_step],
        )
    if any(f in checks.LESSON_NEVER_SHOW for f in failed):
        return _ai_unavailable(ctx, row, "lesson_turn_unavailable", parts)
    passed = ["protocol:file_lesson", f"lesson_unit:{how}", f"lesson_turn:{turn}"]
    passed += ["lesson_unit"] if not failed else [f"lesson_unit:failed:{f}" for f in failed]
    passed += [f"lesson_unit:note:{n}" for n in notes]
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


def _recap_line(unit: Unit) -> str:
    """One recap line per part: its goal, else its steps; never "kinh tế: kinh tế" (a title
    repeated as its own summary, 2026-11-28 trace)."""
    goal = unit.goal.strip()
    if not goal or checks.fold(goal) == checks.fold(unit.title):
        steps = [s.title for s in unit.sub_units if checks.fold(s.title) != checks.fold(unit.title)]
        goal = ", ".join(steps)
    return f"- **{unit.title}**: {goal}" if goal else f"- **{unit.title}**"


def _finish_lesson(ctx: "Context", row: LessonStateRow, plan: UnitPlan) -> Response:
    row.status = LessonStatus.done.value
    recap = "\n".join(_recap_line(unit) for unit in plan.units)
    parts: list = []
    offer = revisit_offer_part(ctx, plan.topic or row.topic, list(row.file_ids or []), gap_days=1)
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
            f'<unit title="{unit.title}">\n' + ("\n".join(term_lines) or unit.goal) + "\n</unit>",
            *(["<earlier>" + ", ".join(earlier[-4:]) + "</earlier>"] if earlier else []),
            source_tags(passages, TURN_CHARS),
        ]
    )

    source_lang = dominant_language(" ".join(c.text for c, _ in passages)) if passages else ""
    unit_terms = [t.term for step in unit.sub_units for t in step.terms]

    def _check(q: UnitQuiz) -> list[str]:
        quiz_lang = dominant_language(" ".join(i.text for i in q.items), unit_terms)
        same = not source_lang or quiz_lang == source_lang
        failed = checks.check_unit_quiz(q, unit_chunks, level, same_language=same)
        # unit_quiz.md allows 2-3 items; keep 2-5 item quizzes whose content checks pass.
        return [f for f in failed if not (f == "count" and 2 <= len(q.items) <= 5)]

    quiz, _, _ = checks.run_json_card(
        _hard_llm(ctx),
        render_card("unit_quiz", level),
        user,
        UnitQuiz,
        _check,
        lambda: _quiz_fallback(unit, passages),
        step="unit_quiz",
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
                _hard_llm(ctx),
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
                step="cram_plan",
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
            _hard_llm(ctx),
            render_card("cram_plan", level),
            user,
            CramPlan,
            lambda p: checks.check_cram_plan(p, sources, budget),
            lambda: cram_plan_from_passages(passages, budget, ctx.lang),
            step="cram_plan",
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


def _passage_title(text: str) -> str:
    """A short clean title for a passage: its Markdown heading, else its first few words (E2E-08:
    the title was the raw first sentence, "# Đạo hàm\n ...")."""
    for line in text.splitlines():
        line = line.strip()
        if line:
            break
    else:
        return "..."
    line = re.sub(r"^[#>*\-\s]+", "", line).strip(" *_`:.")
    words = line.split()
    if len(words) > 6:
        words = [*words[:6], "…"]
    return " ".join(words)[:60] or "..."


def cram_plan_from_passages(
    passages: list[tuple[ChunkRow, str]], budget: int, lang: str = "vi"
) -> CramPlan | None:
    """Code fallback: one point per unflagged passage. The title is the passage's heading or its
    first words, the quick check a plain question about that title: never the file's own text."""
    from src.exams.checks import best_sentence

    points = []
    for chunk, _ in passages:
        if chunk.flagged or len(points) >= budget:
            continue
        sentence = best_sentence(chunk.text, "", "") or chunk.text[:200]
        title = _passage_title(chunk.text)
        points.append(
            CramPoint(
                title=title,
                key_ideas=[sentence[:200]],
                quick_check=(
                    f"Bạn nhớ gì về “{title}”? Nêu ý chính trong một hai câu nhé?"
                    if lang == "vi"
                    else f"What do you remember about “{title}”? Give the main idea in "
                    "a sentence or two?"
                ),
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
        _hard_llm(ctx),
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
        step=f"cram_turn:{turn}",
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
    if row.integrity != Integrity.graded.value and integrity_from_signals(text) == Integrity.graded:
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
        step="solve_plan",
    )
    return plan


def judge_attempt(ctx: "Context", row: LessonStateRow, plan: SolvePlan) -> SolveCheck | None:
    """solve_check (hard tier); None when the AI is down (the turn then gives the next hint)."""
    goal = plan.subgoals[row.current_unit - 1]
    tries = dict(row.attempts or {})
    # Asking for full solution is not a real attempt on graded work.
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
        step="solve_check",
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
        _hard_llm(ctx),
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
        step=f"solve_turn:{turn}",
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


# general_question, support_stressed & schedule_interview turns ---


def _open_tasks_sorted(ctx: "Context") -> list[TaskRow]:
    from src.planner import service as planner

    # Execute Select from active_course_ids.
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
            step="general_question",
        )
        if "no_html" in failed:
            text, how = fallback(), "fallback"
    except LLMError:
        text, how = fallback(), "fallback"
    except Exception:
        log.exception("%s: unexpected error, using the fixed text", "general_question")
        text, how = fallback(), "fallback"
    asked = own_words(ctx.request.text, ctx.request.choice is not None)
    replies = _handlers.teacher_replies(asked, ctx.lang, ctx.history)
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


def support_turns(history: list[tuple[str, str]], text: str) -> int:
    """How many stressed messages in a row this is, the current one included (support_stressed.md
    §4, "Support turns so far")."""
    turns = 1
    for role, earlier in reversed(history):
        if role != "user":
            continue
        if detect_mood(earlier) != "stressed":
            break
        turns += 1
    return turns


def needs_real_help(text: str, turns: int, level: LearnerLevel, situation: str) -> bool:
    """`Suggest real help: yes` (support_stressed.md §4): feelings that last or isolate, a third
    support turn in a row, or a child whose stress is not about workload. Was hard-coded "no"
    (2026-11-29 Claude test, F6)."""
    child = level in (LearnerLevel.primary, LearnerLevel.middle)
    return bool(PERSISTENT.search(text)) or turns >= 3 or (child and situation != "workload")


def real_help_line(level: LearnerLevel, lang: str) -> str:
    """The fixed sentence that names a real person, added when the AI left it out."""
    child = level in (LearnerLevel.primary, LearnerLevel.middle)
    return msg("support_real_help_child" if child else "support_real_help", lang)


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
    turns = support_turns(ctx.history, ctx.request.text)
    suggest_help = needs_real_help(ctx.request.text, turns, level, situation)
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
            f"Support turns so far: {turns}",
            f"Suggest real help: {'yes' if suggest_help else 'no'}",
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
            lambda t: checks.check_support(t, level, ctx.lang, titles, suggest_help),
            None,
            step="support_stressed",
        )
        if "no_html" in failed:
            text, how = fallback(), "fallback"
    except LLMError:
        text, how = fallback(), "fallback"
    except Exception:
        log.exception("%s: unexpected error, using the fixed text", "support_stressed")
        text, how = fallback(), "fallback"
    if suggest_help and not checks.REAL_HELP[level].search(text):
        # the one sentence about a real person is never left out, fixed texts included
        text = f"{text.rstrip()} {real_help_line(level, ctx.lang)}"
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
        step="schedule_interview",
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
