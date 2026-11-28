"""Account API routes. Owner: lead. Contract: docs/api.md."""

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import Response as RawResponse
from sqlalchemy.orm import Session

from src.auth import account, ai_key, ai_usage, service
from src.auth.deps import SESSION_COOKIE, current_user, writable_user
from src.core import ratelimit
from src.core.config import get_settings
from src.core.errors import AppError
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
    StudyPreferences,
    StudyPreferencesUpdate,
    UserCreate,
    UserPublic,
    UserUpdate,
)
from src.models.tables import StudyPreferencesRow, UserRow

router = APIRouter(tags=["auth"])


def _set_cookie(response: Response, token: str, max_age: int | None) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=get_settings().APP_ENV == "prod",
        path="/",
    )


@router.post("/auth/signup", response_model=UserPublic, status_code=201)
def signup(body: UserCreate, response: Response, db: Session = Depends(get_db)) -> UserRow:
    """Create an account and sign in (ACC-01)."""
    user = service.create_user(db, body)
    token, _ = service.start_session(db, user, remember_me=False)
    _set_cookie(response, token, None)
    return user


@router.post("/auth/signin", response_model=UserPublic)
def signin(body: LoginRequest, response: Response, db: Session = Depends(get_db)) -> UserRow:
    """Sign in with email and password (ACC-02, ACC-04)."""
    user = service.authenticate(db, body)
    token, max_age = service.start_session(db, user, body.remember_me)
    _set_cookie(response, token, max_age if body.remember_me else None)
    return user


@router.post("/auth/guest", response_model=UserPublic, status_code=201)
def guest(request: Request, response: Response, db: Session = Depends(get_db)) -> UserRow:
    """Start a new guest account with sample data, kept for REMEMBER_ME_DAYS (ACC-11)."""
    client = request.client.host if request.client else "unknown"
    ratelimit.check(f"guest:{client}", get_settings().GUEST_PER_HOUR, 3600)
    user = service.create_guest(db)
    token, max_age = service.start_session(db, user, remember_me=True)
    _set_cookie(response, token, max_age)
    return user


@router.post("/auth/signout", status_code=204)
def signout(
    response: Response,
    sm_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> None:
    """End the session on the server and in the browser (ACC-03)."""
    service.end_session(db, sm_session)
    response.delete_cookie(SESSION_COOKIE, path="/")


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
    for field, value in dump.items():
        setattr(prefs, field, value)
    db.commit()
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
def demo(response: Response, db: Session = Depends(get_db)) -> UserRow:
    """Sign in as the read-only demo student (ACC-08)."""
    user = account.demo_user(db)
    token, _ = service.start_session(db, user, remember_me=False)
    _set_cookie(response, token, None)
    return user


@router.post("/auth/password/forgot", status_code=202)
def forgot_password(body: PasswordForgot, db: Session = Depends(get_db)) -> dict:
    """Send a reset link; same answer whether the email exists or not (ACC-05)."""
    account.request_reset(db, body.email)
    return {"detail": "If this email has an account, a reset link was sent."}


@router.post("/auth/password/reset", status_code=204)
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
    response: Response,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete the account and all its data after typing DELETE (ACC-10)."""
    account.delete_account(db, user, body.confirm)
    response.delete_cookie(SESSION_COOKIE, path="/")
