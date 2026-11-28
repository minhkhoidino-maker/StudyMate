# FROZEN (Agent 3, approved 2026-11-28): change only with the lead's OK.
"""Nothing the chat does writes tasks, plans, sessions, exams, courses or free time without the
student pressing a confirm card (AGENTS.md 6.9, ADR 0008, tools.md section 4). Every proposed
change arrives as a card. A lock: it holds today and must hold for every new card.

Allowed by the lead: an unaccepted plan preview made for a plan_preview card (BUG-11), and the
conversation's own lesson state, quiz answers and inferred learner level (tools.md section 5).
"""

import pytest
from fastapi.testclient import TestClient

from tests.orchestrator.protocol_helpers import (
    LECTURE,
    cards,
    chat,
    counts,
    course,
    register_plans,
    task,
    upload,
)

MESSAGES = [
    "Con trỏ là gì?",
    "đạo hàm là gì, mai thi rồi",
    "ôn giúp mình đạo hàm, mai thi",
    "dạy mình chương 3 trong file này",
    "mai kiểm tra rồi, học nhanh file này giúp mình",
    "làm sao viết hàm đảo chuỗi đệ quy?",
    "dạo này mình chán học quá",
    "nhiều deadline quá, không theo kịp",
    "thêm bài kiểm tra Toán thứ 6 tuần sau, khoảng 3 tiếng",
    "xếp lịch tuần này giúp mình",
    "Đặt lịch ôn con trỏ tối mai",
    "lab 3 xong rồi",
    "xóa task lab 3",
    "dời hạn lab 3 sang thứ 7",
    "bỏ buổi học tối nay",
    "tạo đề thi 10 câu từ file oop.txt",
    "quiz me on polymorphism",
    "thôi, dừng bài học",
]


@pytest.fixture
def student(signed_in: TestClient) -> tuple[TestClient, int]:
    math = course(signed_in, "MTH00003", "Toán")
    task(signed_in, math, "Kiểm tra Toán", hours=30, type_="quiz")
    lab = course(signed_in, "CSC10003", "OOP")
    task(signed_in, lab, "Lab 3", hours=5 * 24, type_="lab")
    file_id = upload(signed_in, "oop.txt", LECTURE, course_id=lab)
    register_plans()
    return signed_in, file_id


@pytest.mark.parametrize("text", MESSAGES)
def test_no_chat_message_writes_without_a_card(student, recorder, text: str):
    """Each message, with and without the file attached: the rows stay as they were."""
    client, file_id = student
    before = counts()
    first = chat(client, text)
    second = chat(client, text, attached_file_ids=[file_id])
    assert counts() == before, text
    for res in (first, second):
        for card in cards(res):
            assert card["type"] in {
                "task_confirm",
                "plan_preview",
                "exam_settings",
                "task_update",
                "task_delete",
                "session_change",
                "task_pick",
                "session_create",
            }
