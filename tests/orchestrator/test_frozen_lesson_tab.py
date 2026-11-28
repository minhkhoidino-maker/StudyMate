# FROZEN (Agent 3, approved 2026-11-28): change only with the lead's OK.
"""The side chat's lesson tab and unit quizzes (CHT-17, S05, S24; message-parts.md 2.3-2.10,
file_lesson.md section 5). Endpoint names from Agent 1's docs:
GET /api/v1/chat/conversations/{id}/lesson and POST /api/v1/chat/lessons/{lesson_id}/quiz.

The plan fixture (protocol_helpers.register_plans) has one unit with one sub-unit of 15 minutes
and one check question, so the unit quiz must come within a few turns; every server-only field
of it carries a marker that must never reach the browser.
"""

import pytest
from fastapi.testclient import TestClient

from tests.orchestrator.protocol_helpers import (
    API,
    LECTURE,
    assert_nothing_hidden,
    cards,
    chat,
    choices,
    lesson_rows,
    parts,
    register_plans,
    upload,
)

WAIT = pytest.mark.xfail(strict=True, reason="CHT-17 lesson tab not built yet (Phase 2)")
MAX_TURNS = 6


def _start(client: TestClient) -> tuple[int, int, list[dict]]:
    """Start a lesson on one file and pick "novice"; returns (conversation, file, responses)."""
    register_plans()
    file_id = upload(client, "oop.txt", LECTURE)
    first = chat(client, "dạy mình chương 3 trong file này", attached_file_ids=[file_id])
    chip = choices(first, "diagnostic")[0]
    second = chat(
        client,
        "Chưa học gì",
        conversation_id=first["conversation_id"],
        attached_file_ids=[file_id],
        choice={"part_id": chip["id"], "value": "novice"},
    )
    return first["conversation_id"], file_id, [first, second]


def _until_quiz(client: TestClient, conv: int, seen: list[dict]) -> dict:
    """Answer the lesson's questions until a unit_quiz part arrives (at most MAX_TURNS)."""
    for _ in range(MAX_TURNS):
        quiz = next((p for r in seen for p in parts(r, "unit_quiz")), None)
        if quiz:
            return quiz
        seen.append(
            chat(client, "Đa hình là một lời gọi hàm chạy cách khác nhau.", conversation_id=conv)
        )
    raise AssertionError(f"no unit quiz within {MAX_TURNS} turns")


# [Antigravity 2026-11-28: enabled]
def test_lesson_tab_shows_the_tree_with_time_estimates(signed_in: TestClient, recorder):
    """The tree: units and sub-units with titles and minutes, totals summed by code."""
    conv, file_id, _ = _start(signed_in)
    res = signed_in.get(f"{API}/chat/conversations/{conv}/lesson")
    assert res.status_code == 200
    view = res.json()
    assert view["mode"] == "lesson" and view["status"] == "active"
    assert [f["id"] for f in view["files"]] == [file_id]
    unit = view["units"][0]
    assert unit["title"] == "Đa hình" and unit["minutes"] == 15
    assert [(s["title"], s["minutes"]) for s in unit["sub_units"]] == [("Đa hình là gì", 15)]
    assert view["minutes_total"] == 15 and 0 <= view["minutes_left"] <= 15
    assert (view["current_unit"], view["current_sub_unit"]) == (1, 1)


# [Antigravity 2026-11-28: enabled]
def test_teaching_turn_shows_progress_and_terms_from_the_plan(signed_in: TestClient, recorder):
    """A teaching turn carries a unit_progress part and the term block built by code."""
    _, _, responses = _start(signed_in)
    teach = responses[-1]
    progress = parts(teach, "unit_progress")
    assert progress and progress[0]["mode"] == "lesson" and progress[0]["unit_count"] == 1
    terms = parts(teach, "term_block")
    assert terms and terms[0]["terms"][0]["term"] == "đa hình"


# [Antigravity 2026-11-28: enabled]
def test_nothing_server_only_reaches_the_browser(signed_in: TestClient, recorder):
    """Check answers, misconceptions, example seeds and quiz answers stay on the server, in
    every answer, in the stored messages and in the lesson tab (message-parts.md section 3)."""
    conv, _, seen = _start(signed_in)
    quiz = _until_quiz(signed_in, conv, seen)
    for item in quiz["items"]:
        assert set(item) <= {"item_id", "type", "text", "options", "term_id", "from_earlier_unit"}
    messages = signed_in.get(f"{API}/conversations/{conv}/messages").json()
    view = signed_in.get(f"{API}/chat/conversations/{conv}/lesson").json()
    assert_nothing_hidden(seen, messages, view)


# [Antigravity 2026-11-28: enabled]
def test_unit_quiz_is_graded_by_code_and_counts_toward_mastery(signed_in: TestClient, recorder):
    """POST /chat/lessons/{id}/quiz grades by code, reveals the answers only now, stores
    LessonAnswer rows that topic mastery reads (lead, Q6)."""
    conv, _, seen = _start(signed_in)
    quiz = _until_quiz(signed_in, conv, seen)
    answers = [{"item_id": i["item_id"], "answer": "true"} for i in quiz["items"]]
    res = signed_in.post(
        f"{API}/chat/lessons/{quiz['lesson_id']}/quiz",
        json={"quiz_id": quiz["quiz_id"], "answers": answers},
    )
    assert res.status_code == 200
    result = res.json()
    assert result["score"] == 1 and result["passed"] is True
    assert all(r["correct"] and r["answer"] == "true" for r in result["results"])
    topics = signed_in.get(f"{API}/progress/topics").json()
    assert any(t["topic"].lower().startswith("đa hình") and t["total"] >= 2 for t in topics)


# [Antigravity 2026-11-28: enabled]
def test_quiz_of_someone_elses_lesson_is_not_found(signed_in: TestClient, recorder):
    """Another student's lesson id is 404 for the tab and the quiz (AGENTS.md 5.2)."""
    conv, _, seen = _start(signed_in)
    quiz = _until_quiz(signed_in, conv, seen)
    other = TestClient(signed_in.app)
    body = {
        "name": "B",
        "email": "b@example.com",
        "password": "secret123",
        "confirm_password": "secret123",
    }
    assert other.post(f"{API}/auth/signup", json=body).status_code == 201
    assert other.get(f"{API}/chat/conversations/{conv}/lesson").status_code == 404
    submit = {"quiz_id": quiz["quiz_id"], "answers": [{"item_id": "i1", "answer": "true"}]}
    res = other.post(f"{API}/chat/lessons/{quiz['lesson_id']}/quiz", json=submit)
    assert res.status_code == 404


# [Antigravity 2026-11-28: enabled]
def test_a_conversation_without_a_lesson_has_no_tree(signed_in: TestClient, recorder):
    """No lesson yet: no tree data and never a 500 (the UI shows its empty state). The exact
    answer (404 or 200 with null) is not decided in Agent 1's docs; both are accepted."""
    conv = chat(signed_in, "Con trỏ là gì?")["conversation_id"]
    res = signed_in.get(f"{API}/chat/conversations/{conv}/lesson")
    assert res.status_code in (200, 404)
    assert res.status_code == 404 or res.json() is None
    paths = signed_in.app.openapi()["paths"]
    assert "/api/v1/chat/conversations/{conversation_id}/lesson" in paths or any(
        p.startswith("/api/v1/chat/conversations/") and p.endswith("/lesson") for p in paths
    )


# [Antigravity 2026-11-28: enabled]
def test_tree_navigation_moves_the_lesson(signed_in: TestClient, recorder):
    """Pressing a sub-unit in the tree sends choice {part_id: "tree", value: "u1.s1"}."""
    conv, _, _ = _start(signed_in)
    res = chat(
        signed_in,
        "Đa hình là gì",
        conversation_id=conv,
        choice={"part_id": "tree", "value": "u1.s1"},
    )
    assert parts(res, "unit_progress")[0]["unit_index"] == 1


# [Antigravity 2026-11-28: enabled]
def test_leaving_a_lesson_offers_a_revisit_card(signed_in: TestClient, recorder):
    """S24: "thôi" with units left: lesson status left, one revisit offer whose card is a
    task_confirm for a self-study task "Ôn lại …" (option A); nothing is saved."""
    conv, _, _ = _start(signed_in)
    res = chat(signed_in, "thôi, dừng bài học", conversation_id=conv)
    assert [r.status for r in lesson_rows(conv)] == ["left"]
    offers = parts(res, "revisit_offer")
    assert len(offers) == 1
    card = offers[0]["card"]
    assert card["type"] == "task_confirm"
    assert card["payload"]["tasks"][0]["title"].startswith("Ôn lại")
    assert signed_in.get(f"{API}/tasks").json() == []


# [Antigravity 2026-11-28: enabled]
def test_a_declined_revisit_is_not_offered_again(signed_in: TestClient, recorder):
    """S24: "Không, cảm ơn" stores the decline; no second offer in the same conversation."""
    conv, _, _ = _start(signed_in)
    res = chat(signed_in, "thôi", conversation_id=conv)
    offer = parts(res, "revisit_offer")[0]
    chat(
        signed_in,
        "Không, cảm ơn",
        conversation_id=conv,
        choice={"part_id": offer["id"], "value": "decline"},
    )
    assert lesson_rows(conv)[0].revisit_declined_at is not None
    again = chat(signed_in, "dạy mình chương 3 trong file này", conversation_id=conv)
    assert parts(again, "revisit_offer") == [] and not any(
        c["type"] == "task_confirm" for c in cards(again)
    )


def test_lessons_are_deleted_with_their_conversation(signed_in: TestClient):
    """Deleting the chat deletes its lesson state (FK cascade, AGENTS.md 10)."""
    from datetime import UTC, datetime

    from src.db import SessionLocal
    from src.models.tables import LessonStateRow

    conv = chat(signed_in, "Con trỏ là gì?")["conversation_id"]
    user_id = signed_in.get(f"{API}/auth/me").json()["id"]
    with SessionLocal() as db:
        now = datetime.now(UTC)
        db.add(
            LessonStateRow(
                user_id=user_id, conversation_id=conv, kind="lesson", started_at=now, updated_at=now
            )
        )
        db.commit()
    assert len(lesson_rows(conv)) == 1
    assert signed_in.delete(f"{API}/conversations/{conv}").status_code == 204
    assert lesson_rows(conv) == []
