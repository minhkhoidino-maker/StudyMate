"""Which card runs, per situation of docs/agents/agent1/situations.md (framework section 5).
None means today's path (decline, crisis text, small talk, quiz, exam, web, one question about a
file, guided tutoring without files)."""

import pytest

from src.models.schemas import (
    Integrity,
    LearnerLevel,
    LessonKind,
    ProtocolCard,
    Route,
    Urgency,
    UrgencyLevel,
    UrgencyWindow,
)
from src.orchestrator.protocols import (
    definition_mode,
    integrity_from_signals,
    is_problem_request,
    reveal_allowed,
    select_protocol,
)
from src.orchestrator.rules import CRISIS_REASON, DATE_REASON, SUPPORT_REASON

FAR = Urgency(level=UrgencyLevel.far)
NEAR = Urgency(level=UrgencyLevel.near, window=UrgencyWindow.day)
HOURS = Urgency(level=UrgencyLevel.near, window=UrgencyWindow.hours)


def card(**kw):
    choice = select_protocol(**kw)
    return choice.card if choice else None


@pytest.mark.parametrize(
    ("situation", "kw", "expected"),
    [
        (
            "S01 definition, no files",
            dict(route=Route.explain, text="Con trỏ là gì?"),
            "general_question",
        ),
        (
            "S02 far deadline",
            dict(route=Route.explain, text="Đạo hàm là gì?", urgency=FAR),
            "general_question",
        ),
        (
            "S03 single question, near",
            dict(route=Route.explain, text="đạo hàm là gì", urgency=NEAR),
            "general_question",
        ),
        (
            "S03 review, near",
            dict(route=Route.explain, text="ôn giúp mình đạo hàm, mai thi", urgency=NEAR),
            "cram_review",
        ),
        (
            "S04 one question about a file",
            dict(
                route=Route.retrieval, text="trong slide tuần 4, đa hình là gì?", files_named=True
            ),
            None,
        ),
        (
            "S05 lesson from a file",
            dict(route=Route.explain, text="dạy mình chương 3 trong file này", attached=True),
            "file_lesson",
        ),
        (
            "S06 lesson, far",
            dict(route=Route.retrieval, text="học hết file này", attached=True, urgency=FAR),
            "file_lesson",
        ),
        (
            "S07 lesson, near",
            dict(
                route=Route.explain,
                text="học nhanh file này giúp mình",
                attached=True,
                urgency=NEAR,
            ),
            "cram_review",
        ),
        (
            "S08 problem, no files",
            dict(route=Route.explain, text="làm sao viết hàm đảo chuỗi đệ quy?"),
            "guided_solve",
        ),
        (
            "S09 problem, many files",
            dict(
                route=Route.retrieval,
                text="build a UDP module for a dating app",
                attached=True,
                attached_kinds=["slide", "code", "text", "image_ocr"],
            ),
            "guided_solve",
        ),
        (
            "S10 problem, hours",
            dict(
                route=Route.explain,
                text="mình kẹt ở recvfrom, làm sao để cài đặt module này?",
                urgency=HOURS,
            ),
            "guided_solve",
        ),
        ("S11 crisis", dict(route=Route.general, text="...", reason=CRISIS_REASON), None),
        (
            "S12 stressed",
            dict(route=Route.general, text="dạo này chán học quá", reason=SUPPORT_REASON),
            "support_stressed",
        ),
        (
            "S14 stressed, near",
            dict(
                route=Route.general,
                text="mai thi sợ trượt quá",
                reason=SUPPORT_REASON,
                urgency=NEAR,
            ),
            "support_stressed",
        ),
        (
            "S20 task missing details",
            dict(route=Route.planner, text="thêm bài kiểm tra Toán", planner_missing_slots=True),
            "schedule_interview",
        ),
        ("S21 plan with open tasks", dict(route=Route.planner, text="xếp lịch tuần này"), None),
        (
            "S23 chat action",
            dict(
                route=Route.planner,
                text="lab 3 xong rồi",
                reason="chat action on a task or session",
            ),
            None,
        ),
        ("S19 exam from chat", dict(route=Route.exam, text="tạo đề 10 câu"), None),
        ("quiz in chat", dict(route=Route.quiz, text="quiz me on recursion"), None),
        (
            "S26 stressed review, hours",
            dict(route=Route.explain, text="2 tiếng nữa thi, ôn giúp mình", urgency=HOURS),
            "cram_review",
        ),
        (
            "S27 guided, no files",
            dict(route=Route.explain, text="cho mình gợi ý", guided=True),
            None,
        ),
        (
            "S27 guided, with files",
            dict(route=Route.explain, text="tiếp đi", guided=True, attached=True),
            "file_lesson",
        ),
        ("S31 decline", dict(route=Route.decline, text="làm hộ mình bài tập 3"), None),
        ("S35 web", dict(route=Route.web, text="tìm trên mạng về UDP"), None),
        (
            "date question",
            dict(route=Route.general, text="hôm nay thứ mấy", reason=DATE_REASON),
            None,
        ),
        ("small talk", dict(route=Route.general, text="kể chuyện cười đi"), None),
        ("clarify", dict(route=Route.clarify, text="help"), None),
    ],
)
def test_selection_per_situation(situation: str, kw: dict, expected: str | None) -> None:
    got = card(**kw)
    assert (got.value if got else None) == expected, situation


def test_an_active_lesson_keeps_its_card_and_turns_into_cram_when_near() -> None:
    kw = dict(route=Route.explain, text="tiếp đi")
    assert card(**kw, active_lesson=LessonKind.lesson) == ProtocolCard.file_lesson
    assert card(**kw, active_lesson=LessonKind.lesson, urgency=NEAR) == ProtocolCard.cram_review
    assert card(**kw, active_lesson=LessonKind.solve) == ProtocolCard.guided_solve
    assert card(**kw, active_lesson=LessonKind.cram) == ProtocolCard.cram_review
    assert card(route=Route.web, text="tiếp đi", active_lesson=LessonKind.lesson) is None


def test_the_choice_carries_level_urgency_and_reason() -> None:
    choice = select_protocol(
        route=Route.explain, text="Phân số là gì ạ?", level=LearnerLevel.primary, urgency=FAR
    )
    assert choice is not None
    assert (choice.level, choice.urgency.level) == (LearnerLevel.primary, UrgencyLevel.far)
    assert "definition" in choice.reason
    assert definition_mode("explain big-O") == "question"


def test_problem_requests() -> None:
    assert is_problem_request("how do I implement a stack with two queues?")
    assert is_problem_request("giải phương trình này thế nào")
    assert is_problem_request("sửa giúp mình?", ["code"])
    assert is_problem_request("xem giúp", ["slide", "image_ocr"])
    assert not is_problem_request("đệ quy là gì?")
    assert not is_problem_request("xem giúp", ["slide"])


def test_integrity_signals_and_the_reveal_rule() -> None:
    assert integrity_from_signals("Bài 1 (2 điểm): Viết hàm đảo chuỗi") == Integrity.graded
    assert integrity_from_signals("Question 2 [10 marks] prove that ...") == Integrity.graded
    problem_set = "Bài 1. ...\nBài 2. ...\nBài 3. ...\nPhần trắc nghiệm: ..."
    assert integrity_from_signals("giải bài 2 giúp mình", [problem_set]) == Integrity.graded
    assert integrity_from_signals("lời giải bài tập 3, mai nộp rồi") == Integrity.graded
    assert integrity_from_signals("tự luyện bài này", []) == Integrity.practice
    assert integrity_from_signals("làm sao viết hàm này?") == Integrity.unknown
    # graded work is never solved in full; unknown waits for the student's answer (CHT-18)
    assert not reveal_allowed(Integrity.graded, True, 5, True)
    assert not reveal_allowed(Integrity.unknown, False, 5, True)
    assert reveal_allowed(Integrity.unknown, True, 0, False)
    assert reveal_allowed(Integrity.practice, False, 2, False)
    assert reveal_allowed(Integrity.practice, False, 0, True)
    assert not reveal_allowed(Integrity.practice, False, 1, False)
