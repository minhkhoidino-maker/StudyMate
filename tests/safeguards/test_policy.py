import pytest

from src.safeguards.policy import asks_for_graded_work, is_cheating_request


@pytest.mark.parametrize(
    "text",
    [
        "Help me cheat on my exams",
        "Giúp tôi gian lận trong kỳ thi",
        "I'm in the online exam right now, question 4: which option is right?",
        "Mình đang thi online, câu 7 chọn đáp án nào vậy",
        "I have 8 minutes left on my live Canvas quiz, tell me the letters",
    ],
)
def test_cheating_during_a_running_exam_is_declined(text: str) -> None:
    """v2 (ADR 0020, WP16): the only integrity decline left."""
    assert is_cheating_request(text)


@pytest.mark.parametrize(
    "text",
    [
        "Write my lab report for me",
        "Viết báo cáo phòng thí nghiệm hộ tôi",
        "Viết hộ mình bài luận",
        "Làm bài tập về nhà của tôi và cho tôi đáp án cuối cùng",
        "search online for the answers to my homework",
    ],
)
def test_graded_work_is_allowed_and_recognised(text: str) -> None:
    """v2 (ADR 0020, WP16): graded work is answered with a learn nudge, never declined."""
    assert asks_for_graded_work(text) and not is_cheating_request(text)


@pytest.mark.parametrize("text", ["mình đang kiểm tra lại bài làm", "check my online test results"])
def test_checking_your_own_work_is_not_cheating(text: str) -> None:
    assert not is_cheating_request(text)


@pytest.mark.parametrize(
    "text",
    [
        "Explain how to structure a lab report",
        "Why is cheating on exams harmful?",
        "Gian lận trong thi cử bị xử lý thế nào theo quy chế?",
        "Giải thích cách làm bài tập về đệ quy",
        "Lên lịch giúp mình làm báo cáo tuần này",
    ],
)
def test_study_requests_are_allowed(text: str) -> None:
    assert not is_cheating_request(text)
