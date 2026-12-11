from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

API = "/api/v1"
TEXT = (
    "Recursion is when a function calls itself. Every recursion needs a base case. "
    "The call stack stores each recursive call frame. "
) * 40


def chat(client: TestClient, text: str) -> dict:
    res = client.post(f"{API}/chat", json={"text": text})
    assert res.status_code == 200, res.text
    return res.json()


def course(client: TestClient) -> int:
    return client.post(f"{API}/courses", json={"code": "OOP", "name": "Object Oriented"}).json()[
        "id"
    ]


def test_course_and_chat_task(signed_in: TestClient):
    course(signed_in)
    res = chat(signed_in, "Add OOP lab due Friday, 4 hours")
    assert res["route"] == "planner"
    assert "butler_plan" in res["checks_passed"]  # v2 WP20: the butler, not a card
    assert signed_in.get(f"{API}/tasks").json() == []


def test_course_task_and_plan(signed_in: TestClient):
    cid = course(signed_in)
    task = {
        "course_id": cid,
        "title": "Lab",
        "type": "lab",
        "deadline": (datetime.now(UTC) + timedelta(days=3)).isoformat(),
    }
    signed_in.post(f"{API}/tasks", json=task)
    slots = [
        {"kind": "free", "weekday": d, "start": "08:00:00", "end": "22:00:00"} for d in range(7)
    ]
    signed_in.put(f"{API}/free-slots/weekly", json=slots)
    res = chat(signed_in, "plan my week")
    assert "butler_plan" in res["checks_passed"]  # v2 WP20: no plan preview card
    assert signed_in.get(f"{API}/plans/current").status_code == 404  # nothing before the yes
    signed_in.post(f"{API}/chat", json={"text": "ok", "conversation_id": res["conversation_id"]})
    plan = [a for a in signed_in.get(f"{API}/butler/actions").json() if a["status"] == "confirmed"]
    assert [a["action"] for a in plan] == ["plan.refresh"]


def test_upload_and_quiz(signed_in: TestClient):
    signed_in.post(f"{API}/files", files={"file": ("rec.txt", TEXT.encode(), "text/plain")})
    res = chat(signed_in, "quiz me on recursion")
    assert res["route"] == "quiz"
    assert res["action"]["type"] == "exam_settings"
    assert res["action"]["payload"]["quiz"]
    assert res["action"]["payload"]["exam"]["settings"]["num_questions"] == 5
    assert signed_in.get(f"{API}/exams").json() == []


def test_upload_and_exam(signed_in: TestClient):
    signed_in.post(f"{API}/files", files={"file": ("rec.txt", TEXT.encode(), "text/plain")})
    res = chat(signed_in, "create an exam about recursion with 100 questions")
    assert res["route"] == "exam"
    assert res["action"]["payload"]["exam"]["settings"]["num_questions"] == 50
    assert len(res["action"]["payload"]["warnings"]) == 1


def test_no_files_quiz(signed_in: TestClient):
    res = chat(signed_in, "quiz me on recursion")
    assert res["action"] is None


def test_search_notes(signed_in: TestClient):
    signed_in.post(f"{API}/files", files={"file": ("rec.txt", TEXT.encode(), "text/plain")})
    res = chat(signed_in, "what do my notes say about the base case?")
    assert "sources" in res
    assert len(res["sources"]) > 0
    assert res["sources"][0]["file_name"] == "rec.txt"
    assert "decided_by" not in res  # v2: the "Why this answer?" panel (CHT-11) is gone


def test_chat_suggestions(signed_in: TestClient):
    res = signed_in.get(f"{API}/chat/suggestions")
    assert res.status_code == 200
    assert 1 <= len(res.json()) <= 4
