from fastapi.testclient import TestClient

from src.core.config import get_settings
from src.main import app

GUEST = "/api/v1/auth/guest"


def test_guest_signs_in_without_credentials(client: TestClient) -> None:
    res = client.post(GUEST)
    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "Guest"
    assert body["email"].endswith("@guest.example.com")
    assert body["onboarding_done"] is True
    assert body["is_demo"] is False
    assert "password_hash" not in body
    assert client.get("/api/v1/auth/me").json()["id"] == body["id"]


def test_guest_gets_sample_courses(client: TestClient) -> None:
    client.post(GUEST)
    codes = {c["code"] for c in client.get("/api/v1/courses").json()}
    assert codes == {"CSC10014", "MTH00003", "CSC10002"}


def test_each_guest_is_a_separate_account(client: TestClient) -> None:
    first = client.post(GUEST).json()
    second = TestClient(app).post(GUEST).json()
    assert first["id"] != second["id"]
    assert first["email"] != second["email"]


def test_guest_can_write(client: TestClient) -> None:
    client.post(GUEST)
    res = client.patch("/api/v1/auth/me", json={"name": "Tester"})
    assert res.status_code == 200
    assert res.json()["name"] == "Tester"


def test_guest_sign_out_ends_session(client: TestClient) -> None:
    client.post(GUEST)
    assert client.post("/api/v1/auth/signout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_guest_can_be_disabled(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "GUEST_ENABLED", False)
    res = client.post(GUEST)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "GUEST_DISABLED"


def test_guest_sign_up_is_rate_limited(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "GUEST_PER_HOUR", 2)
    assert client.post(GUEST).status_code == 201
    assert TestClient(app).post(GUEST).status_code == 201
    res = TestClient(app).post(GUEST)
    assert res.status_code == 429
    assert res.json()["error"]["code"] == "RATE_LIMITED"
