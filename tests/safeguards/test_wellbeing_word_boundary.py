"""Stress words match whole words only (IDEA-004, 2026-11-29 Claude test, F3): "khoảng" (about)
contains "hoảng" (panic), so every "khoảng 3 tiếng" made the student look stressed and a planner
request with "ôn" went to the teacher instead of the task card."""

import pytest

from src.ai.stub import StubClient
from src.models.schemas import Route
from src.orchestrator.pipeline import route_request
from src.safeguards.wellbeing import detect_mood


@pytest.mark.parametrize(
    "text",
    [
        "Thêm task ôn OOP, hạn thứ 6 tuần sau, khoảng 3 tiếng",
        "khoảng cách giữa hai điểm là bao nhiêu",
        "buồn ngủ quá, mai học tiếp",
    ],
)
def test_ordinary_words_are_not_stress(text: str) -> None:
    assert detect_mood(text) is None


@pytest.mark.parametrize(
    "text", ["mình hoảng quá", "Hoảng quá mai thi rồi", "mình nản quá", "I'm so stressed"]
)
def test_real_stress_words_still_count(text: str) -> None:
    assert detect_mood(text) == "stressed"


def test_adding_a_task_of_about_three_hours_goes_to_the_planner() -> None:
    for text in (
        "Thêm task ôn OOP, hạn thứ 6 tuần sau, khoảng 3 tiếng",
        "thêm task làm lab C++ khoảng 2 tiếng",
    ):
        assert route_request(text, None, StubClient()).route == Route.planner
