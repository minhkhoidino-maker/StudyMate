# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""Thumbs up/down on an answer (CHT-09; BUG-18)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.db import SessionLocal
from src.models.tables import FeedbackRow

API = "/api/v1"


def _message_id(client: TestClient) -> int:
    return client.post(f"{API}/chat", json={"text": "hôm nay thứ mấy"}).json()["message_id"]


def test_feedback_is_one_row_per_message(signed_in: TestClient):
    """A second rating replaces the first (CHT-09)."""
    mid = _message_id(signed_in)
    url = f"{API}/messages/{mid}/feedback"
    assert signed_in.post(url, json={"message_id": mid, "rating": 1}).status_code == 204
    down = {"message_id": mid, "rating": -1, "reason": "unclear"}
    assert signed_in.post(url, json=down).status_code == 204
    with SessionLocal() as db:
        rows = db.scalars(select(FeedbackRow)).all()
    assert [(r.rating, r.reason) for r in rows] == [(-1, "unclear")]


@pytest.mark.xfail(strict=True, reason="BUG-18")
def test_body_id_must_match_the_path(signed_in: TestClient):
    """A body naming another message is a validation error, not "not found" (BUG-18)."""
    mid = _message_id(signed_in)
    res = signed_in.post(f"{API}/messages/{mid}/feedback", json={"message_id": 999, "rating": 1})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_rating_zero_is_refused(signed_in: TestClient):
    """Only -1 and 1 (CHT-09)."""
    mid = _message_id(signed_in)
    res = signed_in.post(f"{API}/messages/{mid}/feedback", json={"message_id": mid, "rating": 0})
    assert res.status_code == 422


def test_unknown_message_is_not_found(signed_in: TestClient):
    """A message that does not exist (or is someone else's) is 404 (CHT-09)."""
    res = signed_in.post(f"{API}/messages/999/feedback", json={"message_id": 999, "rating": 1})
    assert res.status_code == 404
