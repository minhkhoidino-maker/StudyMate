# FROZEN (CHT-02, ADR 0019, lead's bug report 2026-11-29): change only with the lead's OK.
"""On the schedule page "đổi ngày lab 3 sang thứ 6" moves ONE session as a draft card. It is never
the plan preview of every task, and nothing is written until the student presses Save."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.core.config import get_settings
from src.models.schemas import ChatActionOp, ChatTaskIntent
from tests.orchestrator.protocol_helpers import API, cards, chat, counts, course, task

LAB = "Lab 3"


def _now() -> datetime:
    return datetime.now(ZoneInfo(get_settings().APP_TIMEZONE))


def _today() -> date:
    return _now().date()


@pytest.fixture
def planned(signed_in: TestClient) -> dict:
    """Two tasks, a saved (accepted) plan with sessions, and the sessions as the API shows them."""
    oop = course(signed_in, "CSC10003", "OOP")
    lab = task(signed_in, oop, LAB, hours=10 * 24, type_="lab", est_hours=4)
    task(signed_in, oop, "Báo cáo OOP", hours=9 * 24, type_="assignment", est_hours=3)
    plan = signed_in.post(f"{API}/plans/generate", json={}).json()
    assert signed_in.post(f"{API}/plans/{plan['id']}/accept").status_code == 200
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


@pytest.mark.parametrize(
    "text",
    ["đổi ngày lab 3 sang thứ 6", "reschedule my lab 3 session to tomorrow at 9am"],
)
def test_schedule_page_move_is_a_draft_not_a_plan(signed_in, planned, text: str):
    session = planned["session"]
    _ai_says(
        op=ChatActionOp.session_move,
        task_id=planned["lab"],
        session_id=session["id"],
        on_date=planned["day"],
        start=time(9, 0),
    )
    before, rows = _state(signed_in), counts()
    res = chat(signed_in, text, page_context="schedule")
    assert res["route"] == "planner"
    assert {c["type"] for c in cards(res)} == {"schedule_draft"}, res
    assert res["action"]["type"] != "plan_preview"
    draft = res["action"]["payload"]
    assert draft["op"] == "session_move"
    assert draft["session_id"] == session["id"] and draft["task_id"] == planned["lab"]
    patch = draft["session_patch"]
    assert patch["on_date"] == planned["day"].isoformat() and patch["start"] == "09:00:00"
    assert LAB in res["text"] and len(res["text"].splitlines()) == 1
    assert _state(signed_in) == before and counts() == rows  # nothing written until Save


def test_free_start_is_found_by_code(signed_in, planned):
    _ai_says(
        op=ChatActionOp.session_move,
        task_id=planned["lab"],
        session_id=planned["session"]["id"],
        on_date=planned["day"],
    )
    res = chat(signed_in, "đổi ngày lab 3 sang thứ 6", page_context="schedule")
    patch = res["action"]["payload"]["session_patch"]
    assert patch["on_date"] == planned["day"].isoformat() and patch["start"] and patch["end"]


def test_id_not_in_the_students_list_is_rejected(signed_in, planned):
    _ai_says(
        op=ChatActionOp.session_move, session_id=987654, task_id=987654, on_date=planned["day"]
    )
    before = _state(signed_in)
    res = chat(signed_in, "đổi ngày lab 3 sang thứ 6", page_context="schedule")
    assert cards(res) == [] and res["text"]  # one short question, no card, no plan
    assert _state(signed_in) == before


def test_clash_asks_a_question_and_gives_no_card(signed_in, planned):
    # 03:00 is outside the planner's default free time (06:00 on): a clash, not a plan
    _ai_says(
        op=ChatActionOp.session_move,
        task_id=planned["lab"],
        session_id=planned["session"]["id"],
        on_date=planned["day"],
        start=time(3, 0),
    )
    res = chat(signed_in, "đổi ngày lab 3 sang thứ 6 lúc 3h sáng", page_context="schedule")
    assert cards(res) == [] and "?" in res["text"]


def test_deadline_in_the_past_is_not_drafted(signed_in, planned):
    _ai_says(op=ChatActionOp.task_deadline, task_id=planned["lab"], deadline=_now() - timedelta(1))
    res = chat(signed_in, "dời hạn lab 3 sang hôm qua", page_context="schedule")
    assert cards(res) == []


def test_task_deadline_and_done_become_drafts(signed_in, planned):
    _ai_says(op=ChatActionOp.task_deadline, task_id=planned["lab"], deadline=_now() + timedelta(20))
    res = chat(signed_in, "gia hạn lab 3 thêm 10 ngày", page_context="schedule")
    assert res["action"]["type"] == "schedule_draft"
    assert res["action"]["payload"]["task_patch"]["deadline"]
    StubClient.clear()
    _ai_says(op=ChatActionOp.task_done, task_id=planned["lab"])
    res = chat(signed_in, "lab 3 xong rồi", page_context="schedule")
    assert res["action"]["payload"]["task_patch"] == {"status": "done"}


def test_ai_question_is_shown_when_item_is_unclear(signed_in, planned):
    _ai_says(op=ChatActionOp.session_move, question="Bạn muốn dời buổi nào?")
    res = chat(signed_in, "đổi ngày giúp mình", page_context="schedule")
    assert cards(res) == [] and res["text"] == "Bạn muốn dời buổi nào?"


def test_plan_request_still_previews_a_plan(signed_in, planned):
    _ai_says(op=ChatActionOp.session_move, task_id=planned["lab"])  # must not even be asked
    res = chat(signed_in, "lập kế hoạch tuần này", page_context="schedule")
    assert res["action"]["type"] == "plan_preview"
    assert chat(signed_in, "plan my week")["action"]["type"] == "plan_preview"


def test_offline_rules_still_work_without_the_ai(signed_in, planned):
    res = chat(signed_in, "dời hạn lab 3 sang thứ 7", page_context="schedule")
    assert res["action"]["type"] == "task_update"  # the old confirm card, from the rules


def test_edit_words_never_end_in_a_plan_when_offline(signed_in, planned):
    res = chat(signed_in, "đổi ngày lab 3 sang thứ 6", page_context="schedule")
    assert res["route"] == "planner"
    assert (res.get("action") or {}).get("type") != "plan_preview"
