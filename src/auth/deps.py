"""FastAPI dependencies for the signed-in user."""

from datetime import timedelta

from fastapi import Cookie, Depends, Request
from sqlalchemy.orm import Session

from src.ai.mode import mark_user
from src.core.config import get_settings
from src.core.errors import AppError
from src.core.security import hash_token, session_issued_at
from src.db import get_db, utcnow
from src.models.tables import AuthSessionRow, UserRow

SESSION_COOKIE = "sm_session"


def current_user(
    sm_session: str | None = Cookie(default=None), db: Session = Depends(get_db)
) -> UserRow:
    """Return the signed-in user or raise 401; slides the idle timeout (ACC-04)."""
    if not sm_session:
        raise AppError("UNAUTHORIZED", "Please sign in", 401)
    row = db.get(AuthSessionRow, hash_token(sm_session))
    now = utcnow()
    if row is None:
        raise AppError("UNAUTHORIZED", "Your session has expired, please sign in again", 401)
    issued = session_issued_at(sm_session)
    too_old = (
        issued is not None
        and not row.remember_me
        and now - issued > timedelta(hours=get_settings().SESSION_MAX_HOURS)
    )
    if row.expires_at <= now or too_old:  # R7: an ended session leaves no row behind
        db.delete(row)
        db.commit()
        raise AppError("UNAUTHORIZED", "Your session has expired, please sign in again", 401)
    if not row.remember_me:
        row.expires_at = now + timedelta(hours=get_settings().SESSION_IDLE_HOURS)
    row.last_seen_at = now
    db.commit()
    user = db.get(UserRow, row.user_id)
    if user is None:
        raise AppError("UNAUTHORIZED", "Please sign in", 401)
    mark_user(user)  # v2, D10: the No-AI switch applies to this whole request
    return user


def writable_user(request: Request, user: UserRow = Depends(current_user)) -> UserRow:
    """Like current_user, but blocks writes from the read-only demo account (ACC-08)."""
    if user.is_demo and request.method not in ("GET", "HEAD", "OPTIONS"):
        raise AppError("DEMO_READ_ONLY", "The demo account is read-only", 403)
    return user
