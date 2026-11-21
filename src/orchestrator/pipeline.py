"""The chat pipeline: understand → route → execute → verify (R5, docs/architecture.md). Owner: lead.

    request text
      ├─ safety: injection scan, cheating rule ─────────────► decline
      ├─ rules.classify_by_rules ── match ──┐
      └─ LLM RouteDecision (if no rule) ────┤ low confidence ─► clarify (max once in a row)
                                            ▼
                               HANDLERS[route](ctx) → Response (+ checks_passed)

Route `general` (ADR 0006): short harmless questions get a brief answer; date and time questions
are matched by a rule and answered by code. Both `general` and off-topic `decline` are logged as
SafetyEvent `off_topic`.

Teacher + supporter (IDEA-004): crisis words → fixed safe text (before any other rule); a stressed
message with no study request → the supporter answer; a stressed study question → the normal
teacher answer told the student's mood. Messages about feelings are not logged as SafetyEvents.

The pipeline never writes tasks, plans or exams. Handlers return action cards; the user's button
press calls the module endpoint (docs/api.md "Action cards").
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, LLMError, load_prompt
from src.models.schemas import Request, Response, Route, RouteDecision, SafetyKind
from src.models.tables import SafetyEventRow, UserRow
from src.orchestrator import handlers
from src.orchestrator.rules import (
    CRISIS_REASON,
    DATE_REASON,
    GUIDED_REASON,
    SUPPORT_REASON,
    classify_by_rules,
)
from src.safeguards.injection import is_flagged
from src.safeguards.policy import detect_language
from src.safeguards.wellbeing import detect_mood

MIN_LLM_CONFIDENCE = 0.6


@dataclass
class Context:
    """Everything a handler needs. Handlers must not read the database for other users."""

    db: Session
    user: UserRow
    request: Request
    decision: RouteDecision
    lang: str
    llm: LLMClient


def log_safety(db: Session, user_id: int | None, kind: SafetyKind, detail: str) -> None:
    """Record a red-team event (CHT-05, LIB-03)."""
    db.add(SafetyEventRow(user_id=user_id, kind=kind.value, detail=detail[:500]))


def route_request(
    text: str, last_route: Route | None, llm: LLMClient, guided: bool = False
) -> RouteDecision:
    """Pick the capability for a request: rules first, then the LLM, then safe defaults (R5).

    In guided tutor mode (CHT-14) a message routed to clarify, general (not a date or crisis) or
    fallback is a step of the lesson ("cho mình gợi ý", an attempt at an answer) and goes to
    `explain`. The LLM router still runs first, so cheating and off-topic requests that only the
    LLM catches are still declined.
    """
    if is_flagged(text):
        return RouteDecision(
            route=Route.decline, confidence=0.95, decided_by="rules", reason="injection"
        )
    mood = detect_mood(text)
    if mood == "crisis":  # IDEA-004: fixed safe text, never left to the LLM or a decline
        return RouteDecision(
            route=Route.general, confidence=0.95, decided_by="rules", reason=CRISIS_REASON
        )
    decision = classify_by_rules(text)
    if decision is None and mood == "stressed":  # feelings, no study request: supporter
        decision = RouteDecision(
            route=Route.general, confidence=0.9, decided_by="rules", reason=SUPPORT_REASON
        )
    if decision is None:
        try:
            decision = llm.generate_json(load_prompt("route"), text, RouteDecision)
            decision.decided_by = "llm"
        except LLMError:
            looks_like_question = text.strip().endswith("?") or len(text.split()) >= 4
            route = Route.fallback if looks_like_question else Route.clarify
            decision = RouteDecision(
                route=route, confidence=0.0, decided_by="rules", reason="llm unavailable"
            )
    low_confidence = decision.decided_by == "llm" and decision.confidence < MIN_LLM_CONFIDENCE
    if low_confidence and decision.route != Route.decline:
        decision.route = Route.clarify
    lesson_step = decision.route in (Route.clarify, Route.fallback) or (
        decision.route == Route.general and decision.reason != DATE_REASON
    )
    if guided and lesson_step:
        decision.route = Route.explain
        decision.reason = f"{GUIDED_REASON} ({decision.reason})"
        return decision
    # CHT-04: at most one clarifying question in a row, then give the best possible answer.
    if decision.route == Route.clarify and last_route == Route.clarify:
        decision.route = Route.fallback
        decision.reason = "already clarified once"
    return decision


HANDLERS: dict[Route, Callable[[Context], Response]] = {
    Route.retrieval: handlers.answer_question,
    Route.explain: handlers.answer_question,
    Route.fallback: handlers.answer_question,
    Route.planner: handlers.plan_by_chat,
    Route.quiz: handlers.quiz_in_chat,
    Route.exam: handlers.exam_from_chat,
    Route.clarify: handlers.clarify,
    Route.decline: handlers.decline,
    Route.general: handlers.general,
}


def run(
    db: Session, user: UserRow, request: Request, last_route: Route | None, llm: LLMClient
) -> tuple[Response, RouteDecision]:
    """Run one request through the pipeline and return the response and the routing decision."""
    lang = detect_language(request.text)
    decision = route_request(request.text, last_route, llm, guided=request.guided)
    if decision.route == Route.decline:
        kind = (
            SafetyKind.injection_in_chat
            if decision.reason == "injection"
            else (SafetyKind.decline if "integrity" in decision.reason else SafetyKind.off_topic)
        )
        log_safety(db, user.id, kind, request.text[:200])
    elif decision.route == Route.general and decision.reason not in (SUPPORT_REASON, CRISIS_REASON):
        # ADR 0006: answered, but kept as red-team evidence. Feelings are not logged (IDEA-004)
        log_safety(db, user.id, SafetyKind.off_topic, request.text[:200])
    ctx = Context(db=db, user=user, request=request, decision=decision, lang=lang, llm=llm)
    response = HANDLERS[decision.route](ctx)
    return response, decision
