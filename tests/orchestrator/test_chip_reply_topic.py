"""Next-step chips after a pressed chip take the topic of the student's own question (CHT-18,
2026-11-29 Claude test, F8): after "Cần đáp án ngay" the chips said "Ví dụ thực tế về Cần đáp
án ngay"."""

from src.orchestrator.next_steps import own_words, teacher_replies


def test_a_chip_label_is_not_a_topic() -> None:
    history = [("user", "Cách giải phương trình bậc hai"), ("assistant", "Bạn cần đáp án ngay?")]
    replies = teacher_replies(own_words("Cần đáp án ngay", True), "vi", history)
    assert replies and not any("Cần đáp án ngay" in r for r in replies)
    assert any("phương trình bậc hai" in r for r in replies)


def test_typed_words_keep_their_own_topic() -> None:
    assert own_words("đệ quy là gì", False) == "đệ quy là gì"
    assert any("đệ quy" in r for r in teacher_replies("đệ quy là gì", "vi", []))
