from fastapi.testclient import TestClient

SIGNUP = {
    "name": "Binh",
    "email": "binh@example.com",
    "password": "secret123",
    "confirm_password": "secret123",
}


def test_signup_returns_user_without_password(client: TestClient) -> None:
    res = client.post("/api/v1/auth/signup", json=SIGNUP)
    assert res.status_code == 201
    assert "password_hash" not in res.json()
    assert client.get("/api/v1/auth/me").json()["email"] == "binh@example.com"


def test_signup_duplicate_email_is_rejected(client: TestClient) -> None:
    client.post("/api/v1/auth/signup", json=SIGNUP)
    res = client.post("/api/v1/auth/signup", json={**SIGNUP, "email": "BINH@example.com"})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "EMAIL_TAKEN"


def test_signup_password_mismatch_is_validation_error(client: TestClient) -> None:
    res = client.post("/api/v1/auth/signup", json={**SIGNUP, "confirm_password": "other123"})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_wrong_password_gives_generic_message(client: TestClient) -> None:
    client.post("/api/v1/auth/signup", json=SIGNUP)
    res = client.post(
        "/api/v1/auth/signin", json={"email": SIGNUP["email"], "password": "wrongpass"}
    )
    assert res.status_code == 401
    assert res.json()["error"]["message"] == "Email or password is incorrect"


def test_five_failures_lock_the_account(client: TestClient) -> None:
    client.post("/api/v1/auth/signup", json=SIGNUP)
    for _ in range(5):
        client.post("/api/v1/auth/signin", json={"email": SIGNUP["email"], "password": "bad"})
    res = client.post(
        "/api/v1/auth/signin", json={"email": SIGNUP["email"], "password": SIGNUP["password"]}
    )
    assert res.status_code == 423


def test_signout_invalidates_session(signed_in: TestClient) -> None:
    token = signed_in.cookies.get("sm_session")
    assert signed_in.post("/api/v1/auth/signout").status_code == 204
    signed_in.cookies.set("sm_session", token)
    assert signed_in.get("/api/v1/auth/me").status_code == 401


def test_private_route_needs_session(client: TestClient) -> None:
    assert client.get("/api/v1/courses").status_code == 401


def test_course_create_and_list(signed_in: TestClient) -> None:
    res = signed_in.post("/api/v1/courses", json={"code": "CSC10014", "name": "CT"})
    assert res.status_code == 201
    assert [c["code"] for c in signed_in.get("/api/v1/courses").json()] == ["CSC10014"]
