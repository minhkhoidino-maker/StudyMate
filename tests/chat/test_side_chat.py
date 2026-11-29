"""Side chat (CHT-19): an aside beside the main chat that reads it and never moves its lesson."""

import io
import json
import zipfile

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.db import SessionLocal
from src.models.schemas import CheckQuestion, SubUnit, Unit, UnitPlan, UnitTerm
from src.models.tables import ConversationRow, LessonStateRow, MessageRow, RequestLogRow
from tests.orchestrator.protocol_helpers import API, chat

MAIN_TEXT = "Explain the heap in a few words please"


def _sign_up(client: TestClient, email: str) -> None:
    body = {"name": "Bo", "email": email, "password": "secret123", "confirm_password": "secret123"}
    assert client.post(f"{API}/auth/signup", json=body).status_code == 201


def _main(client: TestClient) -> int:
    return chat(client, MAIN_TEXT)["conversation_id"]


def _plan() -> dict:
    step = SubUnit(
        title="Pointers",
        terms=[UnitTerm(term="Zebra pointer", definition="an address", page=1, chunk_id=1)],
        check_questions=[CheckQuestion(question="What is it?", expected_answer="an address")],
    )
    return UnitPlan(topic="Memory", units=[Unit(title="Unit Quokka", sub_units=[step])]).model_dump(
        mode="json"
    )


def _lesson(client: TestClient, conversation_id: int) -> int:
    user_id = client.get(f"{API}/auth/me").json()["id"]
    with SessionLocal() as db:
        row = LessonStateRow(
            user_id=user_id,
            conversation_id=conversation_id,
            kind="lesson",
            topic="Memory",
            unit_plan=_plan(),
        )
        db.add(row)
        db.commit()
        return row.id


def _lesson_snapshot(db, lesson_id: int) -> tuple:
    row = db.get(LessonStateRow, lesson_id)
    return (row.status, row.current_unit, row.current_sub_unit, row.progress, row.attempts)


def test_create_side_chat_under_the_main(signed_in: TestClient):
    main = _main(signed_in)
    side = chat(signed_in, "What is a stack?", side_of=main)
    assert side["conversation_id"] != main
    with SessionLocal() as db:
        assert db.get(ConversationRow, side["conversation_id"]).parent_id == main
        assert db.get(ConversationRow, main).parent_id is None
    again = chat(signed_in, "and a queue?", conversation_id=side["conversation_id"], side_of=999)
    assert again["conversation_id"] == side["conversation_id"]  # side_of ignored when continuing


def test_side_of_a_side_chat_joins_the_same_main(signed_in: TestClient):
    main = _main(signed_in)
    side = chat(signed_in, "What is a stack?", side_of=main)["conversation_id"]
    nested = chat(signed_in, "What is a queue?", side_of=side)["conversation_id"]
    with SessionLocal() as db:
        assert db.get(ConversationRow, nested).parent_id == main


def test_side_of_someone_elses_or_missing_conversation_is_404(client: TestClient):
    _sign_up(client, "a@example.com")
    foreign = _main(client)
    client.post(f"{API}/auth/signout")
    _sign_up(client, "b@example.com")
    for target in (foreign, 12345):
        res = client.post(f"{API}/chat", json={"text": "hi there", "side_of": target})
        assert res.status_code == 404
        assert res.json()["error"]["code"] == "NOT_FOUND"
    assert client.get(f"{API}/chat/conversations/{foreign}/side").status_code == 404
    with SessionLocal() as db:
        assert db.scalar(select(func.count(ConversationRow.id))) == 1  # nothing was created


def test_side_chats_are_hidden_from_the_list_and_listed_under_the_main(signed_in: TestClient):
    main = _main(signed_in)
    first = chat(signed_in, "What is a stack?", side_of=main)["conversation_id"]
    second = chat(signed_in, "What is a queue?", side_of=main)["conversation_id"]
    listed = signed_in.get(f"{API}/conversations").json()
    assert [c["id"] for c in listed] == [main]
    sides = signed_in.get(f"{API}/chat/conversations/{main}/side").json()
    assert [c["id"] for c in sides] == [second, first]  # newest first
    assert all(c["parent_id"] == main for c in sides)
    assert signed_in.get(f"{API}/chat/conversations/{first}/side").json() == []


def test_deleting_the_main_deletes_side_chats_and_their_data(signed_in: TestClient):
    main = _main(signed_in)
    side = chat(signed_in, "What is a stack?", side_of=main)["conversation_id"]
    assert signed_in.delete(f"{API}/conversations/{main}").status_code == 204
    with SessionLocal() as db:
        assert db.get(ConversationRow, side) is None
        for model in (MessageRow, RequestLogRow):
            assert db.scalar(select(func.count(model.id))) == 0
    assert signed_in.get(f"{API}/conversations/{side}/messages").status_code == 404


def test_export_includes_side_chats(signed_in: TestClient):
    main = _main(signed_in)
    side = chat(signed_in, "What is a stack?", side_of=main)["conversation_id"]
    res = signed_in.get(f"{API}/account/export")
    assert res.status_code == 200
    data = json.loads(zipfile.ZipFile(io.BytesIO(res.content)).read("data.json"))
    parents = {c["id"]: c["parent_id"] for c in data["conversations"]}
    assert parents == {main: None, side: main}


def test_side_chat_prompt_contains_the_main_chat(signed_in: TestClient, recorder):
    main = _main(signed_in)
    recorder.clear()
    chat(signed_in, "What is a stack in programming?", side_of=main)
    prompts = " ".join(user for _, _, user in recorder)
    assert "<main_chat>" in prompts and MAIN_TEXT in prompts
    recorder.clear()  # a plain chat does not get the block
    chat(signed_in, "What is a queue in programming?")
    assert "<main_chat>" not in " ".join(user for _, _, user in recorder)


def test_side_chat_prompt_names_the_lesson_unit_and_terms(signed_in: TestClient, recorder):
    main = _main(signed_in)
    _lesson(signed_in, main)
    recorder.clear()
    chat(signed_in, "What is a stack in programming?", side_of=main)
    prompts = " ".join(user for _, _, user in recorder)
    assert "Unit Quokka" in prompts and "Zebra pointer" in prompts


def test_side_chat_never_moves_the_main_lesson(signed_in: TestClient):
    main = _main(signed_in)
    lesson_id = _lesson(signed_in, main)
    with SessionLocal() as db:
        before = _lesson_snapshot(db, lesson_id)
    side = chat(signed_in, "next part, teach me the quiz", side_of=main)["conversation_id"]
    chat(signed_in, "ok continue the lesson", conversation_id=side)
    with SessionLocal() as db:
        assert _lesson_snapshot(db, lesson_id) == before
        rows = db.scalars(select(LessonStateRow)).all()
        assert [r.id for r in rows] == [lesson_id]  # none for the side chat
