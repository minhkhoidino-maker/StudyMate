"""Chat actions on tasks and sessions (CHT-02, ADR 0008): rules, matching, confirm cards."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai.stub import StubClient
from src.db import SessionLocal
from src.models.schemas import ChatActionOp, ChatTaskIntent, Priority, RouteDecision
from src.models.tables import RequestLogRow, TaskRow
from src.planner.chat_actions import detect_intent, looks_like_action, match_tasks

API = "/api/v1"
NOW = datetime(2026, 11, 20, 18, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))


@pytest.mark.parametrize(
    "text,op",
    [
        ("lab 3 xong rồi", ChatActionOp.task_done),
        ("Mình đã nộp báo cáo OOP", ChatActionOp.task_done),
        ("I'm done with lab 3", ChatActionOp.task_done),
        ("dời hạn lab 3 sang thứ 7", ChatActionOp.task_deadline),
        ("extend the report deadline to Monday", ChatActionOp.task_deadline),
        ("đặt lab 3 là ưu tiên cao", ChatActionOp.task_priority),
        ("xóa task lab 3", ChatActionOp.task_delete),
        ("delete the OOP report task", ChatActionOp.task_delete),
        ("tối nay bận, dời buổi học sang mai", ChatActionOp.session_move),
        ("bỏ buổi học tối nay", ChatActionOp.session_skip),
        ("skip tonight's session", ChatActionOp.session_skip),
        ("tuần này mình học được bao nhiêu?", ChatActionOp.progress),
        ("how much did I study this week?", ChatActionOp.progress),
        ("how to delete a node in a BST", None),
        ("giải thích đệ quy", None),
        ("Lab OOP nộp thứ 6, 4 tiếng", None),  # a new task, not an action
    ],
)
def test_detect_intent_rules(text: str, op: ChatActionOp | None) -> None:
    intent = detect_intent(text, NOW)
    assert (intent.op if intent else None) == op


def test_rules_read_the_new_values() -> None:
    deadline = detect_intent("dời hạn lab 3 sang thứ 7", NOW)
    assert deadline.target == "dời hạn lab 3"
    assert deadline.deadline == datetime(2026, 11, 21, 23, 59, tzinfo=NOW.tzinfo)
    move = detect_intent("tối nay bận, dời buổi học sang mai", NOW)
    assert move.on_date == NOW.date() + timedelta(days=1)
    assert detect_intent("set lab 3 to low priority", NOW).priority == Priority.low
    assert looks_like_action("bỏ luôn lab 3 đi") and not looks_like_action("lab 3 xong rồi")


def _task(id_: int, title: str, course: int = 1) -> TaskRow:
    return TaskRow(id=id_, user_id=1, course_id=course, title=title)


def test_match_tasks_keeps_ties_for_the_picker() -> None:
    tasks = [_task(1, "Lab 3 linked lists"), _task(2, "Lab 4 trees", 2), _task(3, "Report", 2)]
    assert [t.id for t in match_tasks("lab 3 xong rồi", tasks, {})] == [1]
    assert [t.id for t in match_tasks("lab xong rồi", tasks, {})] == [1, 2]
    assert [t.id for t in match_tasks("bài OOP", tasks, {1: "OOP"})] == [1]
    assert match_tasks("xong rồi", tasks, {}) == []


# --- Through the chat API ---


def _soon(days: int) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def _setup(client: TestClient, titles: tuple[str, ...] = ("Lab 3", "Lab 4")) -> list[int]:
    cid = client.post(f"{API}/courses", json={"code": "OOP", "name": "OOP"}).json()["id"]
    week = [
        {"kind": "free", "weekday": d, "start": "06:00:00", "end": "23:00:00"} for d in range(7)
    ]
    assert client.put(f"{API}/free-slots/weekly", json=week).status_code == 200
    ids = []
    for i, title in enumerate(titles):
        body = {"course_id": cid, "title": title, "type": "lab", "deadline": _soon(6 + i)}
        ids.append(client.post(f"{API}/tasks", json=body).json()["id"])
    return ids


def _plan(client: TestClient) -> list[dict]:
    plan_id = client.post(f"{API}/plans/generate", json={}).json()["id"]
    client.post(f"{API}/plans/{plan_id}/accept")
    return client.get(f"{API}/plans/current").json()["sessions"]


def _chat(client: TestClient, text: str) -> dict:
    res = client.post(f"{API}/chat", json={"text": text})
    assert res.status_code == 200, res.text
    return res.json()


def _llm_calls() -> int:
    with SessionLocal() as db:
        return sum(r.llm_calls for r in db.scalars(select(RequestLogRow)))


def test_done_gives_a_confirm_card_and_changes_nothing(signed_in: TestClient) -> None:
    lab3, _ = _setup(signed_in)
    body = _chat(signed_in, "lab 3 xong rồi")
    assert body["route"] == "planner"
    card = body["action"]
    assert card["type"] == "task_update"
    assert card["payload"]["task"]["id"] == lab3
    assert card["payload"]["changes"] == {"status": "done"}
    assert "needs_confirm" in body["checks_passed"]
    # ADR 0019: the AI reads the message first (one call, unavailable with the stub), so the
    # rules answer as the offline fallback
    assert _llm_calls() <= 1
    assert signed_in.get(f"{API}/tasks").json()[0]["status"] == "todo"  # only the button saves


def test_ambiguous_task_gets_a_picker(signed_in: TestClient) -> None:
    _setup(signed_in)
    card = _chat(signed_in, "lab xong rồi")["action"]
    assert card["type"] == "task_pick"
    options = card["payload"]["options"]
    assert [o["card"]["type"] for o in options] == ["task_update", "task_update"]
    assert "Lab 3" in options[0]["label"] and "Lab 4" in options[1]["label"]


def test_deadline_card_and_past_deadline(signed_in: TestClient) -> None:
    _setup(signed_in)
    day = datetime.now(UTC) + timedelta(days=10)
    card = _chat(signed_in, f"dời hạn lab 3 sang {day:%d/%m/%Y}")["action"]
    assert card["payload"]["changes"]["deadline"].startswith(f"{day:%Y-%m-%d}T23:59")
    past = datetime.now(UTC) - timedelta(days=3)
    body = _chat(signed_in, f"dời hạn lab 3 sang {past:%d/%m/%Y}")
    assert body["action"] is None and "Hạn mới" in body["text"]


def test_delete_card_counts_future_sessions(signed_in: TestClient) -> None:
    lab3, _ = _setup(signed_in)
    sessions = _plan(signed_in)
    body = _chat(signed_in, "xóa task lab 3")
    card = body["action"]
    assert card["type"] == "task_delete"
    assert card["payload"]["sessions"] == sum(1 for s in sessions if s["task_id"] == lab3)
    assert "hoàn tác" in body["text"]


def test_move_session_proposes_a_time_the_api_accepts(signed_in: TestClient) -> None:
    _setup(signed_in, ("Lab 3",))
    first = _plan(signed_in)[0]
    target = datetime.fromisoformat(first["on_date"]) + timedelta(days=2)
    body = _chat(signed_in, f"dời buổi học sang {target:%d/%m/%Y}")
    card = body["action"]
    assert card["type"] == "session_change"
    assert card["payload"]["session"]["id"] == first["id"]
    move = card["payload"]["move"]
    assert move["on_date"] == f"{target:%Y-%m-%d}" and move["start"]
    res = signed_in.patch(f"{API}/sessions/{first['id']}", json=move)
    assert res.status_code == 200, res.text


def test_skip_session_card(signed_in: TestClient) -> None:
    _setup(signed_in, ("Lab 3",))
    _plan(signed_in)
    card = _chat(signed_in, "skip my next study session")["action"]
    assert card["type"] == "session_change"
    assert card["payload"]["op"] == "session_skip" and card["payload"]["move"] is None


def test_no_session_and_no_task(signed_in: TestClient) -> None:
    _setup(signed_in)
    assert "buổi học" in _chat(signed_in, "bỏ buổi học tối nay")["text"]
    body = _chat(signed_in, "xóa task đồ án nhóm")
    assert body["action"] is None and '"Lab 3"' in body["text"]


def test_progress_answer_uses_real_numbers(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(signed_in, ("Lab 3",))
    assert "chưa có buổi học" in _chat(signed_in, "tuần này mình học được bao nhiêu?")["text"]
    sessions = _plan(signed_in)
    signed_in.patch(f"{API}/sessions/{sessions[0]['id']}", json={"status": "done"})
    # "This week" is Monday to Sunday. On a Sunday the plan starts next week, so the test sets
    # "now" to the first session's day; it used to fail every Sunday
    from src.planner import service as planner

    day = datetime.fromisoformat(sessions[0]["on_date"]).replace(hour=12)
    monkeypatch.setattr(
        planner, "local_now", lambda: day.replace(tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    )
    body = _chat(signed_in, "how much did I study this week?")
    assert body["checks_passed"] == ["rules_answer"]
    assert "This week you studied" in body["text"] and "OOP: 0/1" in body["text"]
    assert _llm_calls() == 0


def test_unclear_action_asks_the_llm(signed_in: TestClient) -> None:
    lab3, _ = _setup(signed_in)
    StubClient.register(
        RouteDecision,
        lambda s, u: RouteDecision(
            route="planner", confidence=0.8, decided_by="ai", reason="change a task"
        ),
    )
    StubClient.register(
        ChatTaskIntent, lambda s, u: ChatTaskIntent(op=ChatActionOp.task_delete, target="lab 3")
    )
    card = _chat(signed_in, "bỏ luôn lab 3 đi")["action"]
    assert card["type"] == "task_delete" and card["payload"]["task"]["id"] == lab3
