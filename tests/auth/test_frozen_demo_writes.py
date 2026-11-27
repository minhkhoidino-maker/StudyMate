# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""What the read-only demo account may still write (ACC-08; BUG-11). Lead's decision
(2026-11-27): chat (including a plan preview made by the chat), exam attempts, the shop
(buy and equip) and marking notifications read; every other non-GET request is 403."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.db import SessionLocal
from src.models.tables import StudyPlanRow, UserRow, WalletRow

API = "/api/v1"


@pytest.fixture
def demo(signed_in: TestClient) -> TestClient:
    course = signed_in.post(f"{API}/courses", json={"code": "CSC1", "name": "Algo"}).json()
    deadline = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    task = {"course_id": course["id"], "title": "Lab 3", "type": "lab", "deadline": deadline}
    assert signed_in.post(f"{API}/tasks", json=task).status_code == 201
    with SessionLocal() as db:
        user = db.scalar(select(UserRow))
        user.is_demo = True
        db.add(WalletRow(user_id=user.id, coins=100, equipped=[]))
        db.commit()
    return signed_in


def test_demo_gets_a_plan_preview_from_the_chat(demo: TestClient):
    """The chat may write the preview plan the card needs (CHT-02, ACC-08)."""
    res = demo.post(f"{API}/chat", json={"text": "plan my study week"})
    assert res.json()["action"]["type"] == "plan_preview"
    with SessionLocal() as db:
        assert [p.accepted for p in db.scalars(select(StudyPlanRow))] == [False]


def test_demo_can_buy_and_equip(demo: TestClient):
    """The shop works for the demo (PRG-07, PRG-08, ACC-08)."""
    bought = demo.post(f"{API}/progress/shop/buy", json={"item_id": "glasses"})
    assert bought.status_code == 200
    worn = demo.put(f"{API}/progress/wallet/equipped", json={"equipped": ["glasses"]})
    assert worn.status_code == 200
    assert worn.json()["equipped"] == ["glasses"]


def test_demo_can_mark_notifications_read(demo: TestClient):
    """NTF-03 for the demo."""
    assert demo.post(f"{API}/notifications/read-all").status_code == 204


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("post", "/courses", {"code": "X1", "name": "Other"}),
        ("post", "/plans/generate", None),
        ("patch", "/auth/me", {"name": "Someone"}),
        ("patch", "/settings/notification-preferences", {"deadline_alert": False}),
    ],
)
def test_demo_other_writes_are_refused(demo: TestClient, method: str, path: str, body):
    """Everything else stays read-only (ACC-08)."""
    res = getattr(demo, method)(f"{API}{path}", json=body)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "DEMO_READ_ONLY"
