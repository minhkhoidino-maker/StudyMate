import io
import logging
import re
import zipfile
from datetime import UTC, datetime, timedelta

API = "/api/v1"
SIGNUP = {
    "name": "An",
    "email": "an@example.com",
    "password": "secret123",
    "confirm_password": "secret123",
}


def test_forgot_password_unknown_email(client):
    client.post(f"{API}/auth/signup", json=SIGNUP)
    client.post(f"{API}/auth/signout", json={})
    res = client.post(f"{API}/auth/password/forgot", json={"email": "unknown@example.com"})
    assert res.status_code == 202
    res_known = client.post(f"{API}/auth/password/forgot", json={"email": "an@example.com"})
    assert res.json() == res_known.json()


def test_password_reset_flow(signed_in, caplog):
    client = signed_in
    client.post(f"{API}/auth/signout", json={})
    caplog.clear()
    caplog.at_level(logging.WARNING, logger="studymate.mail")
    res = client.post(f"{API}/auth/password/forgot", json={"email": "an@example.com"})
    assert res.status_code == 202
    token = re.search(r"token=([\w-]+)", caplog.text).group(1)
    res = client.post(f"{API}/auth/password/reset", json={"token": token, "password": "newpass123"})
    assert res.status_code == 204
    res = client.post(
        f"{API}/auth/signin", json={"email": "an@example.com", "password": "newpass123"}
    )
    assert res.status_code == 200
    res = client.post(
        f"{API}/auth/password/reset", json={"token": token, "password": "anotherpass123"}
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_TOKEN"


def test_password_reset_invalid_token(client):
    client.post(f"{API}/auth/signup", json=SIGNUP)
    client.post(f"{API}/auth/signout", json={})
    res = client.post(
        f"{API}/auth/password/reset", json={"token": "x" * 20, "password": "newpass123"}
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_TOKEN"


def test_email_change(signed_in):
    client = signed_in
    res = client.post(
        f"{API}/auth/email", json={"new_email": "new@example.com", "password": "wrong"}
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "WRONG_PASSWORD"
    res = client.post(
        f"{API}/auth/email", json={"new_email": "new@example.com", "password": "secret123"}
    )
    assert res.status_code == 200
    assert res.json()["email"] == "new@example.com"


def test_export(signed_in):
    client = signed_in
    client.post(f"{API}/courses", json={"code": "OOP", "name": "Objects"})
    res = client.get(f"{API}/account/export")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(res.content)) as zipf:
        assert "data.json" in zipf.namelist()
        with zipf.open("data.json") as f:
            data = f.read().decode()
            assert "OOP" in data


def test_delete_account(signed_in):
    client = signed_in
    res = client.post(f"{API}/account/delete", json={"confirm": "nope"})
    assert res.status_code == 422
    res = client.post(f"{API}/account/delete", json={"confirm": "DELETE"})
    assert res.status_code == 204
    assert client.get(f"{API}/auth/me").status_code == 401
    login = {"email": SIGNUP["email"], "password": SIGNUP["password"]}
    assert client.post(f"{API}/auth/signin", json=login).status_code == 401


def test_demo_not_seeded(client):
    res = client.post(f"{API}/auth/demo")
    assert res.status_code == 404
    assert "seed" not in res.json()["error"]["message"]  # no developer command for visitors


def test_notifications(signed_in):
    client = signed_in
    client.post(f"{API}/courses", json={"code": "OOP", "name": "Objects"})
    cid = client.get(f"{API}/courses").json()[0]["id"]
    deadline = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    client.post(
        f"{API}/tasks",
        json={
            "course_id": cid,
            "title": "Lab 1",
            "type": "lab",
            "deadline": deadline,
            "est_hours": 2,
        },
    )
    res1 = client.get(f"{API}/notifications")
    res2 = client.get(f"{API}/notifications")
    assert res1.json() == res2.json()
    assert any(item["type"] == "deadline_alert" for item in res1.json())
    client.post(f"{API}/notifications/read-all")
    res3 = client.get(f"{API}/notifications")
    assert all(item["read"] for item in res3.json())


def test_study_preferences(signed_in):
    client = signed_in
    res = client.get(f"{API}/settings/study-preferences")
    assert res.status_code == 200
    assert res.json()["class_buffer_hours"] == 2.0
    assert len(res.json()["daily_rest_intervals"]) == 2

    # Update with custom buffer and rest intervals
    res = client.patch(
        f"{API}/settings/study-preferences",
        json={
            "class_buffer_hours": 1.5,
            "daily_rest_intervals": [
                {"start": "12:00:00", "end": "13:30:00"}
            ],
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["class_buffer_hours"] == 1.5
    assert len(data["daily_rest_intervals"]) == 1
    assert data["daily_rest_intervals"][0]["start"] == "12:00:00"
    assert data["daily_rest_intervals"][0]["end"] == "13:30:00"

    # Reject invalid rest interval where end <= start
    res = client.patch(
        f"{API}/settings/study-preferences",
        json={
            "daily_rest_intervals": [
                {"start": "13:00:00", "end": "12:00:00"}
            ],
        },
    )
    assert res.status_code == 422


def test_notification_preferences(signed_in):
    client = signed_in
    res = client.patch(
        f"{API}/settings/notification-preferences", json={"reminder_lead_minutes": 30}
    )
    assert res.status_code == 200
    assert res.json()["reminder_lead_minutes"] == 30
    res = client.patch(
        f"{API}/settings/notification-preferences", json={"reminder_lead_minutes": 2}
    )
    assert res.status_code == 422


def test_chat_history_off(signed_in):
    client = signed_in
    res = client.patch(f"{API}/auth/me", json={"save_chat_history": False})
    assert res.status_code == 200
    res = client.post(f"{API}/chat", json={"text": "hello"})
    assert res.status_code == 200
    assert res.json()["message_id"] is None
    conv_id = res.json()["conversation_id"]
    res = client.get(f"{API}/conversations/{conv_id}/messages")
    assert res.status_code == 200
    assert res.json() == []
