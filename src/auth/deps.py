"""FastAPI dependencies for the signed-in user."""

from datetime import timedelta

from fastapi import Cookie, Depends, Request
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.errors import AppError
from src.core.security import hash_token
from src.db import get_db, utcnow
from src.models.tables import AuthSessionRow, UserRow

SESSION_COOKIE = "sm_session"



def current_user(
    request: Request,
    sm_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db)
) -> UserRow:

    if not sm_session:
        raise AppError(
            "UNAUTHORIZED",
            "Please sign in",
            401
        )

    row = db.get(
        AuthSessionRow,
        hash_token(sm_session)
    )

    now = utcnow()

    if row is None or row.expires_at <= now:
        raise AppError(
            "UNAUTHORIZED",
            "Your session has expired",
            401
        )

    if not row.remember_me:
        row.expires_at = now + timedelta(
            hours=get_settings().SESSION_IDLE_HOURS
        )

    row.last_seen_at = now
    db.commit()

    user = db.get(UserRow, row.user_id)

    if user is None:
        raise AppError(
            "UNAUTHORIZED",
            "Please sign in",
            401
        )

    allowed = (
        (
            request.url.path.endswith(
                "/auth/password/change"
            )
            and request.method == "POST"
        )
        or (
            request.url.path.endswith("/auth/me")
            and request.method == "GET"
        )
        or (
            request.url.path.endswith("/auth/signout")
            and request.method == "POST"
        )
    )

    if user.must_change_password and not allowed:
        raise AppError(
            "PASSWORD_CHANGE_REQUIRED",
            "Please change your temporary password",
            403
        )

    return user

def writable_user(request: Request, user: UserRow = Depends(current_user)) -> UserRow:
    """Like current_user, but blocks writes from the read-only demo account (ACC-08)."""
    if user.is_demo and request.method not in ("GET", "HEAD", "OPTIONS"):
        raise AppError("DEMO_READ_ONLY", "The demo account is read-only", 403)
    return user
