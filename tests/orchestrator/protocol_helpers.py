"""Shared helpers for the Phase 2 acceptance tests (CHT-14, CHT-17, CHT-18, ACC-12, LIB-14,
LIB-15). Written by Agent 3 before the code exists; the tests that use them are frozen.

How a test sees which card ran: every AI call of the request goes through `RecordingLLM` (the
offline stub plus a log of the prompts). A card is "used" when the first line of one of its
prompt files (`src/ai/prompts/protocols/`) appears in a recorded prompt. With the stub, JSON
calls without a registered fixture fail (LLMError) and the card's fallback answers; the attempt is
still recorded, which is what these tests read.
"""

import re
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.ai import llm as llm_module
from src.ai.llm import load_prompt
from src.ai.stub import StubClient
from src.db import SessionLocal

API = "/api/v1"

# Which prompt files belong to which card (docs/agents/agent1/protocols/*.md)
CARD_PROMPTS: dict[str, tuple[str, ...]] = {
    "general_question": ("general_question",),
    "file_lesson": ("lesson_plan", "lesson_unit", "unit_quiz"),
    "cram_review": ("cram_plan", "cram_turn"),
    "guided_solve": ("solve_plan", "solve_turn", "solve_check"),
    "support_stressed": ("support_stressed",),
    "schedule_interview": ("schedule_interview",),
    "offer_revisit": ("offer_revisit",),
    "infer_level": ("infer_level",),
    "exam_grade_essay": ("exam_grade_essay",),
    "exam_supervise": ("exam_supervise",),
}
_LEVEL_BLOCK = re.compile(r"<!-- level: \w+ -->.*?<!-- /level -->", re.S)
_LEVEL_ONE = r"<!-- level: {level} -->(.*?)<!-- /level -->"
_COMMENT = re.compile(r"<!--.*?-->", re.S)


def _first_line(text: str) -> str:
    return next(line.strip() for line in text.splitlines() if line.strip())[:60]


def prompt_marker(name: str) -> str:
    """The first line of a prompt's body, as the model sees it (level blocks and comments
    removed). Works for kept prompts too (`answer_with_sources`, `guided_tutor`)."""
    try:
        text = load_prompt(f"protocols/{name}")
    except FileNotFoundError:
        text = load_prompt(name)
    return _first_line(_COMMENT.sub("", _LEVEL_BLOCK.sub("", text)))


def level_marker(card_prompt: str, level: str) -> str:
    """The first line of one level block of a card prompt (e.g. the primary block)."""
    text = load_prompt(f"protocols/{card_prompt}")
    match = re.search(_LEVEL_ONE.format(level=level), text, re.S)
    assert match, f"{card_prompt} has no {level} block"
    return _first_line(_COMMENT.sub("", match[1]))


class RecordingLLM(StubClient):
    """The offline stub that logs every prompt: (kind, system, user)."""

    calls: list[tuple[str, str, str]] = []

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        RecordingLLM.calls.append(("text", system, user))
        return super()._raw_text(system, user, json_mode)

    def generate_json(self, system: str, user: str, schema):  # type: ignore[override]
        RecordingLLM.calls.append((f"json:{schema.__name__}", system, user))
        return super().generate_json(system, user, schema)


@pytest.fixture
def recorder(monkeypatch) -> list[tuple[str, str, str]]:
    """Every module that imported `get_llm` gets the recording stub (also modules added later,
    and a `tier=` keyword when the hard/cheap tiers are built)."""
    RecordingLLM.calls = []
    original = llm_module.get_llm

    def fake(*args: Any, **kwargs: Any) -> RecordingLLM:
        return RecordingLLM()

    for name, module in list(sys.modules.items()):
        if name.startswith("src") and getattr(module, "get_llm", None) is original:
            monkeypatch.setattr(module, "get_llm", fake)
    return RecordingLLM.calls


def used(calls: list[tuple[str, str, str]], card: str) -> bool:
    """True when one of the card's prompts was sent (system or user side)."""
    markers = [prompt_marker(p) for p in CARD_PROMPTS[card]]
    return any(m in system or m in user for _, system, user in calls for m in markers)


def used_prompt(calls: list[tuple[str, str, str]], prompt: str) -> bool:
    marker = prompt_marker(prompt)
    return any(marker in system or marker in user for _, system, user in calls)


def card_calls(calls: list[tuple[str, str, str]], card: str) -> list[tuple[str, str, str]]:
    markers = [prompt_marker(p) for p in CARD_PROMPTS[card]]
    return [c for c in calls if any(m in c[1] or m in c[2] for m in markers)]


# --- Data set-up through the normal API -------------------------------------------------------


def course(client: TestClient, code: str = "CSC10014", name: str = "Lập trình") -> int:
    res = client.post(f"{API}/courses", json={"code": code, "name": name})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def task(
    client: TestClient,
    course_id: int,
    title: str,
    hours: float,
    type_: str = "exam",
    est_hours: float = 4,
    priority: str = "normal",
) -> int:
    deadline = (datetime.now(UTC) + timedelta(hours=hours)).isoformat()
    body = {
        "course_id": course_id,
        "title": title,
        "type": type_,
        "deadline": deadline,
        "est_hours": est_hours,
        "priority": priority,
    }
    res = client.post(f"{API}/tasks", json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def upload(
    client: TestClient,
    name: str,
    data: str | bytes,
    mime: str = "text/plain",
    course_id: int | None = None,
) -> int:
    raw = data.encode() if isinstance(data, str) else data
    form = {"course_id": str(course_id)} if course_id else None
    res = client.post(f"{API}/files", files={"file": (name, raw, mime)}, data=form)
    assert res.status_code == 202, res.text
    file = client.get(f"{API}/files/{res.json()['id']}").json()
    assert file["status"] == "ready", file
    return file["id"]


def chat(client: TestClient, text: str, **body: Any) -> dict:
    res = client.post(f"{API}/chat", json={"text": text, **body})
    assert res.status_code == 200, res.text
    return res.json()


def parts(response: dict, kind: str) -> list[dict]:
    return [p for p in response.get("parts") or [] if p.get("kind") == kind]


def choices(response: dict, purpose: str) -> list[dict]:
    return [p for p in parts(response, "choices") if p.get("purpose") == purpose]


def cards(response: dict) -> list[dict]:
    """Every confirm card of an answer: Response.action and action / revisit parts."""
    found = [response["action"]] if response.get("action") else []
    found += [p["card"] for p in parts(response, "action")]
    found += [p["card"] for p in parts(response, "revisit_offer")]
    return found


def labels(response: dict) -> list[str]:
    found = list(response.get("quick_replies") or [])
    for part in parts(response, "choices"):
        found += [o["label"] for o in part["options"]]
    return found


# --- Data the tests check -------------------------------------------------------------------------

LECTURE = (
    "Chương 3: Đa hình. Đa hình (polymorphism) cho phép một lời gọi hàm chạy cách cài đặt khác "
    "nhau tùy theo kiểu của đối tượng. Ví dụ: lớp Animal có hàm speak(), lớp Dog và Cat ghi đè "
    "speak(). Hàm ảo (virtual function) là cơ chế để C++ chọn đúng hàm lúc chạy. "
) * 12
SOCKET_LECTURE = (
    "Bài giảng tuần 6: socket UDP. Hàm recvfrom nhận một gói tin và địa chỉ người gửi. "
    "Hàm sendto gửi một gói tin tới một địa chỉ. UDP không bảo đảm thứ tự hay việc gói tin tới. "
) * 10
DEMO_PY = (
    "import socket\n\n\n"
    "def make_socket(port):\n"
    "    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
    '    sock.bind(("0.0.0.0", port))\n'
    "    return sock\n\n\n"
    "def receive(sock):\n"
    "    data, addr = sock.recvfrom(1024)\n"
    "    return data.decode(), addr\n"
)
GUIDE_MD = '# Message format\n\nEach UDP message is JSON: {"type": "chat", "text": "..."}.\n' * 6

# Strings that must never reach the browser (CHT-17, CHT-18): each fixture below hides one
HIDDEN = (
    "EXPECTED-7Q",
    "MISCONCEPTION-7Q",
    "SEED-7Q",
    "QUIZANSWER-7Q",
    "REFSOL-7Q",
    "HINT3-7Q",
)


def source_ids(user: str) -> list[int]:
    return [int(i) for i in re.findall(r'<source id="(\d+)"', user)]


def register_plans() -> None:
    """Valid plans built from the passages the model was given, each hiding a marker."""
    from src.models.schemas import (
        CheckQuestion,
        QuestionType,
        QuizItem,
        SolvePlan,
        SubGoal,
        SubUnit,
        Unit,
        UnitPlan,
        UnitQuiz,
        UnitTerm,
    )

    def unit_plan(system: str, user: str) -> UnitPlan:
        ids = source_ids(user) or [1]
        term = UnitTerm(
            term="đa hình",
            definition="một lời gọi hàm chạy cách cài đặt khác nhau",
            example="Dog.speak()",
            page=1,
            chunk_id=ids[0],
        )
        sub = SubUnit(
            title="Đa hình là gì",
            goal="hiểu đa hình",
            terms=[term],
            example_seed="SEED-7Q",
            check_questions=[
                CheckQuestion(question="Đa hình là gì?", expected_answer="EXPECTED-7Q đa hình")
            ],
            misconceptions=["MISCONCEPTION-7Q"],
            chunk_ids=ids[:1],
            est_minutes=15,
        )
        return UnitPlan(
            topic="Đa hình", units=[Unit(title="Đa hình", goal="đa hình", sub_units=[sub])]
        )

    def unit_quiz(system: str, user: str) -> UnitQuiz:
        ids = source_ids(user) or [1]
        item = QuizItem(
            type=QuestionType.true_false,
            text="Đa hình dùng hàm ảo trong C++.",
            answer="true",
            explanation="QUIZANSWER-7Q",
            chunk_id=ids[0],
            term="đa hình",
        )
        return UnitQuiz(items=[item, item.model_copy(update={"text": "Hàm ảo chọn hàm lúc chạy."})])

    def solve_plan(system: str, user: str) -> SolvePlan:
        ids = source_ids(user)
        goals = [
            SubGoal(
                title=f"Bước {i}",
                concepts=["recvfrom"],
                refs=ids[:1],
                hints=["gợi ý 1", "gợi ý 2", "HINT3-7Q"],
                check="chạy được",
                est_minutes=15,
            )
            for i in (1, 2, 3)
        ]
        return SolvePlan(goal="module UDP", subgoals=goals, reference_solution="REFSOL-7Q code")

    StubClient.register(UnitPlan, unit_plan)
    StubClient.register(UnitQuiz, unit_quiz)
    StubClient.register(SolvePlan, solve_plan)


def assert_nothing_hidden(*payloads: Any) -> None:
    """No server-only text in anything the browser received (message-parts.md section 3)."""
    import json

    blob = json.dumps(payloads, ensure_ascii=False, default=str)
    leaked = [h for h in HIDDEN if h in blob]
    assert leaked == [], f"server-only text reached the browser: {leaked}"
    for field in ("expected_answer", "misconceptions", "example_seed", "reference_solution"):
        assert f'"{field}"' not in blob, field


def counts() -> dict[str, int]:
    """Rows the chat must never change without a confirm card (AGENTS.md 6.9)."""
    from src.models.tables import (
        CourseRow,
        ExamRow,
        FreeSlotRow,
        StudyPlanRow,
        StudySessionRow,
        TaskRow,
    )

    with SessionLocal() as db:
        accepted = select(StudyPlanRow.id).where(StudyPlanRow.accepted.is_(True))
        return {
            "tasks": db.scalar(select(func.count()).select_from(TaskRow)),
            "courses": db.scalar(select(func.count()).select_from(CourseRow)),
            "exams": db.scalar(select(func.count()).select_from(ExamRow)),
            "slots": db.scalar(select(func.count()).select_from(FreeSlotRow)),
            "accepted_plans": db.scalar(select(func.count()).select_from(accepted.subquery())),
            "accepted_sessions": db.scalar(
                select(func.count())
                .select_from(StudySessionRow)
                .where(StudySessionRow.plan_id.in_(accepted))
            ),
        }


def lesson_rows(conversation_id: int | None = None) -> list:
    from src.models.tables import LessonStateRow

    with SessionLocal() as db:
        query = select(LessonStateRow)
        if conversation_id is not None:
            query = query.where(LessonStateRow.conversation_id == conversation_id)
        return list(db.scalars(query))


Fixture = Callable[[str, str], Any]
