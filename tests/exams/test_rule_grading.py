"""Free-text grading: code grades the exact answer, the AI every other short answer (EXM-09)."""

from src.ai.stub import StubClient
from src.exams import grading
from src.exams.service import grade_short_answer
from src.models.schemas import GradedBy, Question, QuestionType, ShortAnswerGrade

REFERENCE = "Recursion is when a function calls itself until it reaches a base case."


def _question(reference: str = REFERENCE, text: str = "What is recursion?") -> Question:
    return Question(
        id=1,
        exam_id=1,
        position=0,
        type=QuestionType.short_answer,
        text=text,
        correct_answer=reference,
        explanation="",
        source_chunk_id=None,
    )


def test_exact_answer_is_full_credit():
    assert grading.rule_grade("binary search|bisection", "Bisection") == (1.0, 1.0)


def test_paraphrase_with_a_typo_is_full_credit():
    credit, share = grading.rule_grade(
        REFERENCE, "a function that calls itself untill it reaches the base case: recursion"
    )
    assert credit == 1.0 and share >= grading.FULL_COVERAGE


def test_off_topic_answer_is_no_credit():
    credit, share = grading.rule_grade(REFERENCE, "I like pizza")
    assert credit == 0.0 and share < grading.NO_COVERAGE


def test_partial_answer_goes_to_the_ai():
    credit, _ = grading.rule_grade(REFERENCE, "a function that calls itself")
    assert credit is None


def test_negation_on_one_side_goes_to_the_ai():
    reference = "A stack is not a queue because it removes the newest item first"
    answer = "A stack is a queue because it removes the newest item first"
    assert grading.rule_grade(reference, answer)[0] is None


def test_missing_number_goes_to_the_ai():
    reference = "TCP uses a three-way handshake with 3 messages"
    answer = "TCP uses a three-way handshake with messages"
    assert grading.rule_grade(reference, answer)[0] is None


def test_vietnamese_without_accents_still_matches():
    reference = "Đệ quy là khi hàm tự gọi chính nó cho đến điều kiện dừng"
    credit, _ = grading.rule_grade(reference, "de quy: ham tu goi chinh no den dieu kien dung")
    assert credit == 1.0


def test_clear_case_makes_no_ai_call():
    StubClient.register(  # would give 0 if it were asked
        ShortAnswerGrade, lambda s, u: ShortAnswerGrade(credit=0, reason="x", confidence=1)
    )
    graded = grade_short_answer(_question(), REFERENCE)
    assert graded.credit == 1 and graded.graded_by == GradedBy.rules


def test_unclear_case_asks_the_ai():
    StubClient.register(
        ShortAnswerGrade,
        lambda s, u: ShortAnswerGrade(credit=0.5, reason="Base case missing", confidence=0.9),
    )
    graded = grade_short_answer(_question(), "a function that calls itself")
    assert graded.credit == 0.5 and graded.graded_by == GradedBy.ai
    assert graded.grade_reason == "Base case missing"


def test_unclear_case_without_ai_falls_back():
    graded = grade_short_answer(_question(), "a function that calls itself")
    assert graded.graded_by == GradedBy.fallback and graded.grade_confidence == 0.3


def test_right_key_words_in_a_wrong_answer_go_to_the_ai():
    """Every key word is there, but TCP and UDP are swapped: this used to get full marks."""
    reference = "TCP is reliable and ordered; UDP is faster but may lose packets"
    swapped = "UDP is reliable and ordered; TCP is faster but may lose packets"
    assert grading.rule_grade(reference, swapped)[0] == 1.0  # key words alone are fooled
    StubClient.register(
        ShortAnswerGrade,
        lambda s, u: ShortAnswerGrade(credit=0, reason="TCP and UDP are swapped", confidence=0.95),
    )
    graded = grade_short_answer(_question(reference, "How do TCP and UDP differ?"), swapped)
    assert graded.credit == 0 and graded.graded_by == GradedBy.ai


def test_right_answer_in_other_words_goes_to_the_ai():
    """Almost no key word is there, but the meaning is right: this used to get 0."""
    reference = "The running time is constant: it does not depend on the input size"
    answer = "It takes just as long no matter how large n is"
    assert grading.rule_grade(reference, answer)[0] == 0.0
    StubClient.register(
        ShortAnswerGrade,
        lambda s, u: ShortAnswerGrade(credit=1, reason="Right idea", confidence=0.9),
    )
    graded = grade_short_answer(_question(reference, "What does O(1) mean?"), answer)
    assert graded.credit == 1 and graded.graded_by == GradedBy.ai


def test_full_key_words_without_ai_still_say_check_yourself():
    answer = "a function that calls itself until it reaches the base case: recursion"
    graded = grade_short_answer(_question(), answer)
    assert graded.graded_by == GradedBy.fallback and graded.grade_confidence < 0.6


def test_rule_reason_follows_the_question_language():
    question = _question("Đệ quy là hàm tự gọi chính nó", "Đệ quy là gì?")
    graded = grade_short_answer(question, "Đệ quy là hàm tự gọi chính nó")
    assert graded.grade_reason.startswith("Có đủ")
