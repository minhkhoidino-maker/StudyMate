"""Review #7: a session card is never bound to a task the student did not name (CHT-14, S22)."""

from fastapi.testclient import TestClient

from tests.orchestrator.protocol_helpers import cards, chat, course, task


def test_unmatched_session_request_lets_the_student_pick_the_task(signed_in: TestClient) -> None:
    cid = course(signed_in)
    task(signed_in, cid, "Kiểm tra con trỏ", hours=4 * 24, type_="quiz")
    task(signed_in, cid, "Lab socket", hours=6 * 24, type_="lab")
    res = chat(signed_in, "Đặt lịch học tối mai")  # names neither task
    found = cards(res)
    assert not any(c["type"] == "session_create" and c["payload"]["task_id"] for c in found)
    pick = next(c for c in found if c["type"] == "task_pick")
    options = pick["payload"]["options"]
    assert {o["card"]["payload"]["task_title"] for o in options} == {
        "Kiểm tra con trỏ",
        "Lab socket",
    }
    assert all(o["card"]["type"] == "session_create" for o in options)


def test_matched_session_request_keeps_one_card_for_that_task(signed_in: TestClient) -> None:
    cid = course(signed_in)
    task(signed_in, cid, "Kiểm tra con trỏ", hours=4 * 24, type_="quiz")
    task(signed_in, cid, "Lab socket", hours=6 * 24, type_="lab")
    res = chat(signed_in, "Đặt lịch ôn con trỏ tối mai")
    card = next(c for c in cards(res) if c["type"] == "session_create")
    assert card["payload"]["task_title"] == "Kiểm tra con trỏ"
