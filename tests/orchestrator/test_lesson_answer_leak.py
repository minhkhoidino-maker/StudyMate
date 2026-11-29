"""An answer turn in a file lesson (CHT-17) is not thrown away for repeating what the lesson
already taught, and a real leak no longer says "AI unavailable" (2026-11-29 Claude test, F1)."""

from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.models.schemas import CheckQuestion, SubUnit, UnitPlan
from src.safeguards import protocol_checks as checks
from tests.orchestrator.test_teaching import API, _chat, _lesson, _plan_fixture, _upload

# The step, lesson text and Claude answer of case A02 (real run, recursion lecture, 2026-11-29)
STEP = SubUnit(
    title="Hàm tự gọi chính nó",
    terms=[
        {
            "term": "đệ quy",
            "definition": "kỹ thuật lập trình trong đó một hàm tự gọi chính nó",
            "page": 1,
            "chunk_id": 1,
        }
    ],
    check_questions=[
        CheckQuestion(
            question="Vì sao nói đệ quy giúp bài toán phức tạp trở nên dễ xử lý hơn?",
            expected_answer=(
                "Vì đệ quy chia bài toán phức tạp thành các bài toán con nhỏ hơn, dễ quản lý "
                "hơn, rồi giải từng bài toán con bằng chính hàm đó."
            ),
        ),
        CheckQuestion(
            question="Hãy nêu một tình huống đời thường giải bằng cách lặp lại trên phần nhỏ hơn.",
            expected_answer=(
                "Ví dụ đếm người trong hàng: mỗi người nhờ người trước đếm phần còn lại, tức là "
                "bài toán nhỏ dần cùng một dạng."
            ),
        ),
    ],
    chunk_ids=[1],
)
TAUGHT = (
    "Hãy hình dung bài toán: đếm xem có bao nhiêu người đang xếp hàng mua trà sữa. Thay vì tự "
    "đếm cả hàng dài, bạn hỏi người đứng ngay trước mình. Người đó lại hỏi tiếp người trước "
    "họ, và cứ thế. Đây là **đệ quy** [pt-recursion.md, p. 1]. Vì sao đệ quy giúp bài toán "
    "phức tạp trở nên dễ xử lý hơn?"
)
ATTEMPT = (
    "Vì nó chia bài toán lớn thành các bài toán con cùng dạng nhưng nhỏ hơn, nên mình chỉ cần "
    "giải phần nhỏ rồi ghép lại"
)
CLAUDE_ANSWER = (
    "Bạn đã nêu đúng hai điểm cốt lõi: bài toán con **cùng dạng** với bài toán gốc nhưng **nhỏ "
    "hơn**, rồi ghép kết quả các phần lại [pt-recursion.md, p. 1]. Trong ví dụ hàng trà sữa, "
    'đó là "đếm phần phía trước" rồi cộng thêm 1, mỗi người nhờ người trước trong hàng.\n\n'
    "Có một chỗ cần chính xác hơn: phần nhỏ ấy được giải **bằng chính hàm đang viết**.\n\n"
    "Bạn đã sẵn sàng sang bước tiếp theo chưa?"
)


def _rules(text: str, shown: str = "") -> list[str]:
    return checks.lesson_turn_rules(
        text, STEP, "answer", None, "vi", False, ATTEMPT, (), shown=shown
    )[0]


def test_repeating_the_lessons_own_example_is_not_a_leak() -> None:
    assert "no_leak" in _rules(CLAUDE_ANSWER)  # the bug: the taught example counted as secret
    assert "no_leak" not in _rules(CLAUDE_ANSWER, shown=TAUGHT)


def test_an_answer_the_student_has_not_seen_still_leaks() -> None:
    leak = (
        "Đúng rồi. Ví dụ đếm người trong hàng: mỗi người nhờ người trước đếm phần còn lại, tức "
        "là bài toán nhỏ dần cùng một dạng. Sẵn sàng chưa?"
    )
    assert "no_leak" in _rules(leak, shown="Đệ quy là hàm tự gọi chính nó. Bạn hiểu chưa?")


def test_a_withheld_answer_turn_lets_the_student_go_on(signed_in: TestClient, monkeypatch) -> None:
    """Every version leaked: the student is told plainly and gets a "next step" chip, not
    "AI unavailable" + "Try again" (which re-taught the same step)."""
    file_id = _upload(signed_in)
    StubClient.register(UnitPlan, _plan_fixture)
    start = _chat(signed_in, "dạy mình con trỏ trong file này", attached_file_ids=[file_id])
    conv = start["conversation_id"]
    _chat(
        signed_in,
        "Chưa học gì",
        conversation_id=conv,
        choice={"part_id": "diagnostic", "value": "novice"},
    )

    real = checks.run_text_card

    def leaky(llm, system, user, check, fallback=None, **kw):
        if kw.get("step") == "lesson_unit:answer":
            return "Con trỏ lưu địa chỉ của biến.", ["no_leak"], "rewrite"
        return real(llm, system, user, check, fallback, **kw)

    monkeypatch.setattr(checks, "run_text_card", leaky)
    answer = _chat(signed_in, "nó lưu cái gì đó", conversation_id=conv)
    assert "lesson_unit:unavailable" not in answer["checks_passed"]
    assert "lesson_unit:failed:no_leak" in answer["checks_passed"]
    assert "không khả dụng" not in answer["text"] and "lộ đáp án" in answer["text"]
    assert answer["quick_replies"] == ["Sang bước tiếp"]

    monkeypatch.setattr(checks, "run_text_card", real)
    step = _lesson().current_sub_unit
    nxt = _chat(signed_in, answer["quick_replies"][0], conversation_id=conv)
    assert "lesson_done" in nxt["checks_passed"] or _lesson().current_sub_unit != step
    assert signed_in.get(f"{API}/chat/conversations/{conv}/lesson").status_code == 200
