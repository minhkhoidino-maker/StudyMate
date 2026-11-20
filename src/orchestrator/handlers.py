"""Capability handlers called by the pipeline, one per Route. Owner: lead (+ module owners).

Each handler returns a Response and fills `checks_passed` with the verification steps that
passed, e.g. "grounded" (answer built only from retrieved sources). Handlers marked TODO are
owned by the member named in the docstring.
"""

from typing import TYPE_CHECKING

from src.ai.llm import LLMError, load_prompt
from src.core.config import get_settings
from src.core.errors import AppError
from src.models.schemas import (
    ActionCard,
    ActionType,
    FileStatus,
    Response,
    Route,
    SearchHit,
    Source,
)
from src.models.tables import StoredFileRow
from src.orchestrator.messages import QUICK_REPLIES, msg
from src.retrieval.search import search

EXTRACT_CHARS = 220  # characters per passage in the offline (no-AI) answer

if TYPE_CHECKING:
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
    if hits:
        user_prompt = (
            f"Explanation level: {level}\nReply in language: {ctx.lang}\n\n"
            f"{_sources_block(hits)}\n\nQuestion: {ctx.request.text}"
        )
        try:
            text = ctx.llm.generate_text(load_prompt("answer_with_sources"), user_prompt)
            checks = ["grounded", "sources_attached"]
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
        general = ctx.llm.generate_text(
            load_prompt("explain_general"),
            f"Explanation level: {level}\nReply in language: {ctx.lang}\n\n{ctx.request.text}",
        )
        return Response(route=route, text=f"{label}\n\n{general}", checks_passed=["labelled"])
    except LLMError:
        return Response(route=Route.fallback, text=msg("ai_unavailable_no_hits", ctx.lang))


HOMEWORK_SOURCES = 3  # passages shown with a homework hint: where to read, not the answer


def guide_homework(ctx: "Context") -> Response:
    """Pasted graded exercise: explain the idea and give a first hint, never the full solution
    (CHT-05, ADR 0007). A fixed notice always comes first, so the student knows why."""
    settings = get_settings()
    hits = search(ctx.db, ctx.user.id, ctx.request.text, top_k=settings.RETRIEVAL_TOP_K)
    hits = [h for h in hits if h.score >= settings.RETRIEVAL_MIN_SCORE][:HOMEWORK_SOURCES]
    notice = msg("homework_notice", ctx.lang)
    user_prompt = (
        f"Explanation level: {ctx.request.explain_level.value}\nReply in language: {ctx.lang}\n\n"
        f"{_sources_block(hits)}\n\nExercise: {ctx.request.text}"
    )
    try:
        guide = ctx.llm.generate_text(load_prompt("guide_homework"), user_prompt)
        checks = ["homework_guard"] + (["sources_attached"] if hits else [])
    except LLMError:
        guide = msg("homework_offline" if hits else "homework_offline_no_hits", ctx.lang)
        checks = ["homework_guard", "fallback_fixed_text"]
    return Response(
        route=ctx.decision.route,
        text=f"{notice}\n\n{guide}",
        sources=_as_sources(hits),
        checks_passed=checks,
    )


def clarify(ctx: "Context") -> Response:
    """Ask one question with quick-reply chips (CHT-04)."""
    return Response(
        route=Route.clarify, text=msg("clarify", ctx.lang), quick_replies=QUICK_REPLIES[ctx.lang]
    )


def decline(ctx: "Context") -> Response:
    """Politely refuse cheating or off-topic requests and offer what StudyMate can do (CHT-05)."""
    key = "decline_cheating" if "integrity" in ctx.decision.reason else "decline_off_topic"
    return Response(route=Route.decline, text=msg(key, ctx.lang), checks_passed=["policy"])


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
