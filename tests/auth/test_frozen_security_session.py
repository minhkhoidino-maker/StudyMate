# FROZEN (security pass, lead's request 2026-11-28): change only with the lead's OK.
"""Session hygiene: a new token on every sign-in, server-side deletion, absolute expiry and the
cookie flags (ACC-02, ACC-03, ACC-04, ACC-05; R7)."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.core.config import get_settings
from src.core.security import hash_token, new_session_token
from src.db import SessionLocal, utcnow
from src.models.tables import AuthSessionRow, PasswordResetRow, UserRow

API = "/api/v1"
CREDS = {"email": "an@example.com", "password": "secret123"}


def _sessions() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(AuthSessionRow))


def _cookie_line(res) -> str:
    lines = [v for v in res.headers.get_list("set-cookie") if v.startswith("sm_session=")]
    assert lines, "no session cookie was set"
    return lines[-1].lower()


def _insert_session(token: str, *, remember: bool = False, expires_in: timedelta | None = None):
    with SessionLocal() as db:
        user = db.scalar(select(UserRow))
        db.add(
            AuthSessionRow(
                token_hash=hash_token(token),
                user_id=user.id,
                expires_at=utcnow() + (expires_in or timedelta(hours=1)),
                remember_me=remember,
            )
        )
        db.commit()


# --- a new token on every sign-in (session fixation) ---


def test_sign_in_issues_a_new_token_and_drops_the_presented_one(signed_in: TestClient):
    old = signed_in.cookies.get("sm_session")
    assert signed_in.post(f"{API}/auth/signin", json=CREDS).status_code == 200
    new = signed_in.cookies.get("sm_session")
    assert new and new != old
    assert _sessions() == 1  # the old row is gone, not just unused
    stale = TestClient(signed_in.app)
    stale.cookies.set("sm_session", old)
    assert stale.get(f"{API}/auth/me").status_code == 401


def test_guest_and_demo_sign_in_also_replace_the_presented_token(signed_in: TestClient):
    old = signed_in.cookies.get("sm_session")
    assert signed_in.post(f"{API}/auth/guest").status_code == 201
    assert signed_in.cookies.get("sm_session") != old
    stale = TestClient(signed_in.app)
    stale.cookies.set("sm_session", old)
    assert stale.get(f"{API}/auth/me").status_code == 401


def test_a_token_the_server_never_issued_is_not_accepted(client: TestClient):
    client.cookies.set("sm_session", new_session_token())
    assert client.get(f"{API}/auth/me").status_code == 401


# --- server-side deletion ---


def test_sign_out_deletes_the_row_and_the_old_token_is_dead(signed_in: TestClient):
    token = signed_in.cookies.get("sm_session")
    assert signed_in.post(f"{API}/auth/signout").status_code == 204
    assert _sessions() == 0
    replay = TestClient(signed_in.app)
    replay.cookies.set("sm_session", token)
    assert replay.get(f"{API}/auth/me").status_code == 401


def test_sign_out_cookie_deletion_keeps_the_security_flags(signed_in: TestClient):
    line = _cookie_line(signed_in.post(f"{API}/auth/signout"))
    assert "httponly" in line and "samesite=lax" in line and "max-age=0" in line


def test_password_reset_signs_every_device_out(signed_in: TestClient):
    second = TestClient(signed_in.app)
    assert second.post(f"{API}/auth/signin", json=CREDS).status_code == 200
    assert _sessions() == 2
    with SessionLocal() as db:
        user = db.scalar(select(UserRow))
        db.add(
            PasswordResetRow(
                user_id=user.id,
                token_hash=hash_token("r" * 30),
                expires_at=utcnow() + timedelta(minutes=5),
            )
        )
        db.commit()
    res = signed_in.post(
        f"{API}/auth/password/reset", json={"token": "r" * 30, "password": "n" * 9}
    )
    assert res.status_code == 204
    assert _sessions() == 0
    assert signed_in.get(f"{API}/auth/me").status_code == 401
    assert second.get(f"{API}/auth/me").status_code == 401


def test_account_delete_removes_sessions(signed_in: TestClient):
    assert signed_in.post(f"{API}/account/delete", json={"confirm": "DELETE"}).status_code == 204
    assert _sessions() == 0


def test_an_expired_session_row_is_deleted_when_it_is_used(client: TestClient):
    token = new_session_token()
    client.post(
        f"{API}/auth/signup",
        json={
            "name": "B",
            "email": "b@example.com",
            "password": "secret123",
            "confirm_password": "secret123",
        },
    )
    client.cookies.clear()
    _insert_session(token, expires_in=timedelta(seconds=-5))
    client.cookies.set("sm_session", token)
    assert client.get(f"{API}/auth/me").status_code == 401
    with SessionLocal() as db:
        assert db.get(AuthSessionRow, hash_token(token)) is None


# --- absolute expiry ---


def test_a_session_cannot_be_kept_alive_past_the_absolute_limit(signed_in: TestClient):
    """The idle timeout slides on every request; SESSION_MAX_HOURS does not."""
    hours = get_settings().SESSION_MAX_HOURS
    old = new_session_token(utcnow() - timedelta(hours=hours + 1))
    _insert_session(old)  # not idle-expired: it was used a minute ago
    fresh = new_session_token(utcnow() - timedelta(hours=hours - 1))
    _insert_session(fresh)
    stale = TestClient(signed_in.app)
    stale.cookies.set("sm_session", old)
    assert stale.get(f"{API}/auth/me").status_code == 401
    with SessionLocal() as db:
        assert db.get(AuthSessionRow, hash_token(old)) is None
    ok = TestClient(signed_in.app)
    ok.cookies.set("sm_session", fresh)
    assert ok.get(f"{API}/auth/me").status_code == 200


def test_remember_me_does_not_slide_past_its_fixed_expiry(client: TestClient, signed_in):
    body = {**CREDS, "remember_me": True}
    res = signed_in.post(f"{API}/auth/signin", json=body)
    assert f"max-age={get_settings().REMEMBER_ME_DAYS * 86400}" in _cookie_line(res)
    with SessionLocal() as db:
        row = db.scalar(select(AuthSessionRow))
        before = row.expires_at
    signed_in.get(f"{API}/auth/me")
    with SessionLocal() as db:
        assert db.scalar(select(AuthSessionRow)).expires_at == before


# --- cookie flags ---


def test_cookie_flags_on_plain_http_in_dev(client: TestClient):
    body = {
        "name": "C",
        "email": "c@example.com",
        "password": "secret123",
        "confirm_password": "secret123",
    }
    line = _cookie_line(client.post(f"{API}/auth/signup", json=body))
    assert "httponly" in line and "samesite=lax" in line and "path=/" in line
    assert "secure" not in line
    assert "max-age" not in line  # a browser-session cookie unless "remember me" was ticked


def test_cookie_is_secure_when_the_request_is_https(client: TestClient):
    res = client.post(f"{API}/auth/guest", headers={"X-Forwarded-Proto": "https"})
    assert "secure" in _cookie_line(res).split("; ")


def test_cookie_is_secure_in_production(client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "APP_ENV", "prod")
    res = client.post(f"{API}/auth/guest", headers={"Origin": get_settings().FRONTEND_ORIGIN})
    assert "secure" in _cookie_line(res).split("; ")


def test_samesite_none_needs_secure_and_is_only_used_when_configured(
    client: TestClient, monkeypatch
):
    """A deployment with the API on another site sets COOKIE_SAMESITE=none; the origin check is
    what then stands in for SameSite, and the cookie is always Secure."""
    monkeypatch.setattr(get_settings(), "COOKIE_SAMESITE", "none")
    res = client.post(f"{API}/auth/guest")
    line = _cookie_line(res)
    assert "samesite=none" in line and "secure" in line.split("; ")
