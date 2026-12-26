"""Deployment configuration tests: multi-origin CORS/CSRF, cookie domain, Supabase Storage."""

from pathlib import Path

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
