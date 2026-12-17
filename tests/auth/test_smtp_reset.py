"""SMTP password reset delivery and password-changed notification tests (ACC-05)."""

from urllib.parse import parse_qs, urlparse

from sqlalchemy import select

from src.auth import account
from src.core.config import get_settings
from src.db import SessionLocal
from src.models.tables import PasswordResetRow

API = "/api/v1"


def enable_mock_smtp(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "SMTP_USER", "test@example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "fake-test-password")


def test_smtp_reset_success_and_changed_notice(signed_in, monkeypatch):
    enable_mock_smtp(monkeypatch)
    sent_links: list[tuple[str, str]] = []
    sent_notices: list[str] = []

    monkeypatch.setattr(
        account,
        "send_reset_password_link",
        lambda recipient, link: sent_links.append((recipient, link)),
    )
    monkeypatch.setattr(
        account,
        "send_password_changed_notice",
        lambda recipient: sent_notices.append(recipient),
    )

    res = signed_in.post(f"{API}/auth/password/forgot", json={"email": "an@example.com"})
    assert res.status_code == 202
    assert len(sent_links) == 1
    assert sent_links[0][0] == "an@example.com"

    token = parse_qs(urlparse(sent_links[0][1]).query)["token"][0]
    res = signed_in.post(
        f"{API}/auth/password/reset", json={"token": token, "password": "newpass123"}
    )
    assert res.status_code == 204
    assert sent_notices == ["an@example.com"]


def test_smtp_failure_revokes_token(signed_in, monkeypatch):
    enable_mock_smtp(monkeypatch)
    attempted: list[str] = []

    def fake_send(recipient: str, link: str) -> None:
        attempted.append(link)
        raise OSError("Simulated SMTP failure")

    monkeypatch.setattr(account, "send_reset_password_link", fake_send)

    res = signed_in.post(f"{API}/auth/password/forgot", json={"email": "an@example.com"})
    assert res.status_code == 202
    assert len(attempted) == 1

    with SessionLocal() as db:
        assert db.scalars(select(PasswordResetRow)).all() == []


def test_smtp_does_not_hold_database_write_lock(signed_in, monkeypatch):
    enable_mock_smtp(monkeypatch)
    writes: list[bool] = []

    def fake_send(recipient: str, link: str) -> None:
        with SessionLocal() as db:
            db.connection().exec_driver_sql("PRAGMA busy_timeout=1000")
            db.connection().exec_driver_sql(
                "UPDATE users SET name = name WHERE email = ?",
                ("an@example.com",),
            )
            db.commit()
            writes.append(True)

    monkeypatch.setattr(account, "send_reset_password_link", fake_send)

    res = signed_in.post(f"{API}/auth/password/forgot", json={"email": "an@example.com"})
    assert res.status_code == 202
    assert writes == [True]


def test_password_changed_notice_failure_does_not_fail_reset(signed_in, monkeypatch):
    enable_mock_smtp(monkeypatch)
    sent_links: list[tuple[str, str]] = []

    monkeypatch.setattr(
        account,
        "send_reset_password_link",
        lambda recipient, link: sent_links.append((recipient, link)),
    )

    def fail_notice(recipient: str) -> None:
        raise OSError("SMTP down on notice")

    monkeypatch.setattr(account, "send_password_changed_notice", fail_notice)

    res = signed_in.post(f"{API}/auth/password/forgot", json={"email": "an@example.com"})
    assert res.status_code == 202
    token = parse_qs(urlparse(sent_links[0][1]).query)["token"][0]

    res = signed_in.post(
        f"{API}/auth/password/reset", json={"token": token, "password": "newpass123"}
    )
    assert res.status_code == 204

    login = signed_in.post(
        f"{API}/auth/signin", json={"email": "an@example.com", "password": "newpass123"}
    )
    assert login.status_code == 200
