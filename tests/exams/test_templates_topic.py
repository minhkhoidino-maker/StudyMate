"""Calculation templates fire only on their own topic (A07, B13 from the 2026-12-13 test run)."""

import random

from src.exams import templates
from src.models.schemas import QuestionType

KINDS = [QuestionType.fill_blank, QuestionType.multiple_choice]


def _made(text: str) -> list[str]:
    return [q["text"] for q in templates.questions(text, KINDS, random.Random(1))]


def test_a_binary_tree_text_gets_no_binary_number_questions():
    text = "Cây nhị phân là cây mà mỗi nút có tối đa hai con. Cây nhị phân tìm kiếm."
    assert _made(text) == []
    assert _made("A binary search tree keeps smaller keys on the left.") == []


def test_binary_numbers_still_get_their_questions():
    assert any("nhị phân" in q for q in _made("Hệ nhị phân dùng hai chữ số 0 và 1."))
    assert any("binary" in q for q in _made("The binary number system uses 0 and 1."))
