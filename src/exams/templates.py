"""Question templates with random numbers (A07, v2 WP08): the answer is computed by code, so it is
always right and there are endless new questions. A template is used only when the asset is about
its topic. Add one by adding a function to TEMPLATES."""

import random
import re
from collections.abc import Callable
from typing import Any

from src.exams.grading import is_vietnamese, normalize
from src.models.schemas import QuestionType

PER_TEMPLATE = 2
Made = tuple[str, str, str, list[str]]  # Vietnamese, English, answer, three wrong answers


def _to_binary(rng: random.Random) -> Made:
    n = rng.randint(9, 120)
    wrong = [format(m, "b") for m in (n + 1, n - 1, n + 4)]
    vi = f"Đổi số {n} (hệ thập phân) sang hệ nhị phân được ___."
    return vi, f"The decimal number {n} written in binary is ___.", format(n, "b"), wrong


def _from_binary(rng: random.Random) -> Made:
    n = rng.randint(9, 120)
    wrong = [str(m) for m in (n + 1, n - 1, n + 2)]
    vi = f"Số nhị phân {n:b} có giá trị thập phân là ___."
    return vi, f"The binary number {n:b} equals the decimal number ___.", str(n), wrong


def _to_hex(rng: random.Random) -> Made:
    n = rng.randint(26, 250)
    wrong = [format(m, "X") for m in (n + 1, n - 1, n + 16)]
    vi = f"Đổi số {n} (hệ thập phân) sang hệ thập lục phân được ___."
    return vi, f"The decimal number {n} written in hexadecimal is ___.", format(n, "X"), wrong


def _percent(rng: random.Random) -> Made:
    share, whole = rng.choice([5, 10, 15, 20, 25, 40, 60, 75]), rng.randrange(40, 801, 20)
    right = share * whole // 100
    wrong = [str(right + d) for d in (2, 5, 10)]
    return f"{share}% của {whole} là ___.", f"{share}% of {whole} is ___.", str(right), wrong


def _mean(rng: random.Random) -> Made:
    middle = rng.randint(5, 40)
    a, b = rng.sample(range(1, 5), 2)
    numbers = [middle - a, middle + a, middle - b, middle + b, middle]
    rng.shuffle(numbers)
    listed = ", ".join(map(str, numbers))
    wrong = [str(middle + d) for d in (1, -1, 2)]
    vi, en = f"Trung bình cộng của {listed} là ___.", f"The mean of {listed} is ___."
    return vi, en, str(middle), wrong


def _linear(rng: random.Random) -> Made:
    a, x, b = rng.randint(2, 9), rng.randint(-9, 9), rng.randint(1, 20)
    equation = f"{a}x + {b} = {a * x + b}"
    wrong = [str(m) for m in (x + 1, x - 1, x + 2)]
    return (
        f"Nghiệm của phương trình {equation} là x = ___.",
        (f"The solution of {equation} is x = ___."),
        str(x),
        wrong,
    )


def _derivative(rng: random.Random) -> Made:
    a, n, x = rng.randint(2, 6), rng.randint(2, 4), rng.randint(1, 3)
    right = a * n * x ** (n - 1)
    wrong = [str(m) for m in (a * x**n + right + 1, right + a, right + n + a + 1)]
    vi = f"Cho f(x) = {a}x^{n}. Giá trị f'({x}) bằng ___."
    return vi, f"Let f(x) = {a}x^{n}. Then f'({x}) = ___.", str(right), wrong


# Binary numbers, not a binary tree or binary search: "cây nhị phân" is another topic (B13).
_BINARY = re.compile(
    r"\b(?:he|so|chu so|ma|bieu dien|sang|tu) nhi phan\b|\bbinary (?:number|system|digit)"
)
TEMPLATES: list[tuple[re.Pattern[str], Callable[[random.Random], Made]]] = [
    (_BINARY, _to_binary),
    (_BINARY, _from_binary),
    (re.compile(r"thap luc phan|hexadecimal"), _to_hex),
    (re.compile(r"phan tram|\bpercent"), _percent),
    (re.compile(r"trung binh cong|arithmetic mean|\baverage of\b"), _mean),
    (re.compile(r"phuong trinh bac nhat|linear equation"), _linear),
    (re.compile(r"dao ham|\bderivative"), _derivative),
]
TYPES = (QuestionType.fill_blank, QuestionType.multiple_choice)


def questions(
    text: str, types: list[QuestionType], rng: random.Random, each: int = PER_TEMPLATE
) -> list[dict[str, Any]]:
    """Calculation questions for the topics a text is about, in its language."""
    kinds = [kind for kind in types if kind in TYPES]
    if not kinds:
        return []
    plain, vietnamese = normalize(text), is_vietnamese(text)
    made = []
    for topic, make in TEMPLATES:
        if not topic.search(plain):
            continue
        for number in range(each):
            vi, en, answer, wrong = make(rng)
            kind = kinds[number % len(kinds)]
            asked = vi if vietnamese else en
            options = [answer, *wrong] if kind == QuestionType.multiple_choice else []
            if len(set(options)) != len(options):
                continue
            rng.shuffle(options)
            made.append(
                {
                    "type": kind,
                    "text": asked,
                    "options": options,
                    "correct_answer": answer,
                    "explanation": asked.replace("___", answer),
                }
            )
    return made
