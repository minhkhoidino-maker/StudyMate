"""Password hashing and session tokens (ACC-01, ACC-02)."""

import hashlib
import secrets

import bcrypt


def hash_password(password: str) -> str:
    """Return a bcrypt hash of the password (ACC-01)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password against its bcrypt hash (ACC-02)."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def new_token() -> str:
    """Return a random URL-safe token for sessions and reset links."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Return the SHA-256 hex digest; only this is stored in the database."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
