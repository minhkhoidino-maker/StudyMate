"""Account logic: sign-up, sign-in with lockout, sign-out, guest accounts (ACC-01..04, ACC-11)."""

import secrets
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.auth.guest_seed import seed_guest_data
from src.core.config import get_settings
from src.core.errors import AppError
from src.core.security import (
    hash_password,
    hash_token,
    new_session_token,
    new_token,
    verify_password,
)
from src.db import utcnow
from src.models.schemas import LoginRequest, UserCreate
from src.models.tables import (
    AuthSessionRow,
    NotificationPreferencesRow,
    StudyPreferencesRow,
    UserRow,
)
from src.planner.scheduler import DEFAULT_STUDY_END, DEFAULT_STUDY_START

GENERIC_LOGIN_ERROR = "Email or password is incorrect"
_DUMMY_HASH = hash_password("studymate-no-such-user")
GUEST_EMAIL_DOMAIN = "guest.example.com"  # reserved domain: never a real inbox


def new_preferences(user_id: int) -> StudyPreferencesRow:
    """Study preferences of a new account, with a 08:00–22:00 study window so the first plan
    doesn't start at 06:00; the student can change it in Settings (SET-02)."""
    return StudyPreferencesRow(
        user_id=user_id, preferred_start=DEFAULT_STUDY_START, preferred_end=DEFAULT_STUDY_END
    )


def create_user(db: Session, body: UserCreate) -> UserRow:
    """Create an account with default preferences (ACC-01)."""
    email = body.email.lower()
    if db.scalar(select(UserRow).where(func.lower(UserRow.email) == email)):
        raise AppError("EMAIL_TAKEN", "This email is already registered", 409)
    user = UserRow(name=body.name.strip(), email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    db.add(new_preferences(user.id))
    db.add(NotificationPreferencesRow(user_id=user.id))
    db.commit()
    return user


def create_guest(db: Session) -> UserRow:
    """Create a throwaway account with sample data; nobody knows its password (ACC-11)."""
    if not get_settings().GUEST_ENABLED:
        raise AppError("GUEST_DISABLED", "Guest accounts are turned off", 403)
    user = UserRow(
        name="Guest",
        email=f"guest-{secrets.token_hex(6)}@{GUEST_EMAIL_DOMAIN}",
        password_hash=hash_password(new_token()),
        onboarding_done=True,
    )
    db.add(user)
    db.flush()
    db.add(new_preferences(user.id))
    db.add(NotificationPreferencesRow(user_id=user.id))
    seed_guest_data(db, user)
    db.commit()
    return user


def authenticate(db: Session, body: LoginRequest) -> UserRow:
    """Check credentials; lock the account after too many failures (ACC-02)."""
    settings = get_settings()
    user = db.scalar(select(UserRow).where(func.lower(UserRow.email) == body.email.lower()))
    now = utcnow()
    if user is None:
        verify_password(body.password, _DUMMY_HASH)  # same time as a wrong password (R7)
        raise AppError("INVALID_CREDENTIALS", GENERIC_LOGIN_ERROR, 401)
    if user.locked_until and user.locked_until > now:
        raise AppError("ACCOUNT_LOCKED", "Too many attempts. Try again in a few minutes", 423)
    if not verify_password(body.password, user.password_hash):
        user.failed_logins += 1
        if user.failed_logins >= settings.MAX_FAILED_LOGINS:
            user.locked_until = now + timedelta(minutes=settings.LOCKOUT_MINUTES)
            user.failed_logins = 0
        db.commit()
        raise AppError("INVALID_CREDENTIALS", GENERIC_LOGIN_ERROR, 401)
    user.failed_logins = 0
    user.locked_until = None
    db.commit()
    return user


def start_session(db: Session, user: UserRow, remember_me: bool) -> tuple[str, int]:
    """Create a session; return (raw token for the cookie, max_age seconds) (ACC-04)."""
    settings = get_settings()
    if remember_me:
        lifetime = timedelta(days=settings.REMEMBER_ME_DAYS)
    else:
        lifetime = timedelta(hours=settings.SESSION_IDLE_HOURS)
    token = new_session_token()
    db.add(
        AuthSessionRow(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=utcnow() + lifetime,
            remember_me=remember_me,
        )
    )
    db.commit()
    return token, int(lifetime.total_seconds())


def end_session(db: Session, token: str | None) -> None:
    """Delete the session row so the token can never be reused (ACC-03)."""
    if not token:
        return
    row = db.get(AuthSessionRow, hash_token(token))
    if row is not None:
        db.delete(row)
        db.commit()
