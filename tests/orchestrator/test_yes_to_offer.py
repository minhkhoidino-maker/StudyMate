"""A short "yes" accepts what the tutor just offered (CHT-01, CHT-08, 2026-11-29): the tutor asked
"Bạn muốn tôi gợi ý cách chia thời gian học cho từng chủ đề không?", the student said "có" and
got "Mình sẵn sàng giúp! Bạn muốn làm gì?" because "có" reached the router alone."""

import pytest

from src.ai.stub import StubClient
from src.db import SessionLocal
from src.models.schemas import Route, RouteDecision
from src.models.tables import MessageRow
from src.orchestrator.memory import accepted_offer, with_offer
from tests.orchestrator.test_teaching import _chat

OFFER = "Bạn muốn tôi gợi ý cách chia thời gian học cho từng chủ đề không?"
ANSWER = f"File này dạy OOP: lớp, đối tượng, phạm vi.\n\n{OFFER}"


@pytest.mark.parametrize("text", ["có", "Có nha", "ok", "ừ", "được luôn", "yes please"])
def test_a_short_yes_takes_the_tutors_last_question(text: str) -> None:
    history = [("user", "file này dạy gì"), ("assistant", ANSWER)]
    assert accepted_offer(text, history) == OFFER


@pytest.mark.parametrize(
    ("text", "last"),
    [
        ("có thể giải thích lại không", ANSWER),  # a new request, not only "yes"
        ("có", "File này dạy OOP."),  # nothing was asked
        ("ok", ""),
    ],
)
def test_other_messages_are_left_alone(text: str, last: str) -> None:
    assert accepted_offer(text, [("assistant", last)] if last else []) is None


def test_the_offer_is_written_next_to_the_yes() -> None:
    assert with_offer("Có!", OFFER, "vi") == f'Có (trả lời câu hỏi: "{OFFER}")'


def test_the_router_sees_what_the_student_said_yes_to(signed_in) -> None:
    seen: list[str] = []

    def router(system: str, user: str) -> RouteDecision:
        seen.append(user)
        return RouteDecision(route=Route.explain, confidence=0.9, decided_by="llm")

    StubClient.register(RouteDecision, router)
    first = _chat(signed_in, "file OOP này dạy gì")
    conv = first["conversation_id"]
    with SessionLocal() as db:  # the stub answers without a question: add the real one
        db.add(MessageRow(conversation_id=conv, role="assistant", text=ANSWER))
        db.commit()
    _chat(signed_in, "có", conversation_id=conv)
    assert 'có (trả lời câu hỏi: "' in seen[-1]
    messages = signed_in.get(f"/api/v1/conversations/{conv}/messages").json()
    assert [m["text"] for m in messages if m["role"] == "user"][-1] == "có"  # stored as typed
