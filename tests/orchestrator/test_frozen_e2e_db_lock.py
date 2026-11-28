"""E2E-06: the chat must not hold the SQLite write lock while it waits for the AI."""

import time

import pytest
from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.db import SessionLocal
from src.models.tables import SafetyEventRow

API = "/api/v1"


def test_a_write_during_a_slow_llm_call_does_not_fail(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcome: dict[str, object] = {}

    def slow(self, system: str, user: str, json_mode: bool) -> str:
        started = time.perf_counter()
        try:
            with SessionLocal() as other:  # another request, while the AI is "thinking"
                other.add(SafetyEventRow(user_id=None, kind="off_topic", detail="parallel"))
                other.commit()
            outcome["ok"] = True
        except Exception as exc:  # database is locked
            outcome["ok"] = repr(exc)
        outcome["waited"] = time.perf_counter() - started
        return "Đệ quy là hàm tự gọi lại chính nó. Bạn thử viết một ví dụ nhé?"

    monkeypatch.setattr(StubClient, "_raw_text", slow)
    res = signed_in.post(f"{API}/chat", json={"text": "Giải thích đệ quy là gì?"})
    assert res.status_code == 200, res.text
    assert outcome["ok"] is True, outcome
    assert outcome["waited"] < 2, outcome  # no waiting on the chat's lock
