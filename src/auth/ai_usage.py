"""AI usage per service and per feature, for the Settings page (SET-05). Owner: Khoa.

Every chat request stores the tokens the providers reported (`RequestLog.tokens_in/out`, schema
v1.12) and the service that used the most of them. Since v1.13 the other features are counted
too: the exams, library and planner routers declare their feature with
`Depends(ai_feature(...))`, and `AiUsageMiddleware` writes one `AiUsageLog` row per HTTP request
that called the AI (the request's background jobs, such as reading an uploaded photo, included).
This module never calls a provider, and no text of the request is stored (R7).
"""

import logging
from collections import defaultdict
from contextvars import ContextVar
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, collect_clients
from src.auth.deps import current_user
from src.core.config import get_settings
from src.db import SessionLocal
from src.models.schemas import AiFeature, AiFeatureUsage, AiProviderUsage, AiUsage
from src.models.tables import AiUsageLogRow, RequestLogRow, UserRow

log = logging.getLogger("studymate.ai")

WEEK_DAYS = 7
# Free-tier tokens per minute of the default models in .env.example; None when not published.
# Groq openai/gpt-oss-120b: 8000 (the 429 errors Hà saw in long chats).
FREE_TOKENS_PER_MINUTE = {"groq": 8000}
OWN_KEY_PREFIX = "own:"  # the student's own key (IDEA-005), e.g. "own:openrouter"
NOT_A_SERVICE = ("stub", "fallback")  # the offline stub answered: no AI service was used


def usage_label(provider: str | None) -> str | None:
    """The service name kept in RequestLog: "groq", or "own:groq" for the student's own key,
    without the user id the key client carries ("user12-groq") (SET-05)."""
    if not provider:
        return None
    if provider.startswith("user") and "-" in provider:
        return OWN_KEY_PREFIX + provider.split("-", 1)[1]
    return provider


# --- v1.13: recording AI use outside chat -----------------------------------------------------
# One dict per HTTP request. FastAPI runs sync code in threads with a copy of the context; the
# copy holds the same dict, so what the router dependency writes is seen by the middleware.
_request: ContextVar[dict | None] = ContextVar("ai_usage_request", default=None)


def ai_feature(feature: AiFeature):
    """Router dependency: the AI calls of this router's requests count as `feature` (SET-05)."""

    def mark(user: UserRow = Depends(current_user)) -> None:
        state = _request.get()
        if state is not None:
            state["feature"], state["user_id"] = feature, user.id

    return mark


def summarize(clients: list[LLMClient]) -> tuple[int, int, int, str | None]:
    """(llm_calls, tokens_in, tokens_out, service label) of several clients together (SET-05).
    The service is the one that used the most tokens, or the first one called."""
    by_provider: dict[str, int] = defaultdict(int)
    for client in clients:
        for name, (tokens_in, tokens_out) in client.usage.items():
            by_provider[name] += tokens_in + tokens_out
    main = max(by_provider, key=by_provider.__getitem__) if by_provider else None
    if main is None:
        main = next((c.name for c in clients if c.calls), None)
    if main in NOT_A_SERVICE:
        main = None
    return (
        sum(c.calls for c in clients),
        sum(c.tokens_in for c in clients),
        sum(c.tokens_out for c in clients),
        usage_label(main),
    )


def record(user_id: int, feature: AiFeature, clients: list[LLMClient]) -> None:
    """Store one AiUsageLog row when the clients called the AI at least once (SET-05)."""
    calls, tokens_in, tokens_out, provider = summarize(clients)
    if not calls:
        return
    try:
        with SessionLocal() as db:
            db.add(
                AiUsageLogRow(
                    user_id=user_id,
                    feature=feature.value,
                    provider=provider,
                    llm_calls=calls,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                )
            )
            db.commit()
    except Exception:  # counting must never break the student's request (e.g. account deleted)
        log.exception("Could not store AI usage")


class AiUsageMiddleware:
    """Collects the AI clients each HTTP request builds and records them (SET-05).

    Plain ASGI instead of BaseHTTPMiddleware, so it also waits for the request's background
    tasks (file processing) before adding up the calls."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        state: dict = {}
        token = _request.set(state)
        try:
            with collect_clients() as clients:
                await self.app(scope, receive, send)
        finally:
            _request.reset(token)
        if state.get("feature") and clients:
            record(state["user_id"], state["feature"], clients)


# --- reading it back --------------------------------------------------------------------------
def _start_of_day(days_ago: int) -> datetime:
    """Local midnight `days_ago` days back (APP_TIMEZONE), as an aware datetime."""
    zone = ZoneInfo(get_settings().APP_TIMEZONE)
    today = datetime.now(zone).date() - timedelta(days=days_ago)
    return datetime.combine(today, time.min, tzinfo=zone)


def _rows(db: Session, user: UserRow, since: datetime) -> list[AiProviderUsage]:
    """Requests and tokens per service since `since`, chat and the other features together,
    most tokens first."""
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for table in (RequestLogRow, AiUsageLogRow):
        query = (
            select(
                table.provider, func.count(), func.sum(table.tokens_in), func.sum(table.tokens_out)
            )
            .where(
                table.user_id == user.id,
                table.created_at >= since,
                table.provider.is_not(None),
            )
            .group_by(table.provider)
        )
        for provider, count, tokens_in, tokens_out in db.execute(query).all():
            row = totals[provider]
            row[0] += count
            row[1] += tokens_in or 0
            row[2] += tokens_out or 0
    ordered = sorted(totals.items(), key=lambda item: (-(item[1][1] + item[1][2]), item[0]))
    return [
        AiProviderUsage(
            provider=provider,
            requests=count,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            tokens_per_minute=FREE_TOKENS_PER_MINUTE.get(provider),
        )
        for provider, (count, tokens_in, tokens_out) in ordered
    ]


def _features(db: Session, user: UserRow, since: datetime) -> list[AiFeatureUsage]:
    """Requests and tokens per feature since `since`: chat from RequestLog (only requests that
    called a real AI service), the others from AiUsageLog (v1.13). Most tokens first."""
    chat = db.execute(
        select(
            func.count(), func.sum(RequestLogRow.tokens_in), func.sum(RequestLogRow.tokens_out)
        ).where(
            RequestLogRow.user_id == user.id,
            RequestLogRow.created_at >= since,
            RequestLogRow.provider.is_not(None),
        )
    ).one()
    rows = [(AiFeature.chat, chat[0], chat[1], chat[2])] if chat[0] else []
    query = (
        select(
            AiUsageLogRow.feature,
            func.count(),
            func.sum(AiUsageLogRow.tokens_in),
            func.sum(AiUsageLogRow.tokens_out),
        )
        .where(
            AiUsageLogRow.user_id == user.id,
            AiUsageLogRow.created_at >= since,
            AiUsageLogRow.provider.is_not(None),
        )
        .group_by(AiUsageLogRow.feature)
    )
    rows += [(AiFeature(f), n, i, o) for f, n, i, o in db.execute(query).all()]
    result = [
        AiFeatureUsage(feature=f, requests=n, tokens_in=i or 0, tokens_out=o or 0)
        for f, n, i, o in rows
    ]
    return sorted(result, key=lambda r: (-(r.tokens_in + r.tokens_out), r.feature.value))


def usage_for(db: Session, user: UserRow) -> AiUsage:
    """Today's and the last 7 days' AI usage, per service and per feature (SET-05)."""
    today, week = _start_of_day(0), _start_of_day(WEEK_DAYS - 1)
    return AiUsage(
        today=_rows(db, user, today),
        last_7_days=_rows(db, user, week),
        today_by_feature=_features(db, user, today),
        last_7_days_by_feature=_features(db, user, week),
    )
