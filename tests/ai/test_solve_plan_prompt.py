"""The solve_plan prompt asks for the shape SolvePlan accepts (CHT-14, 2026-11-29 Claude test, F2).
Version 2 asked to mark each concept with `known: true`; Claude did, every plan failed validation
and guided solving fell back to a plain answer that gave the whole solution."""

import pytest
from pydantic import ValidationError

from src.ai.llm import load_prompt
from src.models.schemas import SolvePlan

HINTS = ["Tính tay 3! và 4!", "Viết n! theo (n-1)!", "Ví dụ: S(n) = S(n-1) + n"]


def _goal(concepts: list) -> dict:
    return {
        "title": "Hiểu định nghĩa giai thừa",
        "concepts": concepts,
        "refs": [],
        "hints": HINTS,
        "check": "Tính đúng 5! = 120 bằng tay",
        "common_mistakes": ["Nhầm 0! = 0"],
        "est_minutes": 10,
    }


def _plan(concepts: list) -> dict:
    return {
        "goal": "Viết hàm đệ quy tính giai thừa n!",
        "subgoals": [_goal(concepts), _goal(concepts)],
        "reference_solution": "def f(n):\n    return 1 if n <= 1 else n * f(n - 1)",
        "integrity": "practice",
    }


def test_the_shape_claude_sent_for_version_2_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SolvePlan.model_validate(_plan([{"term": "giai thừa", "known": False}]))


def test_the_prompt_asks_for_strings_and_the_schema_takes_them() -> None:
    prompt = load_prompt("protocols/solve_plan")
    assert "known: true" not in prompt and "list of short strings" in prompt
    plan = SolvePlan.model_validate(_plan(["giai thừa", "trường hợp cơ sở"]))
    assert plan.subgoals[0].concepts == ["giai thừa", "trường hợp cơ sở"]
