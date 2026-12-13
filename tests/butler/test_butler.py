"""The butler (A20, v2 WP16): plan → own-words reply → live run → Stop / Undo, the catalogue
(seam S11), off without AI (D10), questions answered by the chat, suggestions."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.ai.stub import StubClient
from src.butler import catalogue
from src.core.config import get_settings
from src.db import engine
from src.models.schemas import ButlerConfirm
from src.models.tables import BookRow, StudySessionRow, TaskRow, UserRow

API = "/api/v1"


def _local_day(days: int):
    return datetime.now(ZoneInfo(get_settings().APP_TIMEZONE)).date() + timedelta(days=days)


def _setup(client: TestClient) -> tuple[int, int, int]:
    course = client.post(f"{API}/courses", json={"code": "OOP", "name": "OOP"}).json()["id"]
    deadline = (datetime.now(UTC) + timedelta(days=6)).isoformat()
    body = {"course_id": course, "title": "Lab 3", "type": "lab", "deadline": deadline}
    task = client.post(f"{API}/tasks", json=body).json()["id"]
    session = {"task_id": task, "on_date": _local_day(1).isoformat(), "start": "09:00",
               "end": "10:00", "locked": False}  # fmt: skip
    res = client.post(f"{API}/sessions", json=session)
    assert res.status_code == 201, res.text
    return course, task, res.json()["id"]


def _say(client: TestClient, text: str, conversation: int | None = None, **body) -> dict:
    res = client.post(f"{API}/butler", json={"text": text, "conversation_id": conversation, **body})
    assert res.status_code == 200, res.text
    return res.json()


def _run(client: TestClient, plan: str) -> dict:
    for _ in range(25):
        reply = client.post(f"{API}/butler/plans/{plan}/step").json()
        if reply["kind"] != "running":
            return reply
    raise AssertionError("the plan never finished")


def test_every_catalogue_action_has_the_four_parts() -> None:
    assert {"task.add", "task.edit", "session.move", "session.skip", "rest_day.add",
            "book.create", "lecture.start"} <= set(catalogue.CATALOGUE)  # fmt: skip
    names = set(catalogue.CATALOGUE)
    assert {"plan.refresh", "task.delete"} <= names  # v2 WP20: they replace the chat's cards
    assert not any(n.startswith(("book.delete", "asset.")) for n in names)  # never Books/assets
    for action in catalogue.CATALOGUE.values():
        assert action.dry_run and action.apply and action.undo and action.describe


def test_the_butler_is_off_without_ai(signed_in: TestClient) -> None:
    assert signed_in.patch(f"{API}/auth/me", json={"ai_enabled": False}).status_code == 200
    reply = _say(signed_in, "mark Lab 3 done")
    assert reply["kind"] == "off" and reply["plan_id"] is None


def test_plan_then_ok_then_live_run_then_undo(signed_in: TestClient) -> None:
    _, task, _ = _setup(signed_in)
    plan = _say(signed_in, "mark Lab 3 done")
    assert plan["kind"] == "plan" and [a["action"] for a in plan["actions"]] == ["task.edit"]
    with Session(engine) as db:
        assert db.get(TaskRow, task).status != "done"  # nothing changes before the yes
    running = _say(signed_in, "ok", plan["conversation_id"])
    assert running["kind"] == "running" and running["actions"][0]["status"] == "confirmed"
    done = _run(signed_in, plan["plan_id"])
    assert done["kind"] == "done" and done["actions"][0]["status"] == "applied"
    with Session(engine) as db:
        assert db.get(TaskRow, task).status == "done"
    undone = signed_in.post(f"{API}/butler/plans/{plan['plan_id']}/undo").json()
    assert undone["actions"][0]["status"] == "undone"
    with Session(engine) as db:
        assert db.get(TaskRow, task).status != "done"


def test_a_no_changes_nothing(signed_in: TestClient) -> None:
    _, task, _ = _setup(signed_in)
    plan = _say(signed_in, "mark Lab 3 done")
    cancelled = _say(signed_in, "không, thôi", plan["conversation_id"])
    assert cancelled["kind"] == "cancelled"
    history = signed_in.get(f"{API}/butler/actions").json()
    assert [a["status"] for a in history] == ["stopped"]
    with Session(engine) as db:
        assert db.get(TaskRow, task).status != "done"


def test_a_change_in_own_words_makes_a_new_plan(signed_in: TestClient) -> None:
    _setup(signed_in)
    change = ButlerConfirm(decision="change", change="set its priority high")
    StubClient.register(ButlerConfirm, lambda s, u: change)
    plan = _say(signed_in, "mark Lab 3 done")
    again = _say(signed_in, "ok but rather make Lab 3 priority high", plan["conversation_id"])
    assert again["kind"] == "plan" and again["plan_id"] != plan["plan_id"]
    old = [a for a in signed_in.get(f"{API}/butler/actions").json()
           if a["plan_id"] == plan["plan_id"]]  # fmt: skip
    assert [a["status"] for a in old] == ["stopped"]


def test_moving_a_mission_and_undoing_it(signed_in: TestClient) -> None:
    _, _, session = _setup(signed_in)
    day = _local_day(2)
    plan = _say(signed_in, f"move the Lab 3 session to {day.isoformat()}")
    assert [a["action"] for a in plan["actions"]] == ["session.move"], plan
    _say(signed_in, "đồng ý", plan["conversation_id"])
    _run(signed_in, plan["plan_id"])
    with Session(engine) as db:
        assert db.get(StudySessionRow, session).on_date == day
    signed_in.post(f"{API}/butler/plans/{plan['plan_id']}/undo")
    with Session(engine) as db:
        assert db.get(StudySessionRow, session).on_date == _local_day(1)


def test_several_jobs_in_one_command_are_one_plan_and_stop_halts_it(
    signed_in: TestClient,
) -> None:
    _setup(signed_in)
    rest = _local_day(5).isoformat()
    plan = _say(signed_in, f"create a book called Graphs; make {rest} a rest day")
    assert [a["action"] for a in plan["actions"]] == ["book.create", "rest_day.add"]
    _say(signed_in, "yes", plan["conversation_id"])
    first = signed_in.post(f"{API}/butler/plans/{plan['plan_id']}/step").json()
    assert [a["status"] for a in first["actions"]] == ["applied", "confirmed"]
    stopped = signed_in.post(f"{API}/butler/plans/{plan['plan_id']}/stop").json()
    assert [a["status"] for a in stopped["actions"]] == ["applied", "stopped"]
    book_id = stopped["actions"][0]["created_ids"]["books"][0]
    signed_in.post(f"{API}/butler/plans/{plan['plan_id']}/undo")
    with Session(engine) as db:
        assert db.get(BookRow, book_id).deleted_at is not None  # its own Book, to the trash


def test_a_question_is_answered_by_the_chat(signed_in: TestClient) -> None:
    reply = _say(signed_in, "what is recursion?")
    assert reply["kind"] == "answer" and reply["response"] is not None
    assert reply["conversation_id"] is not None


def test_another_students_plan_is_not_found(signed_in: TestClient, client: TestClient) -> None:
    _setup(signed_in)
    plan = _say(signed_in, "mark Lab 3 done")
    other = TestClient(client.app)
    body = {"name": "Bo", "email": "bo@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    other.post(f"{API}/auth/signup", json=body)
    assert other.post(f"{API}/butler/plans/{plan['plan_id']}/step").status_code == 404
    assert other.get(f"{API}/butler/actions").json() == []


def test_suggestions_name_a_weak_spot_or_nothing(signed_in: TestClient) -> None:
    _setup(signed_in)
    res = signed_in.get(f"{API}/butler/suggestions")
    assert res.status_code == 200
    assert all(s["kind"] in ("missions_left", "deadline_risk", "weak_before_exam",
                             "book_untouched") for s in res.json())  # fmt: skip
    with Session(engine) as db:
        assert db.query(UserRow).count() == 1


def test_plain_question_and_greeting_skip_schedule_edit(
    signed_in: TestClient, monkeypatch
) -> None:
    calls: list[str] = []

    def fail_schedule_edit(*_a, **_kw):
        calls.append("called")
        raise AssertionError("read_schedule_edit should not run for plain chat")

    monkeypatch.setattr("src.planner.chat_actions.read_schedule_edit", fail_schedule_edit)
    greet = _say(signed_in, "chào bạn")
    assert greet["kind"] == "answer"
    reply = _say(signed_in, "đệ quy là gì?", greet["conversation_id"])
    assert reply["kind"] == "answer"
    assert "Mình đoán bạn" not in reply["text"]
    assert calls == []


def test_open_book_page_grounds_butler_answer(signed_in: TestClient) -> None:
    book = signed_in.post(f"{API}/books", json={"name": "Linear Algebra"}).json()
    asset_body = {
        "title": "Invertible Matrix",
        "content": {
            "format": "text",
            "markdown": "Ma trận vuông A khả nghịch khi định thức det(A) khác 0.",
        },
    }
    created = signed_in.post(f"{API}/books/{book['id']}/assets", json=asset_body)
    assert created.status_code in (200, 201), created.text
    res = signed_in.post(
        f"{API}/butler",
        json={"text": "tóm tắt giúp mình", "page": f"book:{book['id']}"},
    )
    assert res.status_code == 200, res.text
    reply = res.json()
    assert reply["kind"] == "answer"
    assert reply["response"]["route"] == "retrieval"
    assert len(reply["response"]["sources"]) >= 1
    assert any(s["file_name"] == "Invertible Matrix" for s in reply["response"]["sources"])


def test_topic_switch_drops_pending_plan_and_answers(signed_in: TestClient) -> None:
    _setup(signed_in)
    plan = _say(signed_in, "mark Lab 3 done")
    assert plan["kind"] == "plan"
    reply = _say(signed_in, "đệ quy là gì?", plan["conversation_id"])
    assert reply["kind"] == "answer"
    actions = signed_in.get(
        f"{API}/butler/actions", params={"conversation_id": plan["conversation_id"]}
    ).json()
    assert actions and all(a["status"] == "stopped" for a in actions)
