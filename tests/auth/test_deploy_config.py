"""Deployment configuration tests: multi-origin CORS/CSRF, cookie domain, Supabase Storage."""

from pathlib import Path

import pytest
from starlette.requests import Request

from src.auth.router import _cookie_flags
from src.books import files as file_store
from src.core.config import get_settings
from src.core.http_security import origin_allowed


def _fake_request(host: str, scheme: str = "https") -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "scheme": scheme,
        "server": (host, 443 if scheme == "https" else 80),
        "path": "/api/v1/auth/signin",
        "headers": [(b"host", host.encode())],
    }
    return Request(scope)


def test_comma_separated_frontend_origins(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(
        settings,
        "FRONTEND_ORIGIN",
        "https://studymatee.id.vn, https://www.studymatee.id.vn/",
    )
    assert settings.frontend_origins == [
        "https://studymatee.id.vn",
        "https://www.studymatee.id.vn",
    ]
    assert settings.primary_frontend_origin == "https://studymatee.id.vn"
    assert origin_allowed("https://studymatee.id.vn", "api.studymatee.id.vn")
    assert origin_allowed("https://www.studymatee.id.vn", "api.studymatee.id.vn")
    assert not origin_allowed("https://evil.id.vn", "api.studymatee.id.vn")


def test_cookie_domain_applied_only_for_matching_host(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "COOKIE_DOMAIN", ".studymatee.id.vn")

    matched = _cookie_flags(_fake_request("api.studymatee.id.vn"))
    assert matched["domain"] == ".studymatee.id.vn"

    unmatched = _cookie_flags(_fake_request("studymate-api.onrender.com"))
    assert "domain" not in unmatched


def test_supabase_storage_write_restore_delete(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "svc-key")
    monkeypatch.setattr(settings, "SUPABASE_STORAGE_BUCKET", "uploads")

    remote: dict[str, bytes] = {}

    class _Resp:
        def __init__(self, status_code: int, content: bytes = b""):
            self.status_code = status_code
            self.content = content
            self.text = ""

    def fake_post(url, content, headers, timeout):
        key = url.split("/object/uploads/", 1)[1]
        remote[key] = content
        return _Resp(200)

    def fake_get(url, headers, timeout):
        key = url.split("/object/uploads/", 1)[1]
        return _Resp(200, remote[key]) if key in remote else _Resp(404)

    def fake_request(method, url, json, headers, timeout):
        for prefix in json.get("prefixes", []):
            remote.pop(prefix, None)
        return _Resp(200)

    monkeypatch.setattr(file_store.httpx, "post", fake_post)
    monkeypatch.setattr(file_store.httpx, "get", fake_get)
    monkeypatch.setattr(file_store.httpx, "request", fake_request)

    saved = file_store.write_bytes(7, "txt", b"hello cloud")
    assert saved.is_file()
    assert len(remote) == 1

    # Simulate ephemeral disk wipe (e.g. Render Free restart)
    saved.unlink()
    assert not saved.exists()

    restored = file_store.ensure_local(str(saved))
    assert restored == Path(saved)
    assert restored.read_bytes() == b"hello cloud"

    file_store.unlink_all([saved])
    assert not saved.exists()
    assert remote == {}


def test_https_email_transports_bypass_blocked_smtp(signed_in, monkeypatch):
    from src.auth import mailer

    settings = get_settings()
    calls: list[tuple[str, dict, dict]] = []

    class _Resp:
        def __init__(self, status_code: int = 200, body: dict | None = None):
            self.status_code = status_code
            self._body = body or {"ok": True}

        def json(self):
            return self._body

    def fake_post(url, *, headers=None, json=None, timeout=15.0, follow_redirects=False):
        calls.append((url, headers or {}, json or {}))
        return _Resp(200)

    monkeypatch.setattr(mailer.httpx, "post", fake_post)

    # 1. Brevo HTTPS API
    monkeypatch.setattr(settings, "BREVO_API_KEY", "xkeysib-test-123")
    monkeypatch.setattr(settings, "SMTP_FROM", "StudyMate <team@gmail.com>")
    res = signed_in.post("/api/v1/auth/password/forgot", json={"email": "an@example.com"})
    assert res.status_code == 202
    assert len(calls) == 1
    assert calls[0][0] == "https://api.brevo.com/v3/smtp/email"
    assert calls[0][2]["sender"] == {"name": "StudyMate", "email": "team@gmail.com"}
    assert calls[0][2]["to"] == [{"email": "an@example.com"}]

    # 2. Resend HTTPS API takes precedence when set
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_test_123")
    mailer.send_reset_password_link("an@example.com", "https://studymatee.id.vn/reset-password?token=abc")
    assert calls[-1][0] == "https://api.resend.com/emails"
    assert calls[-1][1]["Authorization"] == "Bearer re_test_123"

    # 3. HTTPS Mail Webhook (e.g. Google Apps Script on existing Gmail)
    monkeypatch.setattr(settings, "RESEND_API_KEY", "")
    monkeypatch.setattr(settings, "BREVO_API_KEY", "")
    monkeypatch.setattr(settings, "MAIL_WEBHOOK_URL", "https://script.google.com/macros/s/abc/exec")
    monkeypatch.setattr(settings, "MAIL_WEBHOOK_SECRET", "hook-secret")
    mailer.send_reset_password_link("an@example.com", "https://studymatee.id.vn/reset-password?token=xyz")
    assert calls[-1][0] == "https://script.google.com/macros/s/abc/exec"
    assert calls[-1][2]["secret"] == "hook-secret"
    assert calls[-1][2]["to"] == "an@example.com"


def test_team_anthropic_key_and_personal_key_override(monkeypatch):
    from src.ai.llm import get_llm, hard_key

    settings = get_settings()
    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic,gemini")
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-team-shared-claude")
    assert hard_key() == "sk-ant-team-shared-claude"

    # Without personal key: team's Anthropic key answers by default
    default_client = get_llm()
    assert default_client.clients[0].name == "anthropic"

    # With personal key: student's key takes first priority, team's key stays as fallback
    client = get_llm(user_key=("groq", "gsk_student_personal_key", "openai/gpt-oss-120b", 42))
    assert client.clients[0].name == "user42-groq"
    assert client.clients[1].name == "anthropic"


@pytest.mark.parametrize(
    ("url", "secret"),
    [("https://hook.example/exec", ""), ("http://hook.example/exec", "hook-secret")],
)
def test_webhook_needs_https_and_its_own_secret(monkeypatch, url, secret):
    """SECRET_KEY encrypts the students' AI keys: it is never sent to the mail webhook."""
    from src.auth import mailer

    settings = get_settings()
    monkeypatch.setattr(settings, "SECRET_KEY", "server-key-that-must-stay-here")
    monkeypatch.setattr(settings, "MAIL_WEBHOOK_URL", url)
    monkeypatch.setattr(settings, "MAIL_WEBHOOK_SECRET", secret)
    calls = []
    monkeypatch.setattr(mailer.httpx, "post", lambda *a, **k: calls.append((a, k)))
    assert not mailer.mail_configured()
    with pytest.raises(RuntimeError):
        mailer.send_reset_password_link("an@example.com", "https://studymatee.id.vn/x")
    assert calls == []


def test_failed_mail_says_why_without_private_text(signed_in, monkeypatch, caplog):
    from src.auth import mailer

    class _Refused:
        status_code = 403
        text = "you may only send to an@example.com"

    monkeypatch.setattr(get_settings(), "RESEND_API_KEY", "re_test_123")
    monkeypatch.setattr(mailer.httpx, "post", lambda *a, **k: _Refused())
    res = signed_in.post("/api/v1/auth/password/forgot", json={"email": "an@example.com"})
    assert res.status_code == 202  # the answer never tells whether the account exists
    assert "Resend API failed (403)" in caplog.text
    assert "an@example.com" not in caplog.text and "re_test_123" not in caplog.text
