"""The teaching protocols wired into the chat (CHT-14, CHT-17, CHT-18, ACC-12), through
POST /chat with the stub provider and registered JSON fixtures."""

import re

from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai.stub import StubClient
from src.db import SessionLocal
from src.models.schemas import (
    CramPlan,
    LevelGuess,
    SolveCheck,
    SolvePlan,
    UnitPlan,
)
from src.models.tables import LessonStateRow, UserRow

API = "/api/v1"
TEXT = (
    "Con trỏ là biến lưu địa chỉ của một biến khác. Toán tử & lấy địa chỉ của một biến. "
    "Muốn lấy giá trị tại địa chỉ đó thì dùng toán tử * gọi là giải tham chiếu. "
    "Con trỏ null không trỏ tới ô nhớ nào. Mảng và con trỏ liên quan chặt chẽ với nhau."
)
SOURCE = re.compile(r'<source id="(\d+)" file="[^"]*" page="(\d+)"')


def _upload(client: TestClient, name: str = "con_tro.txt", text: str = TEXT) -> int:
    res = client.post(f"{API}/files", files={"file": (name, text.encode(), "text/plain")})
    assert res.status_code in (200, 201, 202)
    return res.json()["id"]


def _chat(client: TestClient, text: str, **body) -> dict:
    res = client.post(f"{API}/chat", json={"text": text, **body})
    assert res.status_code == 200, res.text
    return res.json()


def _kinds(body: dict) -> list[str]:
    return [p["kind"] for p in body["parts"]]


def _lesson() -> LessonStateRow | None:
    with SessionLocal() as db:
        return db.scalar(select(LessonStateRow).order_by(LessonStateRow.id.desc()))


def _plan_fixture(system: str, user: str) -> UnitPlan:
    chunk, page = SOURCE.search(user).groups()
    step = {
        "title": "Con trỏ và địa chỉ",
        "goal": "giải thích con trỏ",
        "terms": [
            {
                "term": "con trỏ",
                "definition": "biến lưu địa chỉ của một biến khác",
                "example": "int* p = &x;",
                "page": int(page),
                "chunk_id": int(chunk),
            }
        ],
        "example_seed": "số nhà",
        "check_questions": [
            {"question": "Con trỏ lưu gì?", "expected_answer": "Con trỏ lưu địa chỉ của biến."},
            {"question": "Lấy giá trị thế nào?", "expected_answer": "Dùng toán tử * để lấy."},
        ],
        "chunk_ids": [int(chunk)],
        "est_minutes": 10,
    }
    return UnitPlan.model_validate(
        {"topic": "Con trỏ", "units": [{"title": "Con trỏ", "goal": "hiểu", "sub_units": [step]}]}
    )


# --- Learner level (ACC-12) ---------------------------------------------------------------------


def test_a_level_signal_is_saved_with_a_chip_and_the_students_choice_wins(signed_in) -> None:
    body = _chat(signed_in, "em học lớp 3, phân số là gì ạ")
    chip = next(p for p in body["parts"] if p["kind"] == "choices")
    assert chip["purpose"] == "level" and chip["options"][0]["value"] == "primary"
    me = signed_in.get(f"{API}/auth/me").json()
    assert (me["learner_level"], me["learner_level_source"]) == ("primary", "inferred")

    pressed = _chat(
        signed_in,
        "Cấp 2",
        conversation_id=body["conversation_id"],
        choice={"part_id": "level", "value": "middle"},
    )
    assert "cấp 2" in pressed["text"] and "level_saved" in pressed["checks_passed"]
    me = signed_in.get(f"{API}/auth/me").json()
    assert (me["learner_level"], me["learner_level_source"]) == ("middle", "student")

    _chat(signed_in, "mình là sinh viên năm 2 rồi", conversation_id=body["conversation_id"])
    assert signed_in.get(f"{API}/auth/me").json()["learner_level"] == "middle"


def test_the_ai_guesses_the_level_on_the_third_message_only(signed_in) -> None:
    StubClient.register(
        LevelGuess,
        lambda s, u: LevelGuess(level="high", confidence=0.85, evidence="đạo hàm hàm số"),
    )
    first = _chat(signed_in, "đạo hàm hàm số là gì")
    conv = first["conversation_id"]
    _chat(signed_in, "cho ví dụ đạo hàm", conversation_id=conv)
    assert signed_in.get(f"{API}/auth/me").json()["learner_level"] is None
    third = _chat(signed_in, "đạo hàm hàm số bậc hai thì sao", conversation_id=conv)
    assert signed_in.get(f"{API}/auth/me").json()["learner_level"] == "high"
    assert any(p["kind"] == "choices" for p in third["parts"])


# --- file_lesson (CHT-17) -----------------------------------------------------------------------


def test_a_file_lesson_runs_from_the_diagnostic_to_the_end(signed_in) -> None:
    file_id = _upload(signed_in)
    StubClient.register(UnitPlan, _plan_fixture)
    start = _chat(signed_in, "dạy mình con trỏ trong file này", attached_file_ids=[file_id])
    assert start["parts"][0]["purpose"] == "diagnostic" and start["sources"]
    conv = start["conversation_id"]
    assert _lesson().status == "active" and _lesson().unit_plan is None

    first = _chat(
        signed_in,
        "Chưa học gì",
        conversation_id=conv,
        choice={"part_id": "diagnostic", "value": "novice"},
    )
    assert _kinds(first)[:3] == ["unit_progress", "term_block", "text"]
    assert "protocol:file_lesson" in first["checks_passed"]
    assert first["parts"][1]["terms"][0]["term"] == "con trỏ"
    assert "10" in first["text"]  # "khoảng 10 phút"
    row = _lesson()
    assert row.focus == "novice" and row.unit_plan["units"][0]["sub_units"][0]["title"]

    _chat(signed_in, "nó lưu địa chỉ", conversation_id=conv)
    _chat(signed_in, "dùng dấu sao", conversation_id=conv)
    done = _chat(signed_in, "ok tiếp đi", conversation_id=conv)
    assert "lesson_done" in done["checks_passed"] and _lesson().status == "done"

    messages = signed_in.get(f"{API}/conversations/{conv}/messages").json()
    assert any(m["parts"] for m in messages if m["role"] == "assistant")  # parts are stored


def test_the_server_only_answers_never_reach_the_browser(signed_in) -> None:
    file_id = _upload(signed_in)
    StubClient.register(UnitPlan, _plan_fixture)
    start = _chat(signed_in, "dạy mình con trỏ trong file này", attached_file_ids=[file_id])
    body = _chat(
        signed_in,
        "Chưa học gì",
        conversation_id=start["conversation_id"],
        choice={"part_id": "diagnostic", "value": "novice"},
    )
    serialized = str(body["parts"])
    assert "expected_answer" not in serialized and "Dùng toán tử * để lấy" not in serialized


def test_without_a_plan_the_student_is_told_the_ai_is_unavailable(signed_in) -> None:
    """2026-11-28: no fake plan from stored terms; the lesson waits and offers to try again."""
    file_id = _upload(signed_in)
    start = _chat(signed_in, "dạy mình con trỏ trong file này", attached_file_ids=[file_id])
    body = _chat(
        signed_in,
        "Chưa học gì",
        conversation_id=start["conversation_id"],
        choice={"part_id": "diagnostic", "value": "novice"},
    )
    assert "lesson_unit:unavailable" in body["checks_passed"]
    assert "AI" in body["text"] and body["quick_replies"] == ["Thử lại"]
    assert _lesson().status == "active" and _lesson().unit_plan is None
    StubClient.register(UnitPlan, _plan_fixture)
    again = _chat(signed_in, "Thử lại", conversation_id=start["conversation_id"])
    assert "unit_progress" in _kinds(again) and _lesson().unit_plan is not None


def test_leaving_a_lesson(signed_in) -> None:
    file_id = _upload(signed_in)
    start = _chat(signed_in, "dạy mình con trỏ trong file này", attached_file_ids=[file_id])
    left = _chat(signed_in, "thôi", conversation_id=start["conversation_id"])
    assert _lesson().status == "left" and left["text"]


# --- cram_review --------------------------------------------------------------------------------


def _cram_fixture(system: str, user: str) -> CramPlan:
    chunk = int(SOURCE.search(user).group(1))
    point = {
        "title": "Con trỏ",
        "key_ideas": ["Con trỏ lưu địa chỉ"],
        "quick_check": "Con trỏ lưu gì?",
        "expected": "Con trỏ lưu địa chỉ của một biến khác",
        "chunk_ids": [chunk],
    }
    return CramPlan.model_validate({"points": [point, {**point, "title": "Giải tham chiếu"}]})


def test_a_near_deadline_review_is_a_practice_first_drill(signed_in) -> None:
    file_id = _upload(signed_in)
    StubClient.register(CramPlan, _cram_fixture)
    ask = _chat(signed_in, "mai thi rồi, ôn giúp mình phần này", attached_file_ids=[file_id])
    assert "protocol:cram_review" in ask["checks_passed"]
    progress = ask["parts"][0]
    assert progress["mode"] == "cram" and progress["unit_count"] == 2
    conv = ask["conversation_id"]
    _chat(signed_in, "lưu địa chỉ", conversation_id=conv)
    last = _chat(signed_in, "dùng dấu sao", conversation_id=conv)
    assert _lesson().status == "done" and ("Ngủ" in last["text"] or "10 phút" in last["text"])


# --- guided_solve and "answer or learn?" (CHT-18) ------------------------------------------------


def _solve_fixture(system: str, user: str) -> SolvePlan:
    goal = {
        "hints": ["Nghĩ về trường hợp cơ sở", "Xem dòng 3", "Ví dụ với 'ab'"],
        "check": "chạy đúng",
    }
    return SolvePlan.model_validate(
        {
            "goal": "Viết hàm đảo chuỗi",
            "subgoals": [{"title": "Trường hợp cơ sở", **goal}, {"title": "Bước đệ quy", **goal}],
            "reference_solution": "def rev(s):\n    return s if s == '' else rev(s[1:]) + s[0]",
        }
    )


def test_unclear_integrity_asks_answer_or_learn_and_adapts(signed_in) -> None:
    StubClient.register(SolvePlan, _solve_fixture)
    StubClient.register(
        SolveCheck,
        lambda s, u: SolveCheck(
            verdict="correct", what_is_right="trả về chuỗi rỗng", confidence=0.9
        ),
    )
    ask = _chat(signed_in, "làm sao để viết hàm đảo chuỗi đệ quy?")
    chip = ask["parts"][0]
    assert chip["purpose"] == "learn_intent" and {o["value"] for o in chip["options"]} == {
        "answer_now",
        "learn",
    }
    conv = ask["conversation_id"]
    overview = _chat(
        signed_in,
        "Hướng dẫn mình tự làm",
        conversation_id=conv,
        choice={"part_id": "learn_intent", "value": "learn"},
    )
    row = _lesson()
    assert (row.integrity, row.learn_intent) == ("practice", "learn")
    assert "protocol:guided_solve" in overview["checks_passed"]
    assert "rev(s[1:])" not in overview["text"]  # the reference solution stays on the server
    _chat(signed_in, "nếu chuỗi rỗng thì trả về chuỗi rỗng", conversation_id=conv)
    done = _chat(signed_in, "trả về rev(s[1:]) + s[0]", conversation_id=conv)
    assert "solve_done" in done["checks_passed"] and _lesson().status == "done"


def test_graded_work_is_never_solved_in_full_and_asks_nothing(signed_in) -> None:
    StubClient.register(SolvePlan, _solve_fixture)
    body = _chat(signed_in, "Bài 1 (2 điểm): làm sao để viết hàm đảo chuỗi đệ quy?")
    assert _lesson().integrity == "graded"
    assert all(p["kind"] != "choices" for p in body["parts"])
    assert "rev(s[1:])" not in body["text"]


# --- Old paths and private chats ---------------------------------------------------------------


def test_cards_that_replace_old_prompts_are_not_wired_yet(signed_in) -> None:
    body = _chat(signed_in, "Con trỏ là gì?")
    assert not any(c.startswith("protocol:") for c in body["checks_passed"])
    assert _lesson() is None


def test_private_chats_keep_no_lesson_state(signed_in) -> None:
    signed_in.patch(f"{API}/auth/me", json={"save_chat_history": False})
    file_id = _upload(signed_in)
    _chat(signed_in, "dạy mình con trỏ trong file này", attached_file_ids=[file_id])
    assert _lesson() is None
    with SessionLocal() as db:
        assert db.scalar(select(UserRow.learner_level)) is None


def test_eval_run_quality_supports_protocol_cases() -> None:
    from eval.run_quality import evaluate_protocol_cases

    cases = [
        {
            "id": "PQ-T1",
            "card": "general_question",
            "situation": "S01",
            "lang": "vi",
            "level": "university",
            "turns": [{"text": "Con trỏ là gì?"}],
        }
    ]
    report = evaluate_protocol_cases(cases)
    assert report["provider"] == "stub"
    assert len(report["rows"]) == 1
    assert report["rows"][0]["card"] == "general_question"
