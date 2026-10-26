from fastapi.testclient import TestClient

API = "/api/v1"
SENTENCES = [
    "Recursion is a technique where a function calls itself.",
    "Every recursion needs a base case to stop.",
    "The stack stores each recursive call frame.",
    "A stack overflow happens when recursion never reaches the base case.",
    "Iteration can replace recursion using an explicit stack.",
    "Memoization stores results of recursive calls to avoid repeated work.",
    "Divide and conquer splits a problem into smaller recursive subproblems.",
]
TEXT = " ".join(SENTENCES * 40)


def _exam(client: TestClient, n: int = 5, types=("multiple_choice", "true_false")) -> dict:
    up = client.post(f"{API}/files", files={"file": ("rec.txt", TEXT.encode(), "text/plain")})
    body = {
        "title": "Rec",
        "source_file_ids": [up.json()["id"]],
        "settings": {"num_questions": n, "types": list(types)},
    }
    res = client.post(f"{API}/exams", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def test_exam_draft(signed_in: TestClient):
    exam = _exam(signed_in)
    assert exam["status"] == "draft"
    res = signed_in.get(f"{API}/exams/{exam['id']}/questions")
    assert len(res.json()) >= 1 and len(res.json()) <= 5
    for q in res.json():
        assert q["source_chunk_id"] is not None


def test_exam_too_many_questions(signed_in: TestClient):
    up = signed_in.post(f"{API}/files", files={"file": ("rec.txt", TEXT.encode(), "text/plain")})
    body = {
        "title": "Rec",
        "source_file_ids": [up.json()["id"]],
        "settings": {"num_questions": 50, "types": ["multiple_choice"]},
    }
    res = signed_in.post(f"{API}/exams", json=body)
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "NOT_ENOUGH_CONTENT"


def test_publish_exam(signed_in: TestClient):
    exam = _exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/publish")
    assert res.status_code == 200
    assert res.json()["status"] == "ready"


def test_take_exam(signed_in: TestClient):
    exam = _exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    assert res.status_code == 201
    aid = res.json()["id"]
    res = signed_in.get(f"{API}/attempts/{aid}/questions")
    for q in res.json():
        assert "correct_answer" not in q
        assert "explanation" not in q


def test_resume_exam(signed_in: TestClient):
    exam = _exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid1 = res.json()["id"]
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid2 = res.json()["id"]
    assert aid1 == aid2


def test_answer_and_submit(signed_in: TestClient):
    exam = _exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid = res.json()["id"]
    questions = signed_in.get(f"{API}/exams/{exam['id']}/questions").json()
    data = {"question_id": questions[0]["id"], "answer": questions[0]["correct_answer"]}
    signed_in.put(f"{API}/attempts/{aid}/answers", json=data)
    res = signed_in.post(f"{API}/attempts/{aid}/submit")
    assert res.status_code == 200
    result = res.json()
    assert result["attempt"]["score"] == round(100 / len(questions), 1)
    assert len(result["questions"]) == len(questions)


def test_submit_again(signed_in: TestClient):
    exam = _exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid = res.json()["id"]
    questions = signed_in.get(f"{API}/exams/{exam['id']}/questions").json()
    data = {"question_id": questions[0]["id"], "answer": questions[0]["correct_answer"]}
    signed_in.put(f"{API}/attempts/{aid}/answers", json=data)
    signed_in.post(f"{API}/attempts/{aid}/submit")
    res = signed_in.put(f"{API}/attempts/{aid}/answers", json=data)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ATTEMPT_SUBMITTED"


def test_get_result_before_submit(signed_in: TestClient):
    exam = _exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid = res.json()["id"]
    res = signed_in.get(f"{API}/attempts/{aid}/result")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ATTEMPT_NOT_SUBMITTED"


def test_retry_exam(signed_in: TestClient):
    exam = _exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid = res.json()["id"]
    signed_in.post(f"{API}/attempts/{aid}/submit")
    res = signed_in.post(f"{API}/attempts/{aid}/retry")
    assert res.status_code == 201
    assert res.json()["title"].startswith("Retry: ")


def test_own_question(signed_in: TestClient):
    exam = _exam(signed_in)
    data = {"type": "true_false", "text": "Recursion needs a base case", "correct_answer": "true"}
    res = signed_in.post(f"{API}/exams/{exam['id']}/questions", json=data)
    assert res.status_code == 201
    assert res.json()["edited"] is True
    data = {
        "type": "multiple_choice",
        "text": "Pick",
        "options": ["a", "a", "b", "c"],
        "correct_answer": "a",
    }
    res = signed_in.post(f"{API}/exams/{exam['id']}/questions", json=data)
    assert res.status_code == 422


def test_edit_question(signed_in: TestClient):
    exam = _exam(signed_in)
    res = signed_in.get(f"{API}/exams/{exam['id']}/questions")
    qid = res.json()[0]["id"]
    data = {"explanation": "Because."}
    res = signed_in.patch(f"{API}/questions/{qid}", json=data)
    assert res.status_code == 200
    assert res.json()["edited"] is True


def test_publish_empty_exam(signed_in: TestClient):
    exam = _exam(signed_in)
    for q in signed_in.get(f"{API}/exams/{exam['id']}/questions").json():
        signed_in.delete(f"{API}/questions/{q['id']}")
    res = signed_in.post(f"{API}/exams/{exam['id']}/publish")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "EXAM_EMPTY"
