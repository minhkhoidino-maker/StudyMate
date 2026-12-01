"""Conversation storage and the chat entry point (CHT-01..05, CHT-08). Owner: lead."""

import time
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, get_llm
from src.auth import ai_key
from src.auth.ai_usage import usage_label
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import AiCallTrace, ChatSend, ChatStreamStep, Request, Response, Route
from src.models.tables import ConversationRow, MessageRow, RequestLogRow, StoredFileRow, UserRow
from src.orchestrator import pipeline

TITLE_CHARS = 60
PRIVATE_TITLE = "Private chat"  # SET-05: history saving is off


def get_owned_conversation(db: Session, user: UserRow, conversation_id: int) -> ConversationRow:
    """Return the user's conversation or raise 404."""
    conv = db.get(ConversationRow, conversation_id)
    if conv is None or conv.user_id != user.id:
        raise AppError("NOT_FOUND", "Conversation not found", 404)
    return conv


def _last_assistant_route(db: Session, conversation_id: int) -> Route | None:
    route = db.scalar(
        select(MessageRow.route)
        .where(MessageRow.conversation_id == conversation_id, MessageRow.role == "assistant")
        .order_by(MessageRow.id.desc())
        .limit(1)
    )
    return Route(route) if route else None


def send_message(
    db: Session,
    user: UserRow,
    body: ChatSend,
    progress: Callable[[ChatStreamStep], None] | None = None,
    on_text: Callable[[str], None] | None = None,
) -> Response:
    """Store the user message, run the pipeline, store and log the answer (CHT-01).

    `progress` and `on_text` are set by POST /chat/stream (ADR 0014): the steps and the pieces
    of the answer while it is written. The stored and returned answer is the same either way."""
    started = time.perf_counter()
    if body.conversation_id is None:
        title = body.text.strip()[:TITLE_CHARS] if user.save_chat_history else PRIVATE_TITLE
        parent_id = None
        if body.side_of is not None:  # CHT-19: a side chat hangs under a main conversation
            main = get_owned_conversation(db, user, body.side_of)
            parent_id = main.parent_id or main.id  # a side chat's side chat joins the same main
        conv = ConversationRow(user_id=user.id, title=title or "Chat", parent_id=parent_id)
        db.add(conv)
        db.flush()
    else:
        conv = get_owned_conversation(db, user, body.conversation_id)
    last_route = _last_assistant_route(db, conv.id)
    user_message = MessageRow(conversation_id=conv.id, role="user", text=body.text)
    db.add(user_message)

    request = Request(
        user_id=user.id,
        conversation_id=conv.id,
        **body.model_dump(exclude={"conversation_id", "side_of"}),  # v1.22: side_of is ChatSend's
    )
    user_key = ai_key.chat_key(db, user)
    llm = get_llm(user_key=user_key)  # IDEA-005: own key first
    # Hard tier for plans/checks/rewrites unless the student's own key is set (ADR 0016).
    if user_key:
        hard_llm = llm
    else:
        try:
            hard_llm: LLMClient = get_llm(tier="hard")
        except TypeError:  # frozen tests patch `get_llm` without `tier`; see review #11 report
            hard_llm = get_llm()
    llm.on_text = on_text
    response, decision = pipeline.run(
        db, user, request, last_route, llm, progress, hard_llm=hard_llm
    )
    used_clients = list({id(c): c for c in (llm, hard_llm)}.values())
    response.ai_calls = ai_call_traces(used_clients)  # CHT-11: who answered, which tier
    total_calls = sum(c.calls for c in used_clients)
    total_in = sum(c.tokens_in for c in used_clients)
    total_out = sum(c.tokens_out for c in used_clients)
    best_provider = max(
        used_clients, key=lambda c: (c.tokens_in + c.tokens_out, c.calls)
    ).main_provider

    message = MessageRow(
        conversation_id=conv.id,
        role="assistant",
        text=response.text,
        route=response.route.value,
        sources=[s.model_dump() for s in response.sources],
        action=response.action.model_dump(mode="json") if response.action else None,
        web_sources=[w.model_dump() for w in response.web_sources],
        parts=[p.model_dump(mode="json") for p in response.parts],  # v1.17: CHT-17
    )
    db.add(message)
    db.flush()
    db.add(
        RequestLogRow(
            user_id=user.id,
            conversation_id=conv.id,
            message_id=message.id,
            route=response.route.value,
            decided_by=decision.decided_by,
            confidence=decision.confidence,
            checks_passed=response.checks_passed,
            llm_calls=total_calls,
            latency_ms=int((time.perf_counter() - started) * 1000),
            provider=usage_label(best_provider),  # v1.12, SET-05
            tokens_in=total_in,
            tokens_out=total_out,
        )
    )
    if not user.save_chat_history:  # SET-05: keep only the anonymous log row, no texts
        db.flush()
        db.delete(user_message)
        db.delete(message)
    db.commit()
    response.conversation_id = conv.id
    response.message_id = message.id if user.save_chat_history else None
    response.decided_by = decision.decided_by
    return response


def ai_call_traces(clients: list[LLMClient]) -> list[AiCallTrace]:
    """Every AI call of one chat request in the order it was made: step, tier, the provider
    that answered and whether a hard step fell back (CHT-11, ADR 0016)."""
    entries = sorted(
        (entry for c in clients for entry in getattr(c, "call_log", []) or []),
        key=lambda e: e.get("seq", 0),
    )
    return [
        AiCallTrace(
            step=str(e.get("step", "other"))[:60],
            tier=str(e.get("tier", "cheap"))[:10],
            provider=str(e.get("provider", "none"))[:80],
            fallback=bool(e.get("fallback")),
            ok=bool(e.get("ok", True)),
        )
        for e in entries
    ][:40]


SUGGESTIONS = {
    "en": {
        "plan": "Plan my week around {title}",
        "quiz": "Quiz me on {topic}",
        "summary": "What are the key ideas in {file}?",
        "next": "What should I study now?",
        "start": "Add OOP lab 3 due Friday, 4 hours",
    },
    "vi": {
        "plan": "Lên lịch tuần này cho {title}",
        "quiz": "Đố mình về {topic}",
        "summary": "Ý chính trong {file} là gì?",
        "next": "Bây giờ mình nên học gì?",
        "start": "Thêm lab OOP 3 nộp thứ 6, 4 tiếng",
    },
}


def suggested_prompts(db: Session, user: UserRow) -> list[str]:
    """Four prompts built from rules on deadlines, files and weak topics, not the LLM (CHT-13)."""
    from src.planner.service import active_course_ids, list_tasks, weak_topics

    text = SUGGESTIONS.get(user.language, SUGGESTIONS["en"])
    prompts = []
    active = set(db.scalars(active_course_ids(user)))  # archived courses are not suggested
    open_tasks = [
        t
        for t in list_tasks(db, user)
        if t.status != "done" and t.deadline > utcnow() and t.course_id in active
    ]
    if open_tasks:
        prompts.append(text["plan"].format(title=open_tasks[0].title))
    weak = weak_topics(db, user)
    exam_task = next((t for t in open_tasks if t.type in ("exam", "quiz")), None)
    if weak or exam_task:
        prompts.append(text["quiz"].format(topic=weak[0] if weak else exam_task.title))
    newest = db.scalar(
        select(StoredFileRow)
        .where(StoredFileRow.user_id == user.id, StoredFileRow.status == "ready")
        .order_by(StoredFileRow.uploaded_at.desc())
    )
    if newest:
        prompts.append(text["summary"].format(file=newest.name))
    prompts.append(text["next"])
    if not open_tasks:
        prompts.append(text["start"])
    return prompts[:4]
