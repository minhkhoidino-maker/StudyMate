"""The student's own AI key (IDEA-005, ADR 0012).

A key is tested before it is stored: its model list is read and the chosen model (or the
strongest one, by `ai.model_rank`) must answer one tiny call. Only then is the key saved,
encrypted with `core.security.encrypt_secret`. It is never returned, logged or sent anywhere but
its own provider. The chat tries it first and falls back to the team's providers.
"""

import re

from sqlalchemy.orm import Session

from src.ai.llm import ANTHROPIC_MODELS, LLMError, list_user_models, ping_user_key
from src.ai.model_rank import rank_models
from src.core.config import get_settings
from src.core.errors import AppError
from src.core.security import decrypt_secret, encrypt_secret, secret_key_is_default
from src.db import utcnow
from src.models.schemas import (
    AiKeyCreate,
    AiKeyPublic,
    AiKeyStatus,
    AiKeyUpdate,
    AiModelOption,
)
from src.models.tables import UserAiKeyRow, UserRow

MESSAGE_CHARS = 200
UNREADABLE = "The saved key can't be read any more (the server's secret changed). Enter it again."


def _public(row: UserAiKeyRow) -> AiKeyPublic:
    return AiKeyPublic(
        provider=row.provider,
        model=row.model,
        key_hint=row.key_hint,
        status=row.status,
        message=row.message,
        models=row.models,
        checked_at=row.checked_at,
    )


def _short(error: LLMError) -> str:
    """The provider's own short message; `_http_error` never includes the key or the prompt.
    The internal client name "user12-openrouter" is shown as "openrouter"."""
    return re.sub(r"^user\d+-", "", str(error))[:MESSAGE_CHARS]


def _models(provider: str, api_key: str) -> list[AiModelOption]:
    """The key's chat models, strongest first; raises AppError when the key is refused."""
    try:
        names = list_user_models(provider, api_key)
    except LLMError as error:
        if provider != "anthropic":
            raise AppError("AI_KEY_INVALID", _short(error), 400) from error
        names = ANTHROPIC_MODELS  # its list may need other headers; the test call decides
    return rank_models(names)


def get_key(db: Session, user: UserRow) -> AiKeyPublic | None:
    """The saved key's public details, or None (IDEA-005)."""
    row = db.get(UserAiKeyRow, user.id)
    return _public(row) if row else None


def save_key(db: Session, user: UserRow, body: AiKeyCreate) -> AiKeyPublic:
    """Test the key, pick the model, store it encrypted (IDEA-005). A failing key is not stored,
    and no key is stored while SECRET_KEY is still the published default (R7)."""
    if secret_key_is_default() and get_settings().APP_ENV != "test":
        raise AppError(
            "AI_KEY_SECRET_NOT_SET",
            "This server still uses the default SECRET_KEY, so your key could not be stored "
            "safely. Ask the admin to set SECRET_KEY in .env.",
            409,
        )
    api_key = body.api_key.strip()
    provider = body.provider.value
    models = _models(provider, api_key)
    ids = [m.id for m in models]
    if body.model and ids and body.model not in ids:
        raise AppError("AI_KEY_MODEL_UNKNOWN", f"This key cannot use the model '{body.model}'", 400)
    model = body.model or (ids[0] if ids else "")
    if not model:
        raise AppError("AI_KEY_NO_MODEL", "This key has no chat model to use", 400)
    try:
        ping_user_key(provider, api_key, model, user.id)
    except LLMError as error:
        raise AppError("AI_KEY_INVALID", _short(error), 400) from error
    row = db.get(UserAiKeyRow, user.id) or UserAiKeyRow(user_id=user.id)
    row.provider = provider
    row.model = model
    row.key_encrypted = encrypt_secret(api_key)
    row.key_hint = f"…{api_key[-4:]}"
    row.status = AiKeyStatus.ok.value
    row.message = ""
    row.models = [m.model_dump() for m in models]
    row.checked_at = utcnow()
    db.add(row)
    db.commit()
    return _public(row)


def _owned(db: Session, user: UserRow) -> UserAiKeyRow:
    row = db.get(UserAiKeyRow, user.id)
    if row is None:
        raise AppError("NOT_FOUND", "No AI key saved", 404)
    return row


def test_key(db: Session, user: UserRow) -> AiKeyPublic:
    """Call the saved key's model once and record ok / failed with the reason (IDEA-005)."""
    row = _owned(db, user)
    api_key = decrypt_secret(row.key_encrypted)
    if api_key is None:
        row.status, row.message = AiKeyStatus.failed.value, UNREADABLE
    else:
        try:
            ping_user_key(row.provider, api_key, row.model, user.id)
            row.status, row.message = AiKeyStatus.ok.value, ""
        except LLMError as error:
            row.status, row.message = AiKeyStatus.failed.value, _short(error)
    row.checked_at = utcnow()
    db.commit()
    return _public(row)


def set_model(db: Session, user: UserRow, body: AiKeyUpdate) -> AiKeyPublic:
    """Use another model of the same key; it is tested first (IDEA-005)."""
    row = _owned(db, user)
    if body.model not in [m["id"] for m in row.models]:
        raise AppError("AI_KEY_MODEL_UNKNOWN", f"This key cannot use the model '{body.model}'", 400)
    api_key = decrypt_secret(row.key_encrypted)
    if api_key is None:
        raise AppError("AI_KEY_INVALID", UNREADABLE, 400)
    try:
        ping_user_key(row.provider, api_key, body.model, user.id)
    except LLMError as error:
        raise AppError("AI_KEY_INVALID", _short(error), 400) from error
    row.model, row.status, row.message, row.checked_at = body.model, "ok", "", utcnow()
    db.commit()
    return _public(row)


def delete_key(db: Session, user: UserRow) -> None:
    """Forget the key (IDEA-005)."""
    row = db.get(UserAiKeyRow, user.id)
    if row is not None:
        db.delete(row)
        db.commit()


def chat_key(db: Session, user: UserRow) -> tuple[str, str, str, int] | None:
    """(provider, key, model, user id) for `get_llm`, or None when no usable key (IDEA-005)."""
    row = db.get(UserAiKeyRow, user.id)
    if row is None:
        return None
    api_key = decrypt_secret(row.key_encrypted)
    return (row.provider, api_key, row.model, user.id) if api_key else None
