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

import re
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from src.db import utcnow
from src.models.schemas import (
    ActionPart,
    ChoiceOption,
    ChoicePurpose,
    ChoicesPart,
    CramPlan,
    CramPoint,
    FileStatus,
    Integrity,
    LearnerLevel,
    LearnIntent,
    LessonFocus,
    LessonKind,
    LessonState,
    LessonStatus,
    LevelSource,
    MessagePart,
    ParsedTasks,
    ProtocolCard,
    Response,
    Route,
    SolveCheck,
    SolvePlan,
    SubUnit,
    TaskCreate,
    TaskType,
    TermBlockPart,
    TermStatus,
    TermView,
    TextPart,
    Unit,
    UnitPlan,
    UnitProgress,
    UnitProgressPart,
    UnitStatus,
    UnitTerm,
    UrgencyLevel,
    UrgencyWindow,
)
from src.models.tables import ChunkRow, CourseRow, LessonStateRow, StoredFileRow, TaskRow
from src.orchestrator import level as learner
from src.orchestrator.memory import GUIDED_BUDGET, GUIDED_CHARS, history_block
from src.orchestrator.messages import (
    DIAGNOSTIC_CHOICES,
    LEARN_INTENT_CHOICES,
    LEVEL_NAMES,
    msg,
)
from src.orchestrator.next_steps import topic_of
from src.orchestrator.protocols import (
    integrity_from_signals,
    render_card,
    reveal_allowed,
    urgency_line,
)
from src.retrieval.search import search
from src.safeguards import protocol_checks as checks

if TYPE_CHECKING:
    from src.orchestrator.pipeline import Context

WIRED_CARDS = {ProtocolCard.file_lesson, ProtocolCard.cram_review, ProtocolCard.guided_solve}
PLAN_PASSAGES = 16  # passages sent to a lesson/drill/solve plan
PLAN_CHARS = 300  # characters per passage in a plan call (the token budget)
TURN_CHARS = 800  # a teaching turn sends its own chunks in full (≤ 4)
SOLVE_PER_FILE = 3  # per-file retrieval for guided solving
LEAVE_WORDS = re.compile(
    r"^\s*(thôi|dừng( bài học)?( lại)?|nghỉ thôi|stop( the lesson)?|quit|exit)\s*[.!]*\s*$", re.I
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


def state_of(row: LessonStateRow) -> LessonState:
    return LessonState.model_validate(row)


def leave_lesson(row: LessonStateRow, text: str) -> bool:
    """ "thôi", "dừng bài học", "stop the lesson": the lesson is left (offer_revisit later)."""
    if LEAVE_WORDS.match(text):
        row.status = LessonStatus.left.value
        return True
    return False


def _level(ctx: "Context") -> LearnerLevel:
    return ctx.level or LearnerLevel.university


def _language(ctx: "Context") -> str:
    return "Vietnamese" if ctx.lang == "vi" else "English"


def _history(ctx: "Context") -> str:
    return history_block(ctx.history, "history", *LESSON_HISTORY) or "<history>\n(none)\n</history>"


def _choice(ctx: "Context", purpose: ChoicePurpose) -> str | None:
    choice = ctx.request.choice
    return choice.value if choice is not None and choice.part_id == purpose.value else None


def _respond(ctx: "Context", text: str, parts: list, checks_passed: list[str], **extra) -> Response:
    return Response(
        route=Route.explain,
        text=text,
        parts=[*parts, TextPart()] if parts else [TextPart()],
        checks_passed=checks_passed,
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
        lines = f' lines="{chunk.line_start}-{chunk.line_end}"' if chunk.line_start else ""
        flagged = ' flagged="true"' if chunk.flagged else ""
        parts.append(
            f'<source id="{chunk.id}" file="{name}" page="{chunk.page}" kind="{kind}"'
            f"{lines}{flagged}>\n{chunk.text[:chars]}\n</source>"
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
    if signal is None and current is None and len(student_texts) == learner.MIN_MESSAGES_FOR_AI - 1:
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
    if choice is None or choice.card not in WIRED_CARDS or not ctx.user.save_chat_history:
        return None  # private chats keep no lesson state (SET-05)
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
        file_ids = _scope_files(ctx)
        if not file_ids:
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
    plan, _, _ = checks.run_json_card(
        ctx.llm,
        render_card("lesson_plan", level),
        user,
        UnitPlan,
        lambda p: checks.check_unit_plan(p, sources, level),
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
    _set_status(row, row.current_unit, 0, UnitStatus.done)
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
) -> ActionPart | None:
    """offer_revisit, option A (lead, Q5): a self-study task "Ôn lại: <topic>" in an existing
    task_confirm card; Save adds it and the planner places it. Needs a course (from the file)."""
    from src.planner import service as planner

    files = _ready_files(ctx, file_ids)
    course_id = next((f.course_id for f in files if f.course_id is not None), None)
    if course_id is None:
        return None
    now = planner.local_now()
    day = (now + timedelta(days=gap_days)).date()
    deadline = datetime.combine(day, time(23, 59), tzinfo=now.tzinfo)
    title = (f"Ôn lại: {topic}" if ctx.lang == "vi" else f"Review: {topic}")[:120]
    task = TaskCreate(
        course_id=course_id, title=title, type=TaskType.self_study, deadline=deadline, est_hours=0.5
    )
    card = planner.task_card(ParsedTasks(tasks=[task]))
    return ActionPart(id="revisit", card=card)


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
        if not file_ids:
            return None
        ctx.step_planning()
        passages = _plan_passages(ctx, file_ids, ctx.request.text)
        if not passages:
            return None
        budget = cram_budget(ctx)
        sources = _sources_map(passages)
        user = "\n".join(
            [
                f"Reply in {_language(ctx)}.",
                f"Level: {level.value}",
                urgency_line(ctx.urgency) if ctx.urgency else "Urgency (from code): near",
                f"Time budget (from code): {budget} points",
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
        if integrity == Integrity.unknown:
            return _ask_learn_intent(ctx)
    if row.integrity == Integrity.unknown.value:
        intent = _choice(ctx, ChoicePurpose.learn_intent) or LearnIntent.learn.value
        row.learn_intent = intent
        row.integrity = Integrity.practice.value
    elif (
        row.integrity != Integrity.graded.value and integrity_from_signals(text) == Integrity.graded
    ):
        row.integrity = Integrity.graded.value  # graded signals later in the chat (CHT-18)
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
            f"Integrity: {row.integrity}",
            "Known terms: none",
            source_tags(passages, PLAN_CHARS) if passages else "(no passages: general knowledge)",
            f"<message>{row.topic or ctx.request.text}</message>",
        ]
    )
    plan, _, _ = checks.run_json_card(
        ctx.llm,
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
    tries[str(row.current_unit)] = tries.get(str(row.current_unit), 0) + 1
    row.attempts = tries
    user = "\n".join(
        [
            f"Reply in {_language(ctx)}.",
            f"Attempts on this step: {tries[str(row.current_unit)]}",
            f"<subgoal>\n{goal.title}\ncheck: {goal.check}\n"
            f"common mistakes: {'; '.join(goal.common_mistakes) or 'none'}\n</subgoal>",
            f"<reference>\n{plan.reference_solution}\n</reference>",
            f"<attempt>{ctx.request.text}</attempt>",
        ]
    )
    result, _, _ = checks.run_json_card(
        ctx.llm,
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
    hint = 0 if correct else (judgement.next_hint_level if judgement else min(3, attempts))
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
        + "\n".join(f"{i}. {h}" for i, h in enumerate(current.hints, 1))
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
        hint_text = current.hints[min(max(hint, 1), 3) - 1] if hint else current.check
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


def touch(row: LessonStateRow | None) -> None:
    """Keep updated_at fresh (the lesson tab sorts by it)."""
    if row is not None:
        row.updated_at = utcnow()
