# FROZEN (CHT-02, ADR 0019, lead's bug report 2026-11-29): change only with the lead's OK.
# Changed by ADR 0020 / D24 item 8 (2026-12-12): the confirm card became the butler's plan in
# words; the guarantees stay: one change, never the whole plan for an edit, nothing written
# before the student's yes.
"""On the schedule page "đổi ngày lab 3 sang thứ 6" plans ONE session move. It is never a new
plan of every task, and nothing is written until the student says yes."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.core.config import get_settings
from src.models.schemas import ChatActionOp, ChatTaskIntent
from tests.orchestrator.protocol_helpers import API, chat, course, task

LAB = "Lab 3"


def _now() -> datetime:
    return datetime.now(ZoneInfo(get_settings().APP_TIMEZONE))


def _today() -> date:
    return _now().date()


@pytest.fixture
def planned(signed_in: TestClient) -> dict:
    """Two tasks, a saved plan with sessions, and the sessions as the API shows them."""
    oop = course(signed_in, "CSC10003", "OOP")
    lab = task(signed_in, oop, LAB, hours=10 * 24, type_="lab", est_hours=4)
    task(signed_in, oop, "Báo cáo OOP", hours=9 * 24, type_="assignment", est_hours=3)
    assert signed_in.post(f"{API}/plans/generate", json={}).status_code == 200
    sessions = signed_in.get(f"{API}/plans/current").json()["sessions"]
    mine = [s for s in sessions if s["task_id"] == lab]
    assert mine, "the lab has no session to move"
    busy = {s["on_date"] for s in sessions}
    free_day = next(
        _today() + timedelta(days=n)
        for n in range(3, 9)
        if (_today() + timedelta(days=n)).isoformat() not in busy
    )
    return {"lab": lab, "session": mine[0], "day": free_day}


def _state(client: TestClient) -> tuple:
    tasks = client.get(f"{API}/tasks").json()
    sessions = client.get(f"{API}/plans/current").json()["sessions"]
    return (
        sorted((t["id"], t["deadline"], t["priority"], t["status"]) for t in tasks),
        sorted((s["id"], s["on_date"], s["start"], s["end"], s["status"]) for s in sessions),
    )


def _ai_says(**fields) -> None:
    StubClient.register(ChatTaskIntent, lambda system, user: ChatTaskIntent(**fields))


def _planned(client: TestClient, res: dict) -> list[dict]:
    """The butler actions waiting for the student's yes in this chat."""
    actions = client.get(
        f"{API}/butler/actions", params={"conversation_id": res["conversation_id"]}
    ).json()
    return [a for a in actions if a["status"] == "planned"]


@pytest.mark.parametrize(
    "text",
    ["đổi ngày lab 3 sang thứ 6", "reschedule my lab 3 session to tomorrow at 9am"],
)
def test_schedule_page_move_is_one_planned_move_not_a_plan(signed_in, planned, text: str):
    session = planned["session"]
    _ai_says(
        op=ChatActionOp.session_move,
        task_id=planned["lab"],
        session_id=session["id"],
        on_date=planned["day"],
        start=time(9, 0),
    )
    before = _state(signed_in)
    res = chat(signed_in, text, page_context="schedule")
    assert res["route"] == "planner" and "butler_plan" in res["checks_passed"], res
    assert res.get("action") is None
    (move,) = _planned(signed_in, res)
    assert move["action"] == "session.move" and move["args"]["session_id"] == session["id"]
    assert move["args"]["on_date"] == planned["day"].isoformat()
    assert move["args"]["start"] == "09:00:00"
    assert _state(signed_in) == before  # nothing written before the yes


def test_free_start_is_found_by_code(signed_in, planned):
    _ai_says(
        op=ChatActionOp.session_move,
        task_id=planned["lab"],
        session_id=planned["session"]["id"],
        on_date=planned["day"],
    )
    res = chat(signed_in, "đổi ngày lab 3 sang thứ 6", page_context="schedule")
    (move,) = _planned(signed_in, res)
    assert move["args"]["on_date"] == planned["day"].isoformat()
    assert move["args"]["start"] and move["args"]["end"]


def test_id_not_in_the_students_list_is_rejected(signed_in, planned):
    _ai_says(
        op=ChatActionOp.session_move, session_id=987654, task_id=987654, on_date=planned["day"]
    )
    before = _state(signed_in)
    res = chat(signed_in, "đổi ngày lab 3 sang thứ 6", page_context="schedule")
    assert _planned(signed_in, res) == [] and res["text"]  # one short question, no plan
    assert _state(signed_in) == before


def test_clash_asks_a_question_and_plans_nothing(signed_in, planned):
    # 03:00 is outside the planner's default free time (06:00 on): a clash, not a plan
    _ai_says(
        op=ChatActionOp.session_move,
        task_id=planned["lab"],
        session_id=planned["session"]["id"],
        on_date=planned["day"],
        start=time(3, 0),
    )
    res = chat(signed_in, "đổi ngày lab 3 sang thứ 6 lúc 3h sáng", page_context="schedule")
    assert _planned(signed_in, res) == [] and "?" in res["text"]


def test_deadline_in_the_past_is_not_planned(signed_in, planned):
    _ai_says(op=ChatActionOp.task_deadline, task_id=planned["lab"], deadline=_now() - timedelta(1))
    res = chat(signed_in, "dời hạn lab 3 sang hôm qua", page_context="schedule")
    assert _planned(signed_in, res) == []


def test_task_deadline_and_done_are_planned_edits(signed_in, planned):
    _ai_says(op=ChatActionOp.task_deadline, task_id=planned["lab"], deadline=_now() + timedelta(20))
    res = chat(signed_in, "gia hạn lab 3 thêm 10 ngày", page_context="schedule")
    (edit,) = _planned(signed_in, res)
    assert edit["action"] == "task.edit" and edit["args"]["patch"]["deadline"]
    chat(signed_in, "không", page_context="schedule", conversation_id=res["conversation_id"])
    StubClient.clear()
    _ai_says(op=ChatActionOp.task_done, task_id=planned["lab"])
    res = chat(signed_in, "lab 3 xong rồi", page_context="schedule")
    (edit,) = _planned(signed_in, res)
    assert edit["args"]["patch"] == {"status": "done"}


def test_ai_question_is_shown_when_item_is_unclear(signed_in, planned):
    _ai_says(op=ChatActionOp.session_move, question="Bạn muốn dời buổi nào?")
    res = chat(signed_in, "đổi ngày giúp mình", page_context="schedule")
    assert _planned(signed_in, res) == [] and "Bạn muốn dời buổi nào?" in res["text"]


def test_plan_request_plans_the_week_again(signed_in, planned):
    _ai_says(op=ChatActionOp.session_move, task_id=planned["lab"])  # must not even be asked
    res = chat(signed_in, "lập kế hoạch tuần này", page_context="schedule")
    assert [a["action"] for a in _planned(signed_in, res)] == ["plan.refresh"]


def test_rules_still_read_a_deadline_change(signed_in, planned):
    res = chat(signed_in, "dời hạn lab 3 sang thứ 7", page_context="schedule")
    assert [a["action"] for a in _planned(signed_in, res)] == ["task.edit"]


def test_edit_words_never_end_in_a_whole_plan(signed_in, planned):
    res = chat(signed_in, "đổi ngày lab 3 sang thứ 6", page_context="schedule")
    assert res["route"] == "planner"
    assert "plan.refresh" not in [a["action"] for a in _planned(signed_in, res)]
