"""Account extras: password reset, email change, demo sign-in, export and delete (ACC-05, ACC-07,
ACC-08, ACC-10)."""

import io
import json
import logging
import zipfile
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from src.auth.mailer import send_reset_password_link
from src.core.config import get_settings
from src.core.errors import AppError
from src.core.security import hash_password, hash_token, new_token, verify_password
from src.db import utcnow
from src.models.schemas import (
    Attempt,
    Conversation,
    Course,
    EmailChange,
    Exam,
    FreeSlot,
    Message,
    Notification,
    PasswordReset,
    Question,
    StoredFile,
    StudyPreferences,
    StudySession,
    Task,
    UserPublic,
)
from src.models.tables import (
    AttemptRow,
    AuthSessionRow,
    ChunkRow,
    ConversationRow,
    CourseRow,
    ExamRow,
    FreeSlotRow,
    MessageRow,
    NotificationRow,
    PasswordResetRow,
    QuestionRow,
    StoredFileRow,
    StudyPlanRow,
    StudyPreferencesRow,
    StudySessionRow,
    TaskRow,
    UserRow,
)
from src.retrieval.search import remove_chunks

log = logging.getLogger("studymate.mail")
RESET_MINUTES = 30  # ACC-05: link valid 30 min, single use
DEMO_EMAIL = "demo@demo.example.com"


# --- Password reset (ACC-05) ---



def request_reset(db: Session, email: str) -> None:
    """Create and deliver a single-use password reset link (ACC-05)."""
    user = db.scalar(
        select(UserRow).where(
            func.lower(UserRow.email) == email.strip().lower()
        )
    )

    if user is None or user.is_demo or user.email.endswith("@guest.example.com"):
        return

    settings = get_settings()
    smtp_enabled = bool(settings.SMTP_USER and settings.SMTP_PASSWORD)

    if not smtp_enabled and settings.APP_ENV not in ("dev", "test"):
        log.warning("SMTP is not configured")
        return

    user_id = user.id
    recipient = user.email
    token = new_token()
    token_hash = hash_token(token)

    link = (
        f"{settings.FRONTEND_ORIGIN.rstrip('/')}/reset-password?"
        + urlencode({"token": token})
    )

    try:
        db.execute(
            delete(PasswordResetRow).where(
                PasswordResetRow.user_id == user_id
            )
        )

        db.add(
            PasswordResetRow(
                user_id=user_id,
                token_hash=token_hash,
                expires_at=utcnow() + timedelta(minutes=RESET_MINUTES),
                used=False,
            )
        )

        db.commit()

    except Exception:
        db.rollback()
        log.warning("Unable to create password reset token")
        return

    try:
        if smtp_enabled:
            send_reset_password_link(recipient, link)
        else:
            log.warning(
                "Password reset link for user %s (valid %s min): %s",
                user_id,
                RESET_MINUTES,
                link,
            )

    except Exception:
        log.warning("Unable to deliver password reset email")

        try:
            db.execute(
                delete(PasswordResetRow).where(
                    PasswordResetRow.user_id == user_id,
                    PasswordResetRow.token_hash == token_hash,
                    PasswordResetRow.used.is_(False),
                )
            )
            db.commit()

        except Exception:
            db.rollback()
            log.warning("Unable to revoke undelivered reset token")


def change_password(
    db: Session,
    user: UserRow,
    current_password: str,
    new_password: str
) -> None:
    if not verify_password(
        current_password,
        user.password_hash
    ):
        raise AppError(
            "INVALID_CREDENTIALS",
            "Current password is incorrect",
            401
        )

    if current_password == new_password:
        raise AppError(
            "SAME_PASSWORD",
            "New password must be different",
            400
        )

    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.failed_logins = 0
    user.locked_until = None

    db.execute(
        delete(AuthSessionRow).where(
            AuthSessionRow.user_id == user.id
        )
    )

    db.execute(
        delete(PasswordResetRow).where(
            PasswordResetRow.user_id == user.id
        )
    )

    db.commit()

def reset_password(db: Session, body: PasswordReset) -> None:
    """Consume a single-use reset token and revoke existing sessions."""
    now = utcnow()

    try:
        user_id = db.execute(
            update(PasswordResetRow)
            .where(
                PasswordResetRow.token_hash == hash_token(body.token),
                PasswordResetRow.used.is_(False),
                PasswordResetRow.expires_at > now,
            )
            .values(used=True)
            .returning(PasswordResetRow.user_id)
        ).scalar_one_or_none()

        if user_id is None:
            raise AppError(
                "INVALID_TOKEN",
                "This link is invalid or has expired",
                400,
            )

        user = db.get(UserRow, user_id)

        if user is None:
            raise AppError(
                "INVALID_TOKEN",
                "This link is invalid or has expired",
                400,
            )

        user.password_hash = hash_password(body.password)
        user.must_change_password = False
        user.failed_logins = 0
        user.locked_until = None

        db.execute(
            delete(AuthSessionRow).where(
                AuthSessionRow.user_id == user.id
            )
        )

        db.execute(
            delete(PasswordResetRow).where(
                PasswordResetRow.user_id == user.id,
                PasswordResetRow.token_hash != hash_token(body.token),
            )
        )

        db.commit()

    except Exception:
        db.rollback()
        raise


def change_email(db: Session, user: UserRow, body: EmailChange) -> UserRow:
    """Change the sign-in email after checking the password (ACC-07)."""
    if not verify_password(body.password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Password is incorrect", 401)
    email = body.new_email.lower()
    taken = db.scalar(
        select(UserRow.id).where(func.lower(UserRow.email) == email, UserRow.id != user.id)
    )
    if taken:
        raise AppError("EMAIL_TAKEN", "This email is already registered", 409)
    user.email = email

    db.execute(
        delete(PasswordResetRow).where(
            PasswordResetRow.user_id == user.id
        )
    )

    db.commit()
    return user


# --- Demo account (ACC-08) ---


def demo_user(db: Session) -> UserRow:
    """The read-only demo student created by `python -m src.seed --demo` (ACC-08)."""
    user = db.scalar(select(UserRow).where(UserRow.is_demo.is_(True)))
    if user is None:
        # The command is for the team, in the server log; visitors get a plain message.
        logging.getLogger("studymate").warning(
            "Demo requested but not set up: python -m src.seed --demo"
        )
        raise AppError("NOT_FOUND", "The demo is not available right now", 404)
    return user


# --- Export and delete (ACC-10) ---


def _rows(db: Session, model, *where) -> list:
    return list(db.scalars(select(model).where(*where)))


def export_zip(db: Session, user: UserRow) -> bytes:
    """ZIP with data.json (everything the user owns) and the original files (ACC-10)."""
    exams = _rows(db, ExamRow, ExamRow.user_id == user.id)
    exam_ids = [e.id for e in exams]
    plans = _rows(db, StudyPlanRow, StudyPlanRow.user_id == user.id)
    conversations = _rows(db, ConversationRow, ConversationRow.user_id == user.id)
    files = _rows(db, StoredFileRow, StoredFileRow.user_id == user.id)
    dump = {
        "user": UserPublic.model_validate(user).model_dump(mode="json"),
        "study_preferences": StudyPreferences.model_validate(
            db.get(StudyPreferencesRow, user.id)
        ).model_dump(mode="json"),
        "courses": [
            Course.model_validate(r).model_dump(mode="json")
            for r in _rows(db, CourseRow, CourseRow.user_id == user.id)
        ],
        "free_slots": [
            FreeSlot.model_validate(r).model_dump(mode="json")
            for r in _rows(db, FreeSlotRow, FreeSlotRow.user_id == user.id)
        ],
        "tasks": [
            Task.model_validate(r).model_dump(mode="json")
            for r in _rows(db, TaskRow, TaskRow.user_id == user.id)
        ],
        "study_sessions": [
            StudySession.model_validate(r).model_dump(mode="json")
            for r in _rows(db, StudySessionRow, StudySessionRow.plan_id.in_([p.id for p in plans]))
        ],
        "files": [StoredFile.model_validate(r).model_dump(mode="json") for r in files],
        "exams": [Exam.model_validate(r).model_dump(mode="json") for r in exams],
        "questions": [
            Question.model_validate(r).model_dump(mode="json")
            for r in _rows(db, QuestionRow, QuestionRow.exam_id.in_(exam_ids))
        ],
        "attempts": [
            Attempt.model_validate(r).model_dump(mode="json")
            for r in _rows(db, AttemptRow, AttemptRow.user_id == user.id)
        ],
        "conversations": [
            Conversation.model_validate(r).model_dump(mode="json") for r in conversations
        ],
        "messages": [
            Message.model_validate(r).model_dump(mode="json")
            for r in _rows(
                db, MessageRow, MessageRow.conversation_id.in_([c.id for c in conversations])
            )
        ],
        "notifications": [
            Notification.model_validate(r).model_dump(mode="json")
            for r in _rows(db, NotificationRow, NotificationRow.user_id == user.id)
        ],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("data.json", json.dumps(dump, ensure_ascii=False, indent=2))
        for f in files:
            path = Path(f.storage_path)
            if path.exists():
                zf.write(path, f"files/{f.id}-{Path(f.name).name}")
    return buffer.getvalue()


def delete_account(db: Session, user: UserRow, confirm: str) -> None:
    """Delete the user, their files on disk, index entries and logs (ACC-10, R7)."""
    if confirm != "DELETE":
        raise AppError("VALIDATION_ERROR", 'Type "DELETE" to confirm', 422)
    if user.is_demo:
        raise AppError("DEMO_READ_ONLY", "The demo account is read-only", 403)
    files = _rows(db, StoredFileRow, StoredFileRow.user_id == user.id)
    chunks = _rows(db, ChunkRow, ChunkRow.file_id.in_([f.id for f in files]))
    remove_chunks(db, chunks)  # the FTS index is not covered by foreign-key cascades
    for f in files:
        Path(f.storage_path).unlink(missing_ok=True)
    db.delete(user)  # every other table cascades on users.id
    db.commit()
