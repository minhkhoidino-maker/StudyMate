"""Math must be LaTeX between $$ … $$, never in code (CHT-10, 2026-11-28: the lead's first real
test got code boxes for a math problem)."""

from src.ai.llm import load_prompt
from src.safeguards.answer_quality import (
    check_answer,
    check_guided,
    has_program_code,
    is_program_code,
    math_in_code,
    word_count,
)

MATH_AS_CODE = (
    "Ta giải phương trình từng bước.\n\n"
    "```\n2x + 3 = 7\n2x = 7 - 3\nx = 2\n```\n\n"
    "Ví dụ: thay x = 2 vào thì hai vế bằng nhau.\n\nBạn thử giải 3x - 1 = 8 xem?"
)
MATH_AS_LATEX = (
    "Ta giải phương trình từng bước.\n\n"
    "1. Chuyển 3 sang vế phải: $$2x = 7 - 3$$\n"
    "2. Rút gọn: $$2x = 4$$\n"
    "3. Chia hai vế cho 2:\n\n$$x = 2$$\n\n"
    "Ví dụ: thay x = 2 vào thì hai vế bằng nhau.\n\nBạn thử giải 3x - 1 = 8 xem?"
)
PYTHON_ANSWER = (
    "A recursive function calls itself on a smaller input until it reaches the base case.\n\n"
    "```python\ndef fact(n):\n    if n == 1:\n        return 1\n    return n * fact(n - 1)\n```\n\n"
    "Here `x = n - 1` shrinks each call, for example fact(3) calls fact(2).\n\n"
    "What happens if the base case is missing?"
)


def test_a_fenced_calculation_fails_and_the_latex_version_passes() -> None:
    assert math_in_code(MATH_AS_CODE)
    assert "math_not_code" in check_answer(MATH_AS_CODE, "beginner", "vi", False)
    assert not math_in_code(MATH_AS_LATEX)
    assert check_answer(MATH_AS_LATEX, "beginner", "vi", False) == []


def test_math_and_latex_fences_count_as_math() -> None:
    assert math_in_code("Công thức:\n\n```latex\n\\frac{a}{b}\n```")
    assert math_in_code("```math\nE = mc^2\n```")


def test_formulas_in_backticks_fail() -> None:
    assert math_in_code("Độ phức tạp là `T(n) = 3T(n/2) + n^2` theo định lý thợ.")
    assert math_in_code("Ta có `x^2 + 2x + 1 = 0`.")


def test_program_code_is_never_flagged() -> None:
    assert not math_in_code(PYTHON_ANSWER)
    assert "math_not_code" not in check_answer(PYTHON_ANSWER, "beginner", "en", False)
    assert is_program_code("", "int main() { return 0; }")
    assert is_program_code("python", "x = 1")
    assert not is_program_code("", "2x + 3 = 7")


def test_program_expressions_in_backticks_are_code_not_math() -> None:
    # stored answer Q-12 (chat-quality results): a code expression in prose, no code block
    assert not math_in_code("Always use `mid = low + (high - low) // 2` to avoid overflow.")
    assert not math_in_code("Check `arr[i] == target` first.")
    assert not math_in_code("Loop while `low ≤ high`, then set `mid = low + (high‑low)/2`.")
    # stored answer Q-01: a formula with real math signs in backticks
    assert math_in_code("nếu `n > 0` thì `n! = n × (n-1)!`.")


def test_plain_words_dates_and_single_assignments_in_backticks_pass() -> None:
    assert not math_in_code("Gọi hàm `search` với từ khóa `đệ quy` nhé.")
    assert not math_in_code("Hạn nộp là `2026-11-28` lúc `23:59`.")
    assert not math_in_code("Đặt `n = 5` rồi thử lại.")


def test_a_fenced_formula_counts_towards_length_but_program_code_does_not() -> None:
    fenced = "Lời giải:\n\n```\n" + "a + b = c\n" * 50 + "```"
    assert word_count(fenced) > 100
    assert word_count(PYTHON_ANSWER) < len(PYTHON_ANSWER.split())


def test_a_fenced_formula_is_not_an_example_or_structure() -> None:
    no_example = "Phương trình bậc nhất có một nghiệm. " * 8 + "\n```\n2x = 4\n```\nVì sao vậy?"
    assert not has_program_code(no_example)
    failed = check_answer(no_example, "beginner", "vi", False)
    assert "example" in failed and "math_not_code" in failed


def test_guided_turns_get_the_rule_too() -> None:
    turn = "Bước đầu tiên: chuyển 3 sang vế phải.\n\n```\n2x = 7 - 3\n```\n\nBạn làm bước tiếp nhé?"
    assert "math_not_code" in check_guided(turn, "vi", False)


def test_prompts_no_longer_ask_for_math_in_code() -> None:
    for name in ("guided_tutor", "web_answer", "chat_protocol"):
        text = " ".join(load_prompt(name).split())
        assert "$$" in text, name
        assert "never put math in a code block" in text.lower(), name
    assert "no LaTeX" not in load_prompt("guided_tutor")
    assert "inline code, e.g." not in load_prompt("web_answer")
