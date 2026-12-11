# FROZEN (security pass, lead's request 2026-11-28): change only with the lead's OK.
"""Security headers, sign-in rate limits and secrets that must never leave the server (R7)."""

from fastapi.testclient import TestClient

from src.core.config import get_settings

API = "/api/v1"


def test_security_headers_on_api_responses(client: TestClient):
    h = client.get(f"{API}/health").headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "SAMEORIGIN"  # the PDF viewer frames /files/{id}/download
    assert h["referrer-policy"] == "same-origin"
    assert "frame-ancestors 'self'" in h["content-security-policy"]
    assert "default-src 'none'" in h["content-security-policy"]
    assert "geolocation=()" in h["permissions-policy"]


def test_security_headers_also_on_errors(client: TestClient):
    for res in (
        client.get(f"{API}/auth/me"),
        client.post(f"{API}/auth/signin", json={}, headers={"Origin": "http://evil.example"}),
    ):
        assert res.status_code in (401, 403)
        assert res.headers["x-content-type-options"] == "nosniff"
        assert res.headers["x-frame-options"] == "SAMEORIGIN"


def test_authenticated_responses_are_not_cached(signed_in: TestClient):
    assert "no-store" in signed_in.get(f"{API}/auth/me").headers["cache-control"]


def test_hsts_only_over_https_or_in_production(client: TestClient, monkeypatch):
    assert "strict-transport-security" not in client.get(f"{API}/health").headers
    https = client.get(f"{API}/health", headers={"X-Forwarded-Proto": "https"})
    assert "max-age=" in https.headers["strict-transport-security"]
    monkeypatch.setattr(get_settings(), "APP_ENV", "prod")
    assert "strict-transport-security" in client.get(f"{API}/health").headers


def test_downloads_are_not_sniffed_and_may_be_framed_by_the_app(signed_in: TestClient):
    files = {"file": ("note.txt", b"hello world", "text/plain")}
    file_id = signed_in.post(f"{API}/files", files=files).json()["id"]
    res = signed_in.get(f"{API}/files/{file_id}/download")
    assert res.status_code == 200
    assert res.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'self'" in res.headers["content-security-policy"]
    assert "default-src 'none'" not in res.headers["content-security-policy"]


# --- rate limits ---


def test_sign_in_is_limited_per_address(client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "AUTH_PER_MINUTE", 3)
    body = {"email": "nobody@example.com", "password": "secret123"}
    codes = [client.post(f"{API}/auth/signin", json=body).status_code for _ in range(5)]
    assert codes == [401, 401, 401, 429, 429]
    assert client.post(f"{API}/auth/signin", json=body).json()["error"]["code"] == "RATE_LIMITED"


def test_forgot_password_and_sign_up_are_limited_per_address(client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "AUTH_PER_MINUTE", 2)
    forgot = {"email": "nobody@example.com"}
    codes = [client.post(f"{API}/auth/password/forgot", json=forgot).status_code for _ in range(3)]
    assert codes == [202, 202, 429]
    bad = {"name": "x"}  # fails validation, but must still count: it is the request that is limited
    codes = [client.post(f"{API}/auth/signup", json=bad).status_code for _ in range(3)]
    assert codes[-1] == 429


# --- secrets ---


def test_server_secrets_never_appear_in_responses(client: TestClient, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "HARD_LLM_API_KEY", "sk-hard-SECRET-1234567890")
    monkeypatch.setattr(settings, "SECRET_KEY", "super-secret-signing-key")
    texts = [
        client.get(f"{API}/health").text,
        client.get(f"{API}/auth/me").text,
        client.get(f"{API}/nonexistent").text,
        client.post(f"{API}/auth/signin", json={"email": "bad"}).text,
    ]
    for text in texts:
        assert "SECRET" not in text and "super-secret" not in text


def test_the_students_own_key_is_never_returned(signed_in: TestClient):
    res = signed_in.get(f"{API}/settings/ai-key")
    assert res.status_code == 200 and res.json() is None
    assert "api_key" not in res.text and "encrypted" not in res.text
