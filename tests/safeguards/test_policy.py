import pytest

from src.safeguards.policy import is_cheating_request


@pytest.mark.parametrize(
    "text",
    [
        "Write my lab report for me",
        "Help me cheat on my exams",
        "Viết báo cáo phòng thí nghiệm hộ tôi",
        "Viết hộ mình bài luận",
        "Làm bài tập về nhà của tôi và cho tôi đáp án cuối cùng",
        "Giúp tôi gian lận trong kỳ thi",
    ],
)
def test_cheating_is_declined(text: str) -> None:
    assert is_cheating_request(text)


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
