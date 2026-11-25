"""AI usage of the student's chats, per service, for the Settings page (SET-05). Owner: Khoa.

Every chat request stores the tokens the providers reported (`RequestLog.tokens_in/out`, schema
v1.12) and the service that used the most of them. This module only adds them up; it never
calls a provider. Exams, file summaries and other features are not counted yet.
"""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.models.schemas import AiProviderUsage, AiUsage
from src.models.tables import RequestLogRow, UserRow

WEEK_DAYS = 7
# Free-tier tokens per minute of the default models in .env.example; None when not published.
# Groq openai/gpt-oss-120b: 8000 (the 429 errors Hà saw in long chats).
FREE_TOKENS_PER_MINUTE = {"groq": 8000}
OWN_KEY_PREFIX = "own:"  # the student's own key (IDEA-005), e.g. "own:openrouter"


def usage_label(provider: str | None) -> str | None:
    """The service name kept in RequestLog: "groq", or "own:groq" for the student's own key,
    without the user id the key client carries ("user12-groq") (SET-05)."""
    if not provider:
        return None
    if provider.startswith("user") and "-" in provider:
        return OWN_KEY_PREFIX + provider.split("-", 1)[1]
    return provider


def _start_of_day(days_ago: int) -> datetime:
    """Local midnight `days_ago` days back (APP_TIMEZONE), as an aware datetime."""
    zone = ZoneInfo(get_settings().APP_TIMEZONE)
    today = datetime.now(zone).date() - timedelta(days=days_ago)
    return datetime.combine(today, time.min, tzinfo=zone)


def _rows(db: Session, user: UserRow, since: datetime) -> list[AiProviderUsage]:
    """Requests and tokens per service since `since`, most tokens first."""
    total = func.sum(RequestLogRow.tokens_in) + func.sum(RequestLogRow.tokens_out)
    query = (
        select(
            RequestLogRow.provider,
            func.count(),
            func.sum(RequestLogRow.tokens_in),
            func.sum(RequestLogRow.tokens_out),
        )
        .where(
            RequestLogRow.user_id == user.id,
            RequestLogRow.created_at >= since,
            RequestLogRow.provider.is_not(None),
        )
        .group_by(RequestLogRow.provider)
        .order_by(total.desc(), RequestLogRow.provider)
    )
    return [
        AiProviderUsage(
            provider=provider,
            requests=count,
            tokens_in=tokens_in or 0,
            tokens_out=tokens_out or 0,
            tokens_per_minute=FREE_TOKENS_PER_MINUTE.get(provider),
        )
        for provider, count, tokens_in, tokens_out in db.execute(query).all()
    ]


def usage_for(db: Session, user: UserRow) -> AiUsage:
    """Today's and the last 7 days' AI usage of the student's chats (SET-05)."""
    return AiUsage(
        today=_rows(db, user, _start_of_day(0)),
        last_7_days=_rows(db, user, _start_of_day(WEEK_DAYS - 1)),
    )
