"""POST /chat/stream (CHT-01, ADR 0014): steps, answer pieces, replace and done."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai.fallback import FallbackClient
from src.ai.llm import LLMClient, LLMError
from src.ai.openai_compat import OpenAICompatClient
from src.chat import service, stream
from src.db import SessionLocal
from src.models.schemas import ChatSend, Response, Route
from src.models.tables import MessageRow

API = "/api/v1"


def _events(raw: str) -> list[dict]:
    return [json.loads(line[5:]) for line in raw.splitlines() if line.startswith("data:")]


def test_stream_sends_steps_pieces_and_the_stored_answer(signed_in: TestClient) -> None:
    res = signed_in.post(f"{API}/chat/stream", json={"text": "giải thích đệ quy là gì"})
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    events = _events(res.text)
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "status" and events[0]["step"] == "understanding"
    assert kinds[-1] == "done"
    done = events[-1]["response"]
    pieces = "".join(e["text"] for e in events if e["kind"] == "delta")
    assert events[1] == {"kind": "status", "step": "writing", "text": ""}
    assert kinds.count("delta") > 3  # the stub answer arrives word by word
    assert "replace" not in kinds and pieces.strip() == done["text"].strip()
    with SessionLocal() as db:
        stored = db.scalar(select(MessageRow).where(MessageRow.role == "assistant"))
    assert stored.text == done["text"]
    assert done["conversation_id"] and done["message_id"] == stored.id


def test_someone_elses_conversation_fails_before_the_stream(signed_in: TestClient) -> None:
    res = signed_in.post(f"{API}/chat/stream", json={"text": "hi", "conversation_id": 999})
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "NOT_FOUND"


def test_a_rewritten_answer_is_sent_as_replace(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_send(db, user, body, progress=None, on_text=None) -> Response:
        on_text("")
        on_text("first ")
        on_text("draft")
        return Response(route=Route.explain, text="the rewritten answer")

    monkeypatch.setattr(service, "send_message", fake_send)
    with SessionLocal() as db:
        from src.models.tables import UserRow

        user = UserRow(name="A", email="a@example.com", password_hash="x")
        db.add(user)
        db.commit()
        user_id = user.id
    events = _events("".join(stream.stream_message(user_id, ChatSend(text="x"))))
    assert [e["kind"] for e in events] == ["status", "delta", "delta", "replace", "done"]
    assert events[0]["step"] == "writing"
    assert events[3]["text"] == "the rewritten answer"


def test_an_error_is_an_event(monkeypatch: pytest.MonkeyPatch) -> None:
    events = _events("".join(stream.stream_message(424242, ChatSend(text="x"))))
    assert events == [{"kind": "error", "text": "Please sign in", "code": "UNAUTHORIZED"}]


class _Streamer(LLMClient):
    def __init__(self, name: str, pieces: list[str], fail_after: int | None = None) -> None:
        super().__init__()
        self.name, self.pieces, self.fail_after = name, pieces, fail_after

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        return "".join(self.pieces)

    def _raw_stream(self, system: str, user: str):
        for i, piece in enumerate(self.pieces):
            if self.fail_after is not None and i == self.fail_after:
                raise LLMError("LLM_UNAVAILABLE", "dropped")
            yield piece


def test_fallback_streams_from_the_next_provider_before_the_first_piece() -> None:
    FallbackClient.reset()
    llm = FallbackClient(
        [], first=[_Streamer("groq", ["x"], fail_after=0), _Streamer("gemini", ["a", "b"])]
    )
    got: list[str] = []
    llm.on_text = got.append
    assert llm.generate_text("sys", "q") == "ab"
    assert got == ["", "a", "b"]
    assert llm.answered_by == "gemini"
    assert llm.on_text is None  # only the first answer of a request streams


def test_fallback_does_not_switch_in_the_middle_of_an_answer() -> None:
    FallbackClient.reset()
    llm = FallbackClient(
        [], first=[_Streamer("groq", ["a", "b"], fail_after=1), _Streamer("gemini", ["c"])]
    )
    llm.on_text = lambda piece: None
    with pytest.raises(LLMError):
        llm.generate_text("sys", "q")


class _Lines:
    def __init__(self, lines: list[str]) -> None:
        self.lines = lines

    def iter_lines(self):
        yield from self.lines


def test_openai_events_give_pieces_and_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    client = OpenAICompatClient.__new__(OpenAICompatClient)
    LLMClient.__init__(client)
    lines = [
        'data: {"choices":[{"delta":{"content":"Xin "}}]}',
        "",
        ": keep-alive",
        'data: {"choices":[{"delta":{"content":"chào"}}]}',
        'data: {"choices":[],"usage":{"prompt_tokens":12,"completion_tokens":3}}',
        "data: [DONE]",
    ]
    assert list(client._events(_Lines(lines))) == ["Xin ", "chào"]
    assert (client.tokens_in, client.tokens_out) == (12, 3)
