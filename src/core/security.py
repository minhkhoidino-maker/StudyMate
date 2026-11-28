"""Password hashing, session tokens and stored secrets (ACC-01, ACC-02, IDEA-005)."""

import hashlib
import secrets
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import bcrypt

if TYPE_CHECKING:
    from cryptography.fernet import Fernet


def hash_password(password: str) -> str:
    """Return a bcrypt hash of the password (ACC-01)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password against its bcrypt hash (ACC-02)."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def new_token() -> str:
    """Return a random URL-safe token for sessions and reset links."""
    return secrets.token_urlsafe(32)


def new_session_token(issued: datetime | None = None) -> str:
    """Session token "<issue time>.<random>"; the whole string is hashed, so the time cannot be
    changed by the client, and the server can end a session at an absolute age (R7)."""
    stamp = int((issued or datetime.now(UTC)).timestamp())
    return f"{stamp}.{secrets.token_urlsafe(32)}"


def session_issued_at(token: str) -> datetime | None:
    """When a session token was issued; None for a token from before this format."""
    head, _, rest = token.partition(".")
    if not rest or not head.isdigit():
        return None
    return datetime.fromtimestamp(int(head), UTC)


def hash_token(token: str) -> str:
    """Return the SHA-256 hex digest; only this is stored in the database."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


DEFAULT_SECRETS = {"", "change-me", "change-me-in-.env"}  # config.py and .env.example defaults


def secret_key_is_default() -> bool:
    """True while SECRET_KEY is still a published default: anything encrypted with it could be
    read by anyone who gets the database file (IDEA-005, R7)."""
    from src.core.config import get_settings

    return get_settings().SECRET_KEY.strip() in DEFAULT_SECRETS


def _fernet() -> "Fernet":
    """Fernet cipher whose key is derived from SECRET_KEY (IDEA-005). Changing SECRET_KEY makes
    stored AI keys unreadable: students then enter their key again."""
    import base64

    from cryptography.fernet import Fernet

    from src.core.config import get_settings

    digest = hashlib.sha256(get_settings().SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(value: str) -> str:
    """Encrypt a secret (a student's AI key) for storage (IDEA-005)."""
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str | None:
    """Decrypt a stored secret; None when it cannot be read (SECRET_KEY changed) (IDEA-005)."""
    from cryptography.fernet import InvalidToken

    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
