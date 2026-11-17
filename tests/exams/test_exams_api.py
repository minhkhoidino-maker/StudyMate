from fastapi.testclient import TestClient

from src.ai.llm import LLMError
from src.ai.stub import StubClient
from src.models.schemas import GeneratedQuestion, GeneratedQuestionBatch
from tests.exams.helpers import API, SENTENCES, TEXT, answer_key, check, make_exam, start


def test_exam_draft(signed_in: TestClient):
    exam = make_exam(signed_in)
    assert exam["status"] == "draft"
    res = signed_in.get(f"{API}/exams/{exam['id']}/questions")
    assert len(res.json()) >= 1 and len(res.json()) <= 5
    for q in res.json():
        assert q["source_chunk_id"] is not None
    assert exam["question_count"] == len(res.json())
    assert exam["verified_count"] == 0


def test_draft_hides_answers(signed_in: TestClient):
    """EXM-16: nobody sees an answer before the question was practised."""
    exam = make_exam(signed_in)
    for q in signed_in.get(f"{API}/exams/{exam['id']}/questions").json():
        assert q["status"] == "unverified"
        assert q["correct_answer"] is None
        assert q["explanation"] is None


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


def test_ai_failure_keeps_good_questions(signed_in: TestClient):
    """EXM-03: when the AI dies half-way, its valid questions stay and code writes the rest."""
    calls = []

    def fixture(_system: str, user: str) -> GeneratedQuestionBatch:
        calls.append(user)
        if len(calls) > 1:
            raise LLMError("LLM_UNAVAILABLE", "down")
        chunk_id = int(user.split('<source id="')[1].split('"')[0])
        return GeneratedQuestionBatch(
            questions=[
                GeneratedQuestion(
                    type="true_false",
                    text=sentence,
                    correct_answer="true",
                    explanation="Stated in the passage.",
                    topic="Recursion",
                    source_chunk_id=chunk_id,
                )
                for sentence in SENTENCES[:2]
            ]
        )

    StubClient.register(GeneratedQuestionBatch, fixture)
    exam = make_exam(signed_in, n=10, types=("true_false",))
    texts = [q["text"] for q in signed_in.get(f"{API}/exams/{exam['id']}/questions").json()]
    assert SENTENCES[0] in texts and SENTENCES[1] in texts
    assert len(texts) > 2
    assert len(texts) == len(set(texts))


def test_publish_exam(signed_in: TestClient):
    exam = make_exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/publish")
    assert res.status_code == 200
    assert res.json()["status"] == "ready"


def test_take_exam(signed_in: TestClient):
    exam = make_exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    assert res.status_code == 201
    assert res.json()["mode"] == "practice"
    aid = res.json()["id"]
    res = signed_in.get(f"{API}/attempts/{aid}/questions")
    for q in res.json():
        assert "correct_answer" not in q
        assert "explanation" not in q


def test_start_publishes_draft(signed_in: TestClient):
    exam = make_exam(signed_in)
    start(signed_in, exam["id"])
    assert signed_in.get(f"{API}/exams/{exam['id']}").json()["status"] == "ready"


def test_resume_exam(signed_in: TestClient):
    exam = make_exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid1 = res.json()["id"]
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid2 = res.json()["id"]
    assert aid1 == aid2


def test_answer_and_submit(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    first = next(iter(key))
    data = {"question_id": first, "answer": key[first]}
    signed_in.put(f"{API}/attempts/{aid}/answers", json=data)
    res = signed_in.post(f"{API}/attempts/{aid}/submit")
    assert res.status_code == 200
    result = res.json()
    assert result["attempt"]["score"] == round(100 / len(key), 1)
    assert len(result["questions"]) == len(key)
    assert "questions" not in result["attempt"]  # the copy with answers is never in AttemptPublic


def test_submit_again(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    first = next(iter(key))
    data = {"question_id": first, "answer": key[first]}
    signed_in.put(f"{API}/attempts/{aid}/answers", json=data)
    signed_in.post(f"{API}/attempts/{aid}/submit")
    res = signed_in.put(f"{API}/attempts/{aid}/answers", json=data)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ATTEMPT_SUBMITTED"


def test_get_result_before_submit(signed_in: TestClient):
    exam = make_exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid = res.json()["id"]
    res = signed_in.get(f"{API}/attempts/{aid}/result")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ATTEMPT_NOT_SUBMITTED"


def test_retry_exam(signed_in: TestClient):
    exam = make_exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts")
    aid = res.json()["id"]
    signed_in.post(f"{API}/attempts/{aid}/submit")
    res = signed_in.post(f"{API}/attempts/{aid}/retry")
    assert res.status_code == 201
    assert res.json()["title"].startswith("Retry: ")
    assert res.json()["question_count"] == exam["question_count"]  # every answer was blank


def test_retry_shows_real_question_count(signed_in: TestClient):
    """An exam of 1 missed question says 1, not the minimum of 5 that settings allows."""
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    for question_id, answer in list(key.items())[1:]:
        check(signed_in, aid, question_id, answer)
    signed_in.post(f"{API}/attempts/{aid}/submit")
    retry = signed_in.post(f"{API}/attempts/{aid}/retry").json()
    assert retry["question_count"] == 1
    assert retry["verified_count"] == 1  # copies keep their verified state


def test_own_question(signed_in: TestClient):
    exam = make_exam(signed_in)
    data = {"type": "true_false", "text": "Recursion needs a base case", "correct_answer": "true"}
    res = signed_in.post(f"{API}/exams/{exam['id']}/questions", json=data)
    assert res.status_code == 201
    assert res.json()["edited"] is True
    assert res.json()["status"] == "verified"  # the author knows the answer
    assert res.json()["correct_answer"] == "true"
    data = {
        "type": "multiple_choice",
        "text": "Pick",
        "options": ["a", "a", "b", "c"],
        "correct_answer": "a",
    }
    res = signed_in.post(f"{API}/exams/{exam['id']}/questions", json=data)
    assert res.status_code == 422


def test_edit_question(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    qid = next(iter(key))
    data = {"explanation": "Because."}
    res = signed_in.patch(f"{API}/questions/{qid}", json=data)
    assert res.status_code == 409  # EXM-16: not seen yet, so it cannot be edited blind
    assert res.json()["error"]["code"] == "QUESTION_HIDDEN"
    aid = start(signed_in, exam["id"])["id"]
    check(signed_in, aid, qid, key[qid])
    res = signed_in.patch(f"{API}/questions/{qid}", json=data)
    assert res.status_code == 200
    assert res.json()["edited"] is True
    assert res.json()["explanation"] == "Because."


def test_publish_empty_exam(signed_in: TestClient):
    exam = make_exam(signed_in)
    for q in signed_in.get(f"{API}/exams/{exam['id']}/questions").json():
        signed_in.delete(f"{API}/questions/{q['id']}")
    res = signed_in.post(f"{API}/exams/{exam['id']}/publish")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "EXAM_EMPTY"
