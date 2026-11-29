"""A pressed lesson chip is never declined by the LLM router (CHT-18, 2026-11-29 Claude test,
F4): "Cần đáp án ngay" reads like a cheating request, and the free router declined it in one run
of two, so the student who chose an option StudyMate itself offered got "out of my scope"."""

from src.ai.stub import StubClient
from src.models.schemas import Route, RouteDecision, SolvePlan
from tests.orchestrator.test_teaching import _chat, _solve_fixture

ANSWER_NOW = "Cần đáp án ngay"


def _router(system: str, user: str) -> RouteDecision:
    route = Route.decline if ANSWER_NOW in user else Route.explain
    return RouteDecision(route=route, confidence=0.97, decided_by="llm")


def test_the_answer_now_chip_goes_on_even_when_the_router_declines(signed_in) -> None:
    StubClient.register(RouteDecision, _router)
    StubClient.register(SolvePlan, _solve_fixture)
    ask = _chat(signed_in, "làm sao để viết hàm đảo chuỗi đệ quy?")
    assert ask["parts"][0]["purpose"] == "learn_intent"

    pressed = _chat(
        signed_in,
        ANSWER_NOW,
        conversation_id=ask["conversation_id"],
        choice={"part_id": "learn_intent", "value": "answer_now"},
    )
    assert pressed["route"] == "explain"
    assert "protocol:guided_solve" in pressed["checks_passed"]


def test_the_same_words_typed_without_a_chip_are_still_judged(signed_in) -> None:
    StubClient.register(RouteDecision, _router)
    typed = _chat(signed_in, ANSWER_NOW)
    assert typed["route"] == "decline"
