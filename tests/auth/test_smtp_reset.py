from urllib.parse import parse_qs, urlparse

from sqlalchemy import select

from src.auth import account
from src.core.config import get_settings
from src.db import SessionLocal
from src.models.tables import PasswordResetRow

API = "/api/v1"


def enable_mock_smtp(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "SMTP_USER", "test@example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "fake-test-password")


def test_smtp_reset_success(signed_in, monkeypatch):
    enable_mock_smtp(monkeypatch)
    sent = []

    def fake_send(recipient, link):
        sent.append((recipient, link))

    monkeypatch.setattr(account, "send_reset_password_link", fake_send)

    res = signed_in.post(
        f"{API}/auth/password/forgot",
        json={"email": "an@example.com"},
    )

    assert res.status_code == 202
    assert len(sent) == 1
    assert sent[0][0] == "an@example.com"

    token = parse_qs(urlparse(sent[0][1]).query)["token"][0]

    res = signed_in.post(
        f"{API}/auth/password/reset",
        json={"token": token, "password": "newpass123"},
    )

    assert res.status_code == 204


def test_smtp_failure_revokes_token(signed_in, monkeypatch):
    enable_mock_smtp(monkeypatch)
    attempted = []

    def fake_send(recipient, link):
        attempted.append(link)
        raise OSError("Simulated SMTP failure")

    monkeypatch.setattr(account, "send_reset_password_link", fake_send)

    res = signed_in.post(
        f"{API}/auth/password/forgot",
        json={"email": "an@example.com"},
    )

    assert res.status_code == 202
    assert len(attempted) == 1

    with SessionLocal() as db:
        assert db.scalars(select(PasswordResetRow)).all() == []


def test_smtp_does_not_hold_database_write_lock(signed_in, monkeypatch):
    enable_mock_smtp(monkeypatch)
    writes = []

    def fake_send(recipient, link):
        with SessionLocal() as db:
            db.connection().exec_driver_sql("PRAGMA busy_timeout=1000")

            db.connection().exec_driver_sql(
                "UPDATE users SET name = name WHERE email = ?",
                ("an@example.com",),
            )

            db.commit()
            writes.append(True)

    monkeypatch.setattr(account, "send_reset_password_link", fake_send)

    res = signed_in.post(
        f"{API}/auth/password/forgot",
        json={"email": "an@example.com"},
    )

    assert res.status_code == 202
    assert writes == [True]
