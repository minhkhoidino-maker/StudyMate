# FROZEN (security pass, lead's request 2026-11-28): change only with the lead's OK.
"""Cross-site request forgery: a state-changing request must come from FRONTEND_ORIGIN or from
the API's own origin (ACC-02, R7). Every unsafe method is checked, sign-in and sign-up too."""

import pytest
from fastapi.testclient import TestClient

from src.core.config import get_settings

API = "/api/v1"
EVIL = {"Origin": "http://evil.example"}


def _name(client: TestClient) -> str:
    return client.get(f"{API}/auth/me").json()["name"]


@pytest.mark.parametrize("method", ["post", "patch", "delete", "put"])
def test_foreign_origin_is_rejected_for_every_unsafe_method(signed_in: TestClient, method: str):
    """A page on another site cannot write with the student's cookie (R7)."""
    res = getattr(signed_in, method)(f"{API}/auth/me", headers=EVIL)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "CSRF_REJECTED"


def test_rejected_write_changes_nothing(signed_in: TestClient):
    res = signed_in.patch(f"{API}/auth/me", json={"name": "Hacked"}, headers=EVIL)
    assert res.status_code == 403
    assert _name(signed_in) == "An"


def test_foreign_origin_cannot_sign_in_or_sign_up(client: TestClient):
    """Login CSRF: the attacker must not be able to sign the victim in as the attacker."""
    body = {"email": "x@example.com", "password": "secret123"}
    assert client.post(f"{API}/auth/signin", json=body, headers=EVIL).status_code == 403
    signup = {"name": "Gu", "email": "gu@example.com", "password": "secret123",
              "confirm_password": "secret123"}  # fmt: skip
    assert client.post(f"{API}/auth/signup", json=signup, headers=EVIL).status_code == 403


def test_foreign_origin_cannot_upload(signed_in: TestClient):
    files = {"file": ("a.txt", b"hello world", "text/plain")}
    assert signed_in.post(f"{API}/files", files=files, headers=EVIL).status_code == 403


def test_foreign_referer_without_origin_is_rejected(signed_in: TestClient):
    res = signed_in.patch(
        f"{API}/auth/me", json={"name": "Hacked"}, headers={"Referer": "http://evil.example/page"}
    )
    assert res.status_code == 403
    assert _name(signed_in) == "An"


def test_null_origin_and_lookalike_origins_are_rejected(signed_in: TestClient):
    """Sandboxed iframes send Origin: null; a prefix match would accept localhost:5173.evil."""
    frontend = get_settings().FRONTEND_ORIGIN
    for origin in ("null", f"{frontend}.evil.example", f"{frontend}@evil.example"):
        res = signed_in.patch(f"{API}/auth/me", json={"name": "H"}, headers={"Origin": origin})
        assert res.status_code == 403, origin


def test_frontend_origin_is_allowed(signed_in: TestClient):
    origin = get_settings().FRONTEND_ORIGIN
    res = signed_in.patch(f"{API}/auth/me", json={"name": "Ok"}, headers={"Origin": origin})
    assert res.status_code == 200
    ref = {"Referer": origin + "/settings"}
    assert signed_in.patch(f"{API}/auth/me", json={"name": "Ok2"}, headers=ref).status_code == 200


def test_own_origin_is_allowed(signed_in: TestClient):
    """The dev server may be opened as 127.0.0.1 instead of localhost: same host = same site."""
    res = signed_in.patch(
        f"{API}/auth/me", json={"name": "Ok"}, headers={"Origin": "http://testserver"}
    )
    assert res.status_code == 200


def test_safe_methods_are_not_checked(signed_in: TestClient):
    assert signed_in.get(f"{API}/auth/me", headers=EVIL).status_code == 200


def test_browser_marked_cross_site_without_origin_is_rejected(signed_in: TestClient):
    res = signed_in.patch(
        f"{API}/auth/me", json={"name": "H"}, headers={"Sec-Fetch-Site": "cross-site"}
    )
    assert res.status_code == 403
    same = signed_in.patch(
        f"{API}/auth/me", json={"name": "Ok"}, headers={"Sec-Fetch-Site": "same-origin"}
    )
    assert same.status_code == 200


def test_no_origin_is_accepted_outside_production(signed_in: TestClient):
    """curl, scripts and the test client send no Origin."""
    assert signed_in.patch(f"{API}/auth/me", json={"name": "Ok"}).status_code == 200


def test_production_requires_origin_when_a_cookie_is_sent(signed_in: TestClient, monkeypatch):
    """A browser always sends Origin on an unsafe request; a cookie without it is not a browser."""
    monkeypatch.setattr(get_settings(), "APP_ENV", "prod")
    res = signed_in.patch(f"{API}/auth/me", json={"name": "H"})
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "CSRF_REJECTED"
    origin = {"Origin": get_settings().FRONTEND_ORIGIN}
    assert signed_in.patch(f"{API}/auth/me", json={"name": "Ok"}, headers=origin).status_code == 200


def test_production_without_cookie_and_origin_is_not_blocked(client: TestClient, monkeypatch):
    """Nothing to forge without a cookie (health checks, API clients)."""
    monkeypatch.setattr(get_settings(), "APP_ENV", "prod")
    body = {"email": "nobody@example.com", "password": "secret123"}
    assert client.post(f"{API}/auth/signin", json=body).status_code == 401


def test_cors_does_not_allow_foreign_origins(client: TestClient):
    res = client.options(
        f"{API}/auth/me",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "PATCH"},
    )
    assert "access-control-allow-origin" not in res.headers
    ok = client.options(
        f"{API}/auth/me",
        headers={
            "Origin": get_settings().FRONTEND_ORIGIN,
            "Access-Control-Request-Method": "PATCH",
        },
    )
    assert ok.headers["access-control-allow-origin"] == get_settings().FRONTEND_ORIGIN
    assert ok.headers["access-control-allow-credentials"] == "true"
