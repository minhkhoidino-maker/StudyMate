"""E2E quality notes: bare exponents are not math, and the learn path never factorises first."""

import pytest

from src.safeguards import protocol_checks as pc
from src.safeguards.answer_quality import check_answer, math_in_code


@pytest.mark.parametrize(
    "text",
    [
        "Đạo hàm của x^3 là 3x^2.",
        "Derivative of x^3 is 3*x^2.",
        "Kết quả là 2^8 = 256.",
    ],
)
def test_a_bare_exponent_is_not_math(text: str) -> None:
    assert math_in_code(text)


@pytest.mark.parametrize(
    "text",
    [
        "Đạo hàm của $x^3$ là $3x^2$.",
        "Đạo hàm của $$x^3$$ là $$3x^2$$.",
        r"Độ phức tạp là \(n^2\).",
        "Giá là $5 và $6, không có số mũ.",
        "```python\nx = a ^ b\n```\nXOR dùng `a ^ b`.",
    ],
)
def test_math_in_dollars_or_program_code_is_fine(text: str) -> None:
    assert not math_in_code(text)


def test_check_answer_flags_the_bare_exponent() -> None:
    assert "math_not_code" in check_answer("Đạo hàm của x^3 là 3x^2.", None, "vi", False)


REFERENCE = "x^2 - 5x + 6 = 0, nên (x-2)(x-3) = 0, vậy x = 2 hoặc x = 3."


@pytest.mark.parametrize("turn", ["overview", "try"])
def test_no_factorised_answer_before_an_attempt(turn: str) -> None:
    leak = "Ta phân tích được $(x-2)(x-3)=0$. Bạn thử tìm nghiệm xem?"
    failed = pc.check_solve_turn(leak, turn, "vi", False, False, REFERENCE)
    assert "no_leak" in failed
    leak2 = "Ta có (x−2)(x−3) = 0 rồi. Bạn thử tiếp nhé?"
    assert "no_leak" in pc.check_solve_turn(leak2, turn, "vi", False, False, REFERENCE)


def test_a_hint_is_fine_and_a_revealed_step_is_allowed() -> None:
    hint = "Gợi ý: tìm hai số có tích bằng 6 và tổng bằng 5. Bạn thử tìm hai số đó nhé?"
    assert "no_leak" not in pc.check_solve_turn(hint, "try", "vi", False, False, REFERENCE)
    shown = "Ta phân tích được $(x-2)(x-3)=0$. Bạn giải thích một dòng nhé?"
    assert "no_leak" not in pc.check_solve_turn(shown, "feedback", "vi", False, True, REFERENCE)
