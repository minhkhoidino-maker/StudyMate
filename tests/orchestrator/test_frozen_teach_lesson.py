# FROZEN (2026-11-28, teaching-quality trace for the lead): change only with the lead's OK.
"""The teaching chat after the lead's live test of 2026-11-28 (CHT-14, CHT-17, ACC-12, ADR 0016).

Trace: docs/agents/teaching-trace-2026-11-28.md. An English chat on a Vietnamese chapter got a
"1 part, 2 steps" plan built from four stored terms, the same definitions on every turn, "term?"
questions, Vietnamese answers, a lesson that ended on "turn to the next part", and a level
question under "Plan my week". Each test below locks one fix, offline (stub-based clients):

- every teaching turn goes to the hard tier, and "Why this answer?" names provider and tier;
- the plan sees an outline of the WHOLE file (every page), not only the top search hits;
- an English explanation that names the Vietnamese terms is accepted, not replaced;
- "explain in detail" teaches deeper (not counted as an answer), "next part" goes on;
- no AI: the student is told so plainly, with no definitions posing as a lesson;
- the recap and the revisit task use the lesson's title, never "X: X" or the raw request;
- a plan request gets no level question.
"""

import re

import pytest
from fastapi.testclient import TestClient

from src.ai.llm import LLMError
from src.ai.stub import StubClient
from src.models.schemas import UnitPlan
from tests.orchestrator.protocol_helpers import API, chat, choices, course, lesson_rows, parts

SECTIONS = [
    ("1. KINH TẾ HỌC", "Kinh tế học nghiên cứu cách xã hội quản lý các nguồn lực khan hiếm. "),
    ("2. BÀN TAY VÔ HÌNH", "Bàn tay vô hình của Adam Smith dẫn dắt thị trường qua giá cả. "),
    ("3. CHI PHÍ CƠ HỘI", "Chi phí cơ hội là giá trị của phương án tốt nhất bị bỏ qua. "),
    ("4. THỊ TRƯỜNG", "Thị trường là nơi người mua và người bán gặp nhau để trao đổi. "),
]


def _chapter_docx() -> bytes:
    """A four-page DOCX (manual page breaks, LIB-05), each page starting with its heading."""
    import io

    from docx import Document
    from docx.enum.text import WD_BREAK

    doc = Document()
    for i, (head, body) in enumerate(SECTIONS):
        doc.add_paragraph(head)
        para = doc.add_paragraph(body * 8)
        if i < len(SECTIONS) - 1:
            para.add_run().add_break(WD_BREAK.PAGE)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


TEACH_EN = (
    "Last time we met scarcity. **{term}** (the idea on this slide) explains how people decide "
    "when they cannot have everything. Think of choosing between a movie night and studying: "
    "for example, picking the movie costs you the study time, and that trade-off is exactly "
    "what economists measure. This matters because every family, firm and government makes "
    "such choices every day [chapter.docx, p. 1].\n\n"
    "Why do you think a choice always has a cost, even when you pay no money?"
)


def _plan(system: str, user: str) -> UnitPlan:
    """Two parts of two steps each, built from the passages the plan call was given."""
    ids = [int(i) for i in re.findall(r'<source id="(\d+)"', user)]
    pages = {int(i): int(p) for i, p in re.findall(r'<source id="(\d+)"[^>]* page="(\d+)"', user)}

    def step(n: int, term: str) -> dict:
        cid = ids[n % len(ids)]
        return {
            "title": f"Step about {term}",
            "goal": f"Explain {term}",
            "terms": [
                {
                    "term": term,
                    "definition": f"{term}: an English gloss of the file's definition",
                    "example": "choosing a movie over studying",
                    "page": pages.get(cid, 1),
                    "chunk_id": cid,
                }
            ],
            "example_seed": "a student's evening",
            "check_questions": [
                {"question": f"Why does {term} matter?", "expected_answer": "Because XQZ-HIDDEN"},
                {"question": f"How would you use {term}?", "expected_answer": "By XQZ-HIDDEN"},
            ],
            "chunk_ids": [cid],
            "est_minutes": 10,
        }

    units = [
        {"title": "Economics basics", "goal": "", "sub_units": [step(0, "kinh tế học"),
                                                                step(1, "bàn tay vô hình")]},
        {"title": "Choices and markets", "goal": "Use opportunity cost",
         "sub_units": [step(2, "chi phí cơ hội"), step(3, "thị trường")]},
    ]  # fmt: skip
    return UnitPlan.model_validate(
        {"topic": "Chapter 1: Economics and the economy", "units": units}
    )


class _Recording(StubClient):
    """A stub that logs every prompt with its tier; text turns answer in English."""

    log: list[tuple[str, str, str, str]] = []  # (tier, kind, system, user)
    down = False

    def __init__(self, tier: str) -> None:
        super().__init__()
        self.tier = tier
        self.name = "hard-tier" if tier == "hard" else "stub"

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        _Recording.log.append((self.tier, "text", system, user))
        if _Recording.down:
            raise LLMError("LLM_UNAVAILABLE", "test: every provider is down")
        if json_mode:
            raise LLMError("LLM_UNAVAILABLE", "stub provider has no JSON output")
        term = re.search(r"^- (.+?) \|", user, re.M)
        return TEACH_EN.format(term=term.group(1) if term else "economics")

    def generate_json(self, system: str, user: str, schema):  # type: ignore[override]
        _Recording.log.append((self.tier, f"json:{schema.__name__}", system, user))
        if _Recording.down:
            raise LLMError("LLM_UNAVAILABLE", "test: every provider is down")
        return super().generate_json(system, user, schema)


@pytest.fixture
def clients(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, str, str]]:
    _Recording.log, _Recording.down = [], False
    StubClient.register(UnitPlan, _plan)

    def get_llm(user_key=None, tier: str = "cheap", vision: bool = False) -> _Recording:
        return _Recording("hard" if tier == "hard" else "cheap")

    monkeypatch.setattr("src.chat.service.get_llm", get_llm)
    return _Recording.log


def _start(client: TestClient, text: str = "teach me all about this file") -> tuple[dict, dict]:
    docx = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    res = client.post(f"{API}/files", files={"file": ("chapter.docx", _chapter_docx(), docx)})
    assert res.status_code == 202, res.text
    file_id = res.json()["id"]
    first = chat(client, text, attached_file_ids=[file_id])
    chip = choices(first, "diagnostic")[0]
    second = chat(
        client,
        "I haven't learned it yet",
        conversation_id=first["conversation_id"],
        attached_file_ids=[file_id],
        choice={"part_id": chip["id"], "value": "novice"},
    )
    return first, second


def _card(log, card_line: str) -> list[tuple[str, str, str, str]]:
    return [entry for entry in log if card_line in entry[2]]


PLAN_LINE = "You plan a lesson from a student's own course file"
UNIT_LINE = "You are StudyMate, a patient tutor teaching ONE small step"


def test_every_lesson_turn_goes_to_the_hard_tier_and_says_so(signed_in: TestClient, clients):
    """Plan, teaching turns and free-form requests all run on the hard tier (ADR 0016 update);
    "Why this answer?" gets each call's step, tier and provider (CHT-11)."""
    first, second = _start(signed_in)
    conv = first["conversation_id"]
    chat(signed_in, "explain in detials for me", conversation_id=conv)
    chat(signed_in, "turn to the next part", conversation_id=conv)
    teaching = _card(clients, PLAN_LINE) + _card(clients, UNIT_LINE)
    assert len(_card(clients, PLAN_LINE)) == 1 and len(_card(clients, UNIT_LINE)) == 3
    assert {tier for tier, *_ in teaching} == {"hard"}
    calls = second["ai_calls"]
    assert any(c["step"] == "lesson_unit:teach" and c["tier"] == "hard" for c in calls)
    assert all(c["provider"] and not c["fallback"] for c in calls if c["step"].startswith("less"))


def test_the_plan_sees_an_outline_of_the_whole_file(signed_in: TestClient, clients):
    """ "teach me all about this file": the plan call gets one outline line per page and
    passages from every page, so the plan can cover the whole chapter (trace: 4 terms of p. 1)."""
    _start(signed_in)
    plan_user = _card(clients, PLAN_LINE)[0][3]
    assert "Scope: whole file" in plan_user and "<outline" in plan_user
    for page, (heading, _) in enumerate(SECTIONS, 1):
        assert f"p. {page}: {heading}" in plan_user
    pages = set(re.findall(r'<source id="\d+"[^>]* page="(\d+)"', plan_user))
    assert pages == {"1", "2", "3", "4"}
    view = signed_in.get(f"{API}/chat/conversations/{lesson_rows()[0].conversation_id}/lesson")
    assert [u["title"] for u in view.json()["units"]] == ["Economics basics", "Choices and markets"]


def test_an_english_explanation_naming_vietnamese_terms_is_shown(signed_in: TestClient, clients):
    """English chat, Vietnamese file: the prompt asks for English and the AI's English turn with
    bold Vietnamese terms passes the checks (it used to fall back to the file's definitions)."""
    _, second = _start(signed_in)
    unit_user = _card(clients, UNIT_LINE)[0][3]
    assert "Reply in English." in unit_user
    assert "**kinh tế học**" in second["text"] and "Why do you think" in second["text"]
    assert "lesson_unit:first" in second["checks_passed"]
    assert parts(second, "term_block")[0]["terms"][0]["term"] == "kinh tế học"
    assert "an English gloss" not in second["text"]  # definitions stay in the key-terms box


def test_go_to_a_vietnamese_step_title_keeps_english(signed_in: TestClient, clients):
    """ "Go to: bàn tay vô hình" from the lesson tab names a step: the reply stays English."""
    first, _ = _start(signed_in)
    chat(
        signed_in,
        "Go to: bàn tay vô hình",
        conversation_id=first["conversation_id"],
        choice={"part_id": "tree", "value": "u1.s2"},
    )
    assert "Reply in English." in _card(clients, UNIT_LINE)[-1][3]


def test_explain_in_detail_goes_deeper_and_is_not_an_answer(signed_in: TestClient, clients):
    """English and Vietnamese "explain more": a deeper turn on the same step; the attempt count
    of the step does not move (trace: the same definition came back twice)."""
    first, _ = _start(signed_in)
    conv = first["conversation_id"]
    chat(signed_in, "explain in detials for me", conversation_id=conv)
    vi = chat(signed_in, "bạn có thể giải thích kĩ hơn được không", conversation_id=conv)
    firsts = [e for e in _card(clients, UNIT_LINE) if "<previous_answer>" not in e[3]]
    turns = [re.search(r"Turn: (\w+)", e[3]).group(1) for e in firsts]
    assert turns == ["teach", "deeper", "deeper"]  # (the stub's English answer is rewritten once)
    assert "Reply in Vietnamese." in firsts[-1][3]
    row = lesson_rows(conv)[0]
    assert not row.attempts and (row.current_unit, row.current_sub_unit) == (1, 1)
    assert "lesson_turn:deeper" in vi["checks_passed"]


def test_next_part_moves_on_instead_of_ending_the_lesson(signed_in: TestClient, clients):
    """ "turn to the next part" in part 1: the lesson goes to part 2, step 1 (trace: it ended)."""
    first, _ = _start(signed_in)
    res = chat(signed_in, "turn to the next part", conversation_id=first["conversation_id"])
    progress = parts(res, "unit_progress")[0]
    assert (progress["unit_index"], progress["sub_unit_index"]) == (2, 1)
    assert lesson_rows(first["conversation_id"])[0].status == "active"
    assert "lesson_done" not in res["checks_passed"]


def test_without_ai_the_student_is_told_so_and_gets_no_fake_lesson(signed_in: TestClient, clients):
    """Every provider down during a lesson: a plain "the AI is not available" with a retry
    chip; never the file's definitions dressed up as teaching, never a "term?" question."""
    first, second = _start(signed_in)
    _Recording.down = True
    res = chat(signed_in, "next step", conversation_id=first["conversation_id"])
    assert "AI is not available" in res["text"] and res["quick_replies"] == ["Try again"]
    assert "gloss" not in res["text"] and not re.search(r"^\S+( \S+){0,3}\?$", res["text"], re.M)
    assert "lesson_unit:unavailable" in res["checks_passed"]
    _Recording.down = False
    again = chat(signed_in, "Try again", conversation_id=first["conversation_id"])
    assert "Why do you think" in again["text"]


def test_the_recap_and_the_revisit_use_the_lesson_title(signed_in: TestClient, clients):
    """The end of the lesson: no "X: X" recap line, and the revisit task is named after the
    plan's title, not after "teach me all about this file"."""
    first, _ = _start(signed_in)
    conv = first["conversation_id"]
    done = None
    for _ in range(6):
        done = chat(signed_in, "next", conversation_id=conv)
        if "lesson_done" in done["checks_passed"]:
            break
    assert done is not None and "lesson_done" in done["checks_passed"]
    recap = "**Economics basics**: Step about kinh tế học, Step about bàn tay vô hình"
    assert recap in done["text"]
    assert not re.search(r"\*\*(.+?)\*\*: \1\s*$", done["text"], re.M)
    task = parts(done, "revisit_offer")[0]["card"]["payload"]["tasks"][0]["title"]
    assert task == "Review: Chapter 1: Economics and the economy"


def test_a_plan_request_gets_no_level_question(signed_in: TestClient, clients):
    """ "Plan my week around ..." with a university course code: a plan preview and no
    "I think you're at university level" question (level checks only where teaching starts)."""
    course(signed_in, "CSC10014", "Computational Thinking")
    res = chat(signed_in, "Plan my week around Week 4 problem set")
    assert res["route"] == "planner"
    assert not choices(res, "level") and "level" not in res["text"].lower()
    assert signed_in.get(f"{API}/auth/me").json()["learner_level"] is None
