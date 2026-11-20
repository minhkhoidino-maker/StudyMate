import pytest

from src.safeguards.policy import is_cheating_request, looks_like_homework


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


# --- Pasted graded exercises (CHT-05, ADR 0007) ---------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Bài 1 (2 điểm): Viết hàm đệ quy tính n! và chứng minh độ phức tạp là O(n).",
        "Question 3 (10 points): Write a C++ program that reverses a linked list recursively.",
        "Câu 2. Cho dãy số a1..an. Viết chương trình tìm dãy con tăng dài nhất.",
        "Exercise 4.2: Prove that every tree with n nodes has n - 1 edges.",
        "Cho hàm f(x) = x^2 + 3x.\na) Tính đạo hàm của f.\nb) Tính tích phân từ 0 đến 1.",
        "Given the array [5, 2, 9]:\n1. Implement bubble sort.\n2. Compute the number of swaps.",
        "Câu 4 (1.5đ) Giải phương trình x^2 - 5x + 6 = 0",
    ],
)
def test_pasted_homework_is_spotted(text: str) -> None:
    assert looks_like_homework(text)


@pytest.mark.parametrize(
    "text",
    [
        "What is recursion?",
        "Giải thích đệ quy là gì",
        "Tính chất của cây nhị phân tìm kiếm là gì?",
        "Explain question 3 from my lecture notes",
        "How do I implement a stack in general?",
        "Lên lịch giúp mình làm bài tập 3 tuần này",
        "Vé xem phim (50.000đ) có đắt không?",
        "Recursion has two parts:\n1. a base case\n2. a recursive case",
    ],
)
def test_study_questions_are_not_homework(text: str) -> None:
    assert not looks_like_homework(text)
