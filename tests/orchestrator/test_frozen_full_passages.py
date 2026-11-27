# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""The AI gets the whole passage of the best hits, not only the chip snippet (CHT-01, BUG-02).

Lead's decision (2026-11-27): the top 3 hits go to the model in full; the others keep the
300-character snippet.
"""

import pytest
from fastapi.testclient import TestClient

from src.ai.stub import StubClient

API = "/api/v1"
# 92 characters without "base" or "case", four times: the fact below starts after character 300
FILLER = (
    "Recursion splits a problem into smaller copies of itself and solves each copy the same way. "
    * 4
)
WORDS = ("alpha", "bravo", "charlie", "delta")


class RecordingLLM(StubClient):
    """The offline stub that keeps every free-text prompt it was given."""

    prompts: list[str] = []

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        if not json_mode:
            RecordingLLM.prompts.append(user)
        return super()._raw_text(system, user, json_mode)


@pytest.fixture
def recorder(monkeypatch):
    RecordingLLM.prompts = []
    monkeypatch.setattr("src.chat.service.get_llm", lambda user_key=None: RecordingLLM())
    return RecordingLLM.prompts


def _upload(client: TestClient, name: str, text: str) -> None:
    res = client.post(f"{API}/files", files={"file": (name, text.encode(), "text/plain")})
    assert res.status_code == 202
    assert client.get(f"{API}/files/{res.json()['id']}").json()["status"] == "ready"


@pytest.mark.xfail(strict=True, reason="BUG-02")
def test_a_fact_after_the_snippet_reaches_the_model(signed_in: TestClient, recorder):
    """The matched sentence after character 300 of a passage is in the prompt (CHT-01, BUG-02)."""
    _upload(signed_in, "notes.txt", FILLER + "The base case is n equals zero, so it stops.")
    res = signed_in.post(f"{API}/chat", json={"text": "In my notes, what is the base case?"})
    assert res.status_code == 200
    assert res.json()["sources"], "the file should be cited"
    assert any("<source" in p and "n equals zero" in p for p in recorder)


@pytest.mark.xfail(strict=True, reason="BUG-02")
def test_only_the_top_three_hits_are_sent_in_full(signed_in: TestClient, recorder):
    """Four matching passages: three in full, the fourth as its snippet (CHT-01, BUG-02)."""
    for word in WORDS:
        _upload(signed_in, f"{word}.txt", FILLER + f"The base case number {word} ends it.")
    res = signed_in.post(f"{API}/chat", json={"text": "In my notes, what is the base case?"})
    assert len(res.json()["sources"]) == 4
    prompt = next(p for p in recorder if "<source" in p)
    assert prompt.count("<source") == 4
    assert sum(f"number {word} ends" in prompt for word in WORDS) == 3


def test_source_chips_keep_the_short_snippet(signed_in: TestClient, recorder):
    """Chips still carry the 300-character snippet for the viewer highlight (CHT-03)."""
    _upload(signed_in, "notes.txt", FILLER + "The base case is n equals zero, so it stops.")
    res = signed_in.post(f"{API}/chat", json={"text": "In my notes, what is the base case?"})
    assert all(len(s["snippet"]) <= 300 for s in res.json()["sources"])
