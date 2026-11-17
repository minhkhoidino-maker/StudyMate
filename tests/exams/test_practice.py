"""Practice mode, attempt copies, sure/guess marks and three lives (EXM-16, EXM-19, EXM-23)."""

from fastapi.testclient import TestClient

from tests.exams.helpers import (
    API,
    answer_key,
    backdate,
    check,
    make_exam,
    practise_all,
    start,
    wrong_answer,
)


def _questions(client: TestClient, attempt_id: int) -> list[dict]:
    return client.get(f"{API}/attempts/{attempt_id}/questions").json()


def _review(client: TestClient, exam_id: int) -> dict[int, dict]:
    return {q["id"]: q for q in client.get(f"{API}/exams/{exam_id}/questions").json()}


def test_check_gives_feedback_and_verifies(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    qid = next(iter(key))
    res = check(signed_in, aid, qid, key[qid])
    assert res.status_code == 200, res.text
    feedback = res.json()
    assert feedback["question"]["correct_answer"] == key[qid]
    assert feedback["question"]["explanation"]
    graded = next(a for a in feedback["attempt"]["answers"] if a["question_id"] == qid)
    assert graded["correct"] is True and graded["credit"] == 1
    assert feedback["attempt"]["submitted_at"] is None
    review = _review(signed_in, exam["id"])
    assert review[qid]["status"] == "verified"
    assert review[qid]["correct_answer"] == key[qid]  # seen, so no longer hidden
    others = [q for q in review.values() if q["id"] != qid]
    assert all(q["correct_answer"] is None for q in others)
    assert signed_in.get(f"{API}/exams/{exam['id']}").json()["verified_count"] == 1


def test_checked_answer_is_locked(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    question = _questions(signed_in, aid)[0]
    assert check(signed_in, aid, question["id"], wrong_answer(question, key)).status_code == 200
    res = check(signed_in, aid, question["id"], key[question["id"]])
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ANSWER_LOCKED"
    body = {"question_id": question["id"], "answer": key[question["id"]]}
    res = signed_in.put(f"{API}/attempts/{aid}/answers", json=body)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ANSWER_LOCKED"


def test_check_needs_an_answer(signed_in: TestClient):
    exam = make_exam(signed_in)
    aid = start(signed_in, exam["id"])["id"]
    qid = next(iter(answer_key(exam["id"])))
    res = check(signed_in, aid, qid, "   ")
    assert res.status_code == 422


def test_revealed_lists_only_checked_questions(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    assert signed_in.get(f"{API}/attempts/{aid}/revealed").json() == []
    qid = next(iter(key))
    check(signed_in, aid, qid, key[qid])
    revealed = signed_in.get(f"{API}/attempts/{aid}/revealed").json()
    assert [q["id"] for q in revealed] == [qid]
    assert revealed[0]["correct_answer"] == key[qid]


def test_practice_submit_verifies_every_question(signed_in: TestClient):
    exam = make_exam(signed_in)
    aid = start(signed_in, exam["id"])["id"]
    result = signed_in.post(f"{API}/attempts/{aid}/submit").json()
    assert result["attempt"]["score"] == 0
    review = _review(signed_in, exam["id"])
    assert all(q["status"] == "verified" for q in review.values())
    assert all(q["correct_answer"] is not None for q in review.values())


def test_old_result_survives_edit_and_delete(signed_in: TestClient):
    """EXM-16: an attempt keeps its own copy of the questions."""
    exam = make_exam(signed_in)
    before = practise_all(signed_in, exam["id"])
    attempt_id = before["attempt"]["id"]
    first, second = before["questions"][0], before["questions"][1]
    signed_in.patch(f"{API}/questions/{first['id']}", json={"text": "A completely new text?"})
    assert signed_in.delete(f"{API}/questions/{second['id']}").status_code == 204
    after = signed_in.get(f"{API}/attempts/{attempt_id}/result").json()
    assert [q["text"] for q in after["questions"]] == [q["text"] for q in before["questions"]]
    assert after["attempt"]["score"] == 100
    assert after["topic_scores"] == before["topic_scores"]


def test_sure_and_guess_matrix(signed_in: TestClient):
    """EXM-19: sure-but-wrong is the misconception cell."""
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    questions = _questions(signed_in, aid)
    q1, q2, q3, q4 = questions[:4]
    check(signed_in, aid, q1["id"], key[q1["id"]], sure=True)
    check(signed_in, aid, q2["id"], wrong_answer(q2, key), sure=True)
    check(signed_in, aid, q3["id"], key[q3["id"]], sure=False)
    check(signed_in, aid, q4["id"], wrong_answer(q4, key), sure=False)
    result = signed_in.post(f"{API}/attempts/{aid}/submit").json()
    assert result["certainty"] == {
        "sure_right": 1,
        "sure_wrong": 1,
        "guess_right": 1,
        "guess_wrong": 1,
        "unmarked": len(questions) - 4,
    }
    marked = {a["question_id"]: a["sure"] for a in result["attempt"]["answers"]}
    assert marked[q2["id"]] is True and marked[q4["id"]] is False


def test_autosave_keeps_the_sure_mark(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    qid = next(iter(key))
    body = {"question_id": qid, "answer": key[qid], "sure": True}
    saved = signed_in.put(f"{API}/attempts/{aid}/answers", json=body).json()
    assert saved["answers"][0]["sure"] is True
    assert saved["answers"][0]["correct"] is None  # autosave never grades


def test_practice_is_not_timed(signed_in: TestClient):
    exam = make_exam(signed_in, time_limit_min=5)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    backdate(aid, 60)
    qid = next(iter(key))
    assert check(signed_in, aid, qid, key[qid]).status_code == 200


def test_one_open_attempt_per_mode(signed_in: TestClient):
    exam = make_exam(signed_in)
    practice = start(signed_in, exam["id"])
    survival = start(signed_in, exam["id"], "survival")
    assert practice["id"] != survival["id"]
    assert start(signed_in, exam["id"], "survival")["id"] == survival["id"]


def test_three_lives_ends_at_third_wrong_answer(signed_in: TestClient):
    """EXM-23."""
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"], "survival")["id"]
    questions = _questions(signed_in, aid)
    lives = []
    for question in questions[:3]:
        res = check(signed_in, aid, question["id"], wrong_answer(question, key))
        assert res.status_code == 200, res.text
        lives.append(res.json()["lives_left"])
    assert lives == [2, 1, 0]
    assert res.json()["attempt"]["submitted_at"] is not None  # closed itself
    result = signed_in.get(f"{API}/attempts/{aid}/result").json()
    assert result["lives_left"] == 0
    assert result["best_streak"] == 0
    assert len(result["questions"]) == 3  # questions never reached are not shown or counted
    assert len(result["attempt"]["answers"]) == 3
    # a question that was never reached stays unverified
    review = _review(signed_in, exam["id"])
    reached = {q["id"] for q in questions[:3]}
    assert all((q["status"] == "verified") == (q["id"] in reached) for q in review.values())


def test_three_lives_streak_and_record(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])

    def play(right: int) -> dict:
        aid = start(signed_in, exam["id"], "survival")["id"]
        for index, question in enumerate(_questions(signed_in, aid)):
            answer = key[question["id"]] if index < right else wrong_answer(question, key)
            res = check(signed_in, aid, question["id"], answer)
            if res.json()["attempt"]["submitted_at"]:
                break
        return signed_in.get(f"{API}/attempts/{aid}/result").json()

    first = play(right=2)
    assert first["best_streak"] == 2 and first["record_streak"] == 0
    second = play(right=1)
    assert second["best_streak"] == 1 and second["record_streak"] == 2
    full = play(right=len(key))
    assert full["best_streak"] == len(key) and full["lives_left"] == 3
    assert full["attempt"]["score"] == 100
