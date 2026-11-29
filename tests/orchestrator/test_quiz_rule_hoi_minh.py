""""hỏi mình chỗ nào chưa hiểu" is not a quiz, and a quiz uses the attached file (CHT-06,
2026-11-29 test G5: "Đọc file này rồi hỏi mình chỗ nào chưa hiểu" became a quiz that asked
"which file?" although a file was attached)."""

import pytest

from src.models.schemas import Route
from src.orchestrator.rules import classify_by_rules
from tests.orchestrator.test_teaching import _chat, _upload


@pytest.mark.parametrize(
    "text",
    ["Đọc file này rồi hỏi mình chỗ nào chưa hiểu", "hỏi mình xem mình không hiểu phần nào"],
)
def test_asking_what_is_unclear_is_not_a_quiz(text: str) -> None:
    decision = classify_by_rules(text)
    assert decision is None or decision.route != Route.quiz


@pytest.mark.parametrize("text", ["hỏi mình vài câu về đệ quy", "đố mình về con trỏ"])
def test_real_quiz_requests_stay_quizzes(text: str) -> None:
    assert classify_by_rules(text).route == Route.quiz


def test_a_quiz_takes_its_questions_from_the_attached_file(signed_in) -> None:
    file_id = _upload(signed_in, "moi_truong.txt", "Phát triển bền vững có ba trụ cột. " * 5)
    body = _chat(signed_in, "đố mình 5 câu nhé", attached_file_ids=[file_id])
    assert body["route"] == "quiz" and body["action"]["type"] == "exam_settings"
    assert body["action"]["payload"]["exam"]["source_file_ids"] == [file_id]
