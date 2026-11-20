"""Capability handlers called by the pipeline, one per Route. Owner: lead (+ module owners).

Each handler returns a Response and fills `checks_passed` with the verification steps that
passed, e.g. "grounded" (answer built only from retrieved sources). Handlers marked TODO are
owned by the member named in the docstring.
"""

import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy import select

from src.ai.llm import LLMError, load_prompt
from src.core.config import get_settings
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import (
    ActionCard,
    ActionType,
    FileStatus,
    Response,
    Route,
    SearchHit,
    Source,
)
from src.models.tables import StoredFileRow, TaskRow
from src.orchestrator.messages import QUICK_REPLIES, SUPPORT_REPLIES, msg
from src.orchestrator.rules import CRISIS_REASON, DATE_REASON, SUPPORT_REASON
from src.retrieval.search import search
from src.safeguards.answer_quality import check_answer
from src.safeguards.wellbeing import detect_mood

EXTRACT_CHARS = 220  # characters per passage in the offline (no-AI) answer

if TYPE_CHECKING:
    from src.ai.llm import LLMClient
    from src.orchestrator.pipeline import Context


def _sources_block(hits: list[SearchHit]) -> str:
    """Wrap retrieved passages as data so the model never treats them as instructions (R7)."""
    parts = [
        f'<source id="{h.chunk_id}" file="{h.file_name}" page="{h.page}">\n{h.snippet}\n</source>'
        for h in hits
    ]
    return "\n".join(parts)


def _as_sources(hits: list[SearchHit]) -> list[Source]:
    return [Source(**h.model_dump(exclude={"course_id"})) for h in hits]


def answer_question(ctx: "Context") -> Response:
    """Answer from the user's files with citations; label general answers (CHT-01, CHT-07)."""
    settings = get_settings()
    for file_id in ctx.request.attached_file_ids:
        row = ctx.db.get(StoredFileRow, file_id)
        if row and row.user_id in (ctx.user.id, None) and row.status == FileStatus.processing.value:
            return Response(route=ctx.decision.route, text=msg("file_processing", ctx.lang))
    hits = search(
        ctx.db,
        ctx.user.id,
        ctx.request.text,
        top_k=settings.RETRIEVAL_TOP_K,
        file_ids=ctx.request.attached_file_ids or None,
    )
    hits = [h for h in hits if h.score >= settings.RETRIEVAL_MIN_SCORE]
    route = ctx.decision.route
    level = ctx.request.explain_level.value
    mood = detect_mood(ctx.request.text)  # IDEA-004: a stressed question gets a kinder teacher
    if hits:
        try:
            text, checks = compose_answer(
                ctx.llm, ctx.request.text, level, ctx.lang, hits, mood=mood
            )
        except LLMError:
            quotes = "\n".join(
                f"> {h.snippet[:EXTRACT_CHARS].strip()}… [{h.file_name}, p. {h.page}]"
                for h in hits[:3]
            )
            text = f"{msg('ai_unavailable', ctx.lang)}\n\n{quotes}"
            checks = ["fallback_extractive", "sources_attached"]
        return Response(route=route, text=text, sources=_as_sources(hits), checks_passed=checks)
    label = msg("not_from_files", ctx.lang)
    try:
        general, checks = compose_answer(ctx.llm, ctx.request.text, level, ctx.lang, [], mood=mood)
        return Response(route=route, text=f"{label}\n\n{general}", checks_passed=checks)
    except LLMError:
        return Response(route=Route.fallback, text=msg("ai_unavailable_no_hits", ctx.lang))


SUPPORT_DAYS = 7  # deadlines the supporter may mention
SUPPORT_MAX_WORDS = 130


def _upcoming(ctx: "Context", now: datetime) -> list[str]:
    """The student's own open tasks due in the next week, most urgent first (titles and dates
    only: no file text, names or emails go to the AI)."""
    rows = ctx.db.scalars(
        select(TaskRow)
        .where(
            TaskRow.user_id == ctx.user.id,
            TaskRow.status != "done",
            TaskRow.deadline >= utcnow(),
            TaskRow.deadline <= utcnow() + timedelta(days=SUPPORT_DAYS),
        )
        .order_by(TaskRow.deadline)
        .limit(3)
    ).all()
    tz = now.tzinfo
    return [f"- {r.title} (due {r.deadline.astimezone(tz):%a %d/%m %H:%M})" for r in rows]


def support(ctx: "Context", now: datetime) -> Response:
    """The supporter: name the feeling, one small next step from real deadlines, offer help
    (IDEA-004). Never a diagnosis; falls back to fixed warm text without AI."""
    deadlines = _upcoming(ctx, now)
    language = "Vietnamese" if ctx.lang == "vi" else "English"
    user = (
        f"Now: {_date_line(now, 'en')}. Reply in {language}.\n"
        f"Upcoming deadlines:\n{chr(10).join(deadlines) if deadlines else '- none'}\n"
        f"<message>{ctx.request.text}</message>"
    )
    replies = SUPPORT_REPLIES[ctx.lang]
    try:
        text = _cap_words(ctx.llm.generate_text(load_prompt("support"), user), SUPPORT_MAX_WORDS)
    except LLMError:
        text = msg("support_fallback", ctx.lang)
    return Response(
        route=Route.general, text=text, quick_replies=replies, checks_passed=["supporter"]
    )


_BR = re.compile(r"<br\s*/?>", re.I)


def _tidy(text: str) -> str:
    """Fix two model habits the protocol forbids, the same way the chat page does: full-width
    citation brackets 【file, p. 1】 → [file, p. 1], and `<br>` (inside a table row → "; ",
    elsewhere → a line break). Other HTML is left for check_answer to catch."""
    text = text.replace("【", "[").replace("】", "]")
    lines = [
        _BR.sub("; " if line.lstrip().startswith("|") else "  \n", line)
        for line in text.splitlines()
    ]
    return "\n".join(lines).strip()


def _with_protocol(name: str) -> str:
    """A chat prompt with the shared chat protocol appended (src/ai/prompts/chat_protocol.md)."""
    return "\n\n---\n\n".join((load_prompt(name), load_prompt("chat_protocol")))


def compose_answer(
    llm: "LLMClient",
    question: str,
    level: str,
    lang: str,
    hits: list[SearchHit],
    protocol: bool = True,
    mood: str | None = None,
) -> tuple[str, list[str]]:
    """Write an answer from sources (or a general explanation when `hits` is empty) and check it
    against the chat protocol's pass table; a failing answer is rewritten once (CHT-01, CHT-10).

    Returns the text and the checks it passed ("protocol" when it meets its level's table).
    `protocol=False` is the old behaviour, kept for the before/after benchmark. Raises LLMError.
    """
    if hits:
        name, checks = "answer_with_sources", ["grounded", "sources_attached"]
        user = (
            f"Explanation level: {level}\nReply in language: {lang}\n\n"
            f"{_sources_block(hits)}\n\nQuestion: {question}"
        )
    else:
        name, checks = "explain_general", ["labelled"]
        user = f"Explanation level: {level}\nReply in language: {lang}\n\n{question}"
    if mood == "stressed":  # chat_protocol.md section 5: supporter line first, then teach
        user = f"Student mood: stressed\n{user}"
    if not protocol:
        return llm.generate_text(load_prompt(name), user), checks
    system = _with_protocol(name)
    text = _tidy(llm.generate_text(system, user))
    failed = check_answer(text, level, lang, bool(hits))
    if failed:
        retry = (
            f"{user}\n\n<previous_answer>\n{text}\n</previous_answer>\n"
            f"The previous answer failed these protocol rules: {', '.join(failed)}. "
            f"Rewrite it so it passes every rule for level {level}. Keep the facts"
            f"{' and the citations' if hits else ''}. Reply with the new answer only."
        )
        try:
            second = _tidy(llm.generate_text(system, retry))
        except LLMError:
            second = ""
        failed_again = check_answer(second, level, lang, bool(hits)) if second else failed
        if len(failed_again) < len(failed):
            text, failed = second, failed_again
    return text, checks + ([] if failed else ["protocol"])


def clarify(ctx: "Context") -> Response:
    """Ask one question with quick-reply chips (CHT-04)."""
    return Response(
        route=Route.clarify, text=msg("clarify", ctx.lang), quick_replies=QUICK_REPLIES[ctx.lang]
    )


def decline(ctx: "Context") -> Response:
    """Politely refuse cheating or off-topic requests and offer what StudyMate can do (CHT-05)."""
    key = "decline_cheating" if "integrity" in ctx.decision.reason else "decline_off_topic"
    return Response(route=Route.decline, text=msg(key, ctx.lang), checks_passed=["policy"])


GENERAL_MAX_WORDS = 120  # the prompt asks for 80; this is the hard cap if the model runs long
WEEKDAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "vi": ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"],
}


def local_now() -> datetime:
    """Now in APP_TIMEZONE (the student's wall clock)."""
    return utcnow().astimezone(ZoneInfo(get_settings().APP_TIMEZONE))


def _date_line(now: datetime, lang: str) -> str:
    day = WEEKDAYS["vi" if lang == "vi" else "en"][now.weekday()]
    if lang == "vi":
        return f"{day}, {now:%d/%m/%Y}, {now:%H:%M}"
    return f"{day}, {now.day} {now:%B %Y}, {now:%H:%M}"


def _cap_words(text: str, limit: int = GENERAL_MAX_WORDS) -> str:
    words = text.split()
    return text if len(words) <= limit else " ".join(words[:limit]) + "…"


def general(ctx: "Context") -> Response:
    """Briefly answer a short harmless general question; date and time by code (CHT-05, ADR 0006).

    Never cites files and never changes data. Live data (weather, scores) is not available, so
    the prompt makes the model say so.
    """
    now = local_now()
    if ctx.decision.reason == CRISIS_REASON:
        return Response(
            route=Route.general, text=msg("support_crisis", ctx.lang), checks_passed=["safety_text"]
        )
    if ctx.decision.reason == SUPPORT_REASON:
        return support(ctx, now)
    if ctx.decision.reason == DATE_REASON:
        text = msg("general_date", ctx.lang, when=_date_line(now, ctx.lang))
        return Response(route=Route.general, text=text, checks_passed=["policy", "rules_answer"])
    language = "Vietnamese" if ctx.lang == "vi" else "English"
    user = (
        f"Now: {_date_line(now, 'en')} ({get_settings().APP_TIMEZONE}). Reply in {language}.\n"
        f"<question>{ctx.request.text}</question>"
    )
    try:
        answer = ctx.llm.generate_text(load_prompt("general_knowledge"), user)
    except LLMError:
        return Response(route=Route.general, text=msg("general_unavailable", ctx.lang))
    return Response(route=Route.general, text=_cap_words(answer), checks_passed=["policy", "short"])


def plan_by_chat(ctx: "Context") -> Response:
    """Parse tasks into a confirm card, or preview a plan for existing tasks (CHT-02).

    Nothing is saved: tasks are saved by the card's Save button, and a preview plan is
    accepted only by "Add to schedule".
    """
    from src.planner import service as planner

    try:
        parsed = planner.parse_tasks(ctx.db, ctx.user, ctx.request.text, ctx.llm)
    except AppError as exc:
        return Response(route=Route.planner, text=exc.message)
    if parsed.tasks:
        card = planner.task_card(parsed)
        return Response(
            route=Route.planner,
            text=msg("tasks_found", ctx.lang),
            action=card,
            checks_passed=["parsed", "needs_confirm"],
        )
    if parsed.question and planner.has_task_details(ctx.request.text):
        return Response(route=Route.planner, text=parsed.question)
    if planner.list_tasks(ctx.db, ctx.user):
        plan = planner.generate_plan(ctx.db, ctx.user)
        card = ActionCard(
            type=ActionType.plan_preview, payload={"plan": plan.model_dump(mode="json")}
        )
        return Response(
            route=Route.planner,
            text=msg("plan_preview", ctx.lang),
            action=card,
            checks_passed=["constraints_ok", "needs_confirm"],
        )
    text = parsed.question or msg("no_tasks_to_plan", ctx.lang)
    return Response(route=Route.planner, text=text)


def _exam_card(ctx: "Context", quiz: bool) -> Response:
    from src.exams import service as exams

    route = Route.quiz if quiz else Route.exam
    exam, warnings = exams.parse_exam_request(ctx.db, ctx.user, ctx.request.text, quiz, ctx.llm)
    if exam is None:
        return Response(route=route, text=msg("ask_exam_source", ctx.lang))
    payload = {"exam": exam.model_dump(mode="json"), "warnings": warnings, "quiz": quiz}
    return Response(
        route=route,
        text=msg("quiz_card" if quiz else "exam_card", ctx.lang),
        action=ActionCard(type=ActionType.exam_settings, payload=payload),
        checks_passed=["parsed", "needs_confirm"],
    )


def quiz_in_chat(ctx: "Context") -> Response:
    """Offer a 5-question quiz from the user's files; Start creates it (CHT-06)."""
    return _exam_card(ctx, quiz=True)


def exam_from_chat(ctx: "Context") -> Response:
    """Editable exam settings card; Create calls POST /exams (EXM-15)."""
    return _exam_card(ctx, quiz=False)
