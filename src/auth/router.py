"""Account API routes. Owner: lead. Contract: docs/api.md."""

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import Response as RawResponse
from sqlalchemy.orm import Session

from src.auth import account, ai_key, ai_usage, service
from src.auth.deps import SESSION_COOKIE, current_user, writable_user
from src.core import ratelimit
from src.core.config import get_settings
from src.core.errors import AppError
from src.core.http_security import is_https
from src.db import get_db
from src.models.schemas import (
    AccountDelete,
    AiKeyCreate,
    AiKeyPublic,
    AiKeyUpdate,
    AiUsage,
    EmailChange,
    LoginRequest,
    PasswordForgot,
    PasswordReset,
    PlanReason,
    StudyPreferences,
    StudyPreferencesUpdate,
    UserCreate,
    UserPublic,
    UserUpdate,
)
from src.models.tables import StudyPreferencesRow, UserRow
from src.planner.service import replan

router = APIRouter(tags=["auth"])


def _cookie_flags(request: Request) -> dict:
    """Attributes shared by setting and clearing the session cookie (R7)."""
    settings = get_settings()
    samesite = settings.COOKIE_SAMESITE.lower()
    if samesite not in ("lax", "strict", "none"):
        samesite = "lax"
    secure = settings.APP_ENV == "prod" or is_https(request.headers, request.url.scheme)
    return {"httponly": True, "samesite": samesite, "secure": secure or samesite == "none"}


def _set_cookie(request: Request, response: Response, token: str, max_age: int | None) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, path="/", **_cookie_flags(request))


def _clear_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", **_cookie_flags(request))


def _begin_session(
    db: Session, request: Request, response: Response, user: UserRow, remember_me: bool
) -> None:
    """Sign in with a brand-new token; a token the browser presented is deleted (R7)."""
    service.end_session(db, request.cookies.get(SESSION_COOKIE))
    token, max_age = service.start_session(db, user, remember_me)
    _set_cookie(request, response, token, max_age if remember_me else None)


def _auth_limit(request: Request, area: str) -> None:
    """R7: sign-in, sign-up and reset requests are counted per IP address."""
    client = request.client.host if request.client else "unknown"
    ratelimit.check(f"{area}:{client}", get_settings().AUTH_PER_MINUTE, 60)


def limit_signin(request: Request) -> None:
    """Dependency: throttle password guessing (ACC-02)."""
    _auth_limit(request, "signin")


def limit_signup(request: Request) -> None:
    """Dependency: throttle account creation (ACC-01)."""
    _auth_limit(request, "signup")


def limit_reset(request: Request) -> None:
    """Dependency: throttle reset-link requests and guesses (ACC-05)."""
    _auth_limit(request, "reset")


@router.post(
    "/auth/signup",
    response_model=UserPublic,
    status_code=201,
    dependencies=[Depends(limit_signup)],
)
def signup(
    body: UserCreate, request: Request, response: Response, db: Session = Depends(get_db)
) -> UserRow:
    """Create an account and sign in (ACC-01)."""
    user = service.create_user(db, body)
    _begin_session(db, request, response, user, remember_me=False)
    return user


@router.post("/auth/signin", response_model=UserPublic, dependencies=[Depends(limit_signin)])
def signin(
    body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> UserRow:
    """Sign in with email and password (ACC-02, ACC-04)."""
    user = service.authenticate(db, body)
    _begin_session(db, request, response, user, body.remember_me)
    return user


@router.post("/auth/guest", response_model=UserPublic, status_code=201)
def guest(request: Request, response: Response, db: Session = Depends(get_db)) -> UserRow:
    """Start a new guest account with sample data, kept for REMEMBER_ME_DAYS (ACC-11)."""
    client = request.client.host if request.client else "unknown"
    ratelimit.check(f"guest:{client}", get_settings().GUEST_PER_HOUR, 3600)
    user = service.create_guest(db)
    _begin_session(db, request, response, user, remember_me=True)
    return user


@router.post("/auth/signout", status_code=204)
def signout(
    request: Request,
    response: Response,
    sm_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> None:
    """End the session on the server and in the browser (ACC-03)."""
    service.end_session(db, sm_session)
    _clear_cookie(request, response)


@router.get("/auth/me", response_model=UserPublic)
def me(user: UserRow = Depends(current_user)) -> UserRow:
    """Return the signed-in user (ACC-02)."""
    return user


@router.patch("/auth/me", response_model=UserPublic)
def update_me(
    body: UserUpdate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> UserRow:
    """Update profile, language or theme (ACC-07, SET-03); a learner level sent here is the
    student's own choice, which a later guess never overwrites (ACC-12)."""
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(user, field, value)
    if "learner_level" in changes:
        user.learner_level_source = "student" if changes["learner_level"] is not None else None
    db.commit()
    return user


@router.get("/settings/study-preferences", response_model=StudyPreferences)
def get_study_preferences(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> StudyPreferencesRow:
    """Return the planner preferences (SET-02)."""
    return db.get(StudyPreferencesRow, user.id)


@router.patch("/settings/study-preferences", response_model=StudyPreferences)
def update_study_preferences(
    body: StudyPreferencesUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> StudyPreferencesRow:
    """Change planner preferences (SET-02)."""
    prefs = db.get(StudyPreferencesRow, user.id)
    dump = body.model_dump(exclude_unset=True)
    if "daily_rest_intervals" in dump and body.daily_rest_intervals is not None:
        dump["daily_rest_intervals"] = [
            {"start": r.start.isoformat(), "end": r.end.isoformat()}
            for r in body.daily_rest_intervals
        ]
    # BUG-16: the schema checks a window sent whole; one end is checked against the stored one
    start = dump.get("preferred_start", prefs.preferred_start)
    end = dump.get("preferred_end", prefs.preferred_end)
    if start is not None and end is not None and end <= start:
        details = [{"field": "preferred_end", "msg": "must be after preferred_start"}]
        raise AppError("VALIDATION_ERROR", "Invalid input", 422, details)
    if dump.get("rest_dates") is not None:  # a JSON column
        dump["rest_dates"] = [day.isoformat() for day in body.rest_dates]
    if body.refused_rules is not None:  # R36
        dump["refused_rules"] = [rule.value for rule in dict.fromkeys(body.refused_rules)]
    for field, value in dump.items():
        setattr(prefs, field, value)
    db.commit()
    if dump.keys() - {"aquarium_scene", "chat_backdrop"}:
        replan(db, user, PlanReason.settings_changed)
    return prefs


@router.get("/settings/ai-key", response_model=AiKeyPublic | None)
def get_ai_key(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> AiKeyPublic | None:
    """The student's own AI key: provider, model, last 4 characters, status (IDEA-005)."""
    return ai_key.get_key(db, user)


@router.get("/settings/ai-usage", response_model=AiUsage)
def get_ai_usage(user: UserRow = Depends(current_user), db: Session = Depends(get_db)) -> AiUsage:
    """Tokens the student's chats used today and in the last 7 days, per AI service (SET-05)."""
    return ai_usage.usage_for(db, user)


def _ai_key_limit(user: UserRow) -> None:
    """R7: every save, test or model switch calls the provider, so it is counted per user."""
    ratelimit.check(f"ai-key:{user.id}", get_settings().AI_KEY_CHECKS_PER_HOUR, 3600)


@router.put("/settings/ai-key", response_model=AiKeyPublic)
def save_ai_key(
    body: AiKeyCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> AiKeyPublic:
    """Test and save the student's own AI key, encrypted (IDEA-005)."""
    _ai_key_limit(user)
    return ai_key.save_key(db, user, body)


@router.patch("/settings/ai-key", response_model=AiKeyPublic)
def update_ai_key(
    body: AiKeyUpdate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> AiKeyPublic:
    """Use another model of the saved key (IDEA-005)."""
    _ai_key_limit(user)
    return ai_key.set_model(db, user, body)


@router.post("/settings/ai-key/test", response_model=AiKeyPublic)
def test_ai_key(
    user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> AiKeyPublic:
    """Call the saved key once and record whether it works (IDEA-005)."""
    _ai_key_limit(user)
    return ai_key.test_key(db, user)


@router.delete("/settings/ai-key", status_code=204)
def delete_ai_key(user: UserRow = Depends(writable_user), db: Session = Depends(get_db)) -> None:
    """Forget the student's own AI key (IDEA-005)."""
    ai_key.delete_key(db, user)


@router.post("/auth/demo", response_model=UserPublic)
def demo(request: Request, response: Response, db: Session = Depends(get_db)) -> UserRow:
    """Sign in as the read-only demo student (ACC-08)."""
    user = account.demo_user(db)
    _begin_session(db, request, response, user, remember_me=False)
    return user


@router.post("/auth/password/forgot", status_code=202, dependencies=[Depends(limit_reset)])
def forgot_password(body: PasswordForgot, db: Session = Depends(get_db)) -> dict:
    """Send a reset link; same answer whether the email exists or not (ACC-05)."""
    account.request_reset(db, body.email)
    return {"detail": "If this email has an account, a reset link was sent."}


@router.post("/auth/password/reset", status_code=204, dependencies=[Depends(limit_reset)])
def reset_password(body: PasswordReset, db: Session = Depends(get_db)) -> None:
    """Set a new password with a valid single-use link (ACC-05)."""
    account.reset_password(db, body)


@router.post("/auth/email", response_model=UserPublic)
def change_email(
    body: EmailChange, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> UserRow:
    """Change the sign-in email; needs the password (ACC-07)."""
    return account.change_email(db, user, body)


@router.get("/account/export")
def export_data(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> RawResponse:
    """Download everything as a ZIP (JSON + original files) (ACC-10)."""
    data = account.export_zip(db, user)
    headers = {"Content-Disposition": 'attachment; filename="studymate-export.zip"'}
    return RawResponse(content=data, media_type="application/zip", headers=headers)


@router.post("/account/delete", status_code=204)
def delete_account(
    body: AccountDelete,
    request: Request,
    response: Response,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete the account and all its data after typing DELETE (ACC-10)."""
    account.delete_account(db, user, body.confirm)
    _clear_cookie(request, response)
