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
from src.models.schemas import (
    ActionCard,
    ActionPart,
    ActionType,
    ChoiceOption,
    ChoicePurpose,
    ChoicesPart,
    CramPlan,
    FileStatus,
    Integrity,
    LearnerLevel,
    LearnIntent,
    LessonFileRef,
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
    Response,
    RevisitOfferPart,
    Route,
    ScheduleQuestion,
    SlotView,
    SolveCheck,
    SolvePlan,
    Source,
    SubGoalView,
    SubUnitView,
    TaskCreate,
    TaskStatus,
    TaskType,
    TermStatus,
    TermView,
    TextPart,
    UnitPlan,
    UnitProgressPart,
    UnitStatus,
    UnitView,
    UrgencyLevel,
    UrgencySource,
)
from src.models.tables import (
    ChunkRow,
    CourseRow,
    LessonStateRow,
    StoredFileRow,
    TaskRow,
    UserRow,
)
from src.orchestrator import level as learner
from src.orchestrator.memory import GUIDED_BUDGET, GUIDED_CHARS, history_block
from src.orchestrator.messages import (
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
from src.safeguards.source_tag import source_tag
from src.safeguards.wellbeing import PERSISTENT, detect_mood, detect_situation

if TYPE_CHECKING:
    from src.orchestrator.pipeline import Context

# All Phase 2 chat protocol cards wired.
# v2 WP20 (D24 item 6): file lessons, cram drills and unit quizzes moved to the Lecture module;
# guided solving stays in the chat because "answer or learn?" lives there (kept, 2026-12-10).
WIRED_CARDS = {
    ProtocolCard.general_question,
    ProtocolCard.guided_solve,
    ProtocolCard.support_stressed,
}
STATEFUL_CARDS = {ProtocolCard.guided_solve}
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

EXPLAIN_LEVEL = "normal"  # v2 WP20: the CHT-10 level toggle is gone (D24 item 7)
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


# --- file_lesson (CHT-17) ------------------------------------------------------------------------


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


def _status(state: LessonState, unit: int, sub: int) -> UnitStatus:
    for p in state.progress:
        if p.unit_index == unit and p.sub_unit_index == sub:
            return p.status
    return UnitStatus.pending


def _as_sources(passages: list[tuple[ChunkRow, str]]):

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


# --- cram_review ------------------------------------------------------------------------------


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
        f"Explanation level: {EXPLAIN_LEVEL}",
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
            lambda t: checks.check_general(t, level, EXPLAIN_LEVEL, ctx.lang, mode),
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
