"""Next-step chips name a subject, not the request (CHT-18, 2026-11-29 test G3): the chips said
"Ví dụ thực tế về dễ hơn", "… về Đọc file giúp" and carried whole questions such as
"class và object, cho ví dụ code C++"."""

import pytest

from src.orchestrator.next_steps import teacher_replies, topic_of


@pytest.mark.parametrize(
    "text",
    ["Mình chưa hiểu, giải thích dễ hơn", "Đọc file này giúp mình, mình chưa hiểu gì cả"],
)
def test_a_request_with_no_subject_has_no_topic(text: str) -> None:
    assert topic_of(text) == ""


@pytest.mark.parametrize(
    ("text", "topic"),
    [
        ("Giải thích class và object, cho ví dụ code C++", "class và object"),
        ("Phép nhân hai ma trận là gì? Cho ví dụ", "Phép nhân hai ma trận"),
        ("Giải thích đệ quy là gì?", "đệ quy"),
    ],
)
def test_a_request_after_the_subject_is_cut(text: str, topic: str) -> None:
    assert topic_of(text) == topic


def test_explain_it_simpler_takes_the_earlier_subject() -> None:
    history = [("user", "Phép nhân hai ma trận là gì? Cho ví dụ"), ("assistant", "…")]
    replies = teacher_replies("Mình chưa hiểu, giải thích dễ hơn", "vi", history)
    assert replies and all("Phép nhân hai ma trận" in r for r in replies)
