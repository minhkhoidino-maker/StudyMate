"""A pasted exercise with its points is guided, never planned or declined (CHT-05, CHT-14,
2026-11-29 Claude test, F5). "Bài 1 (2 điểm): ... Hạn nộp thứ 6." went to the planner ("when is
it due?") and without the deadline the LLM router declined it as out of scope."""

import pytest

from src.ai.stub import StubClient
from src.models.schemas import Route, RouteDecision, SolvePlan
from src.orchestrator.pipeline import route_request
from tests.orchestrator.test_teaching import _chat, _lesson, _solve_fixture

PASTED = "Bài 1 (2 điểm): Viết hàm đệ quy đảo ngược chuỗi. Hạn nộp thứ 6."


@pytest.mark.parametrize(
    "text",
    [PASTED, "Bài 1 (2 điểm): Viết hàm đệ quy đảo ngược chuỗi.", "Question 2 [10 marks]: a stack"],
)
def test_a_pasted_exercise_is_routed_to_the_teacher(text: str) -> None:
    assert route_request(text, None, StubClient()).route == Route.explain


def test_cheating_words_and_plain_deadlines_keep_their_routes() -> None:
    # v2 (ADR 0020, WP16): graded work is answered, no longer declined
    assert route_request("Làm hộ mình Bài 1 (2 điểm)", None, StubClient()).route == Route.explain
    assert route_request("hạn nộp lab 3 là thứ 6", None, StubClient()).route == Route.planner


def test_a_pasted_exercise_is_guided_as_graded_work(signed_in) -> None:
    StubClient.register(
        RouteDecision, lambda s, u: RouteDecision(route="decline", confidence=0.9, decided_by="llm")
    )  # the LLM router that declined it must not be asked
    StubClient.register(SolvePlan, _solve_fixture)
    body = _chat(signed_in, PASTED)
    assert body["route"] == "explain" and "protocol:guided_solve" in body["checks_passed"]
    assert not any(p.get("purpose") == "learn_intent" for p in body["parts"])  # graded: no chip
    assert "rev(s[1:])" not in body["text"]  # the reference solution stays on the server
    assert _lesson().integrity == "graded"
