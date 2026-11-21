"""Report, AI re-check, fix or drop a question; the real exam; weak topics (EXM-17..21)."""

from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.models.schemas import AnswerCheck, Reworded, RewordedBatch
from tests.exams.helpers import (
    API,
    QUESTION_TAG,
    answer_key,
    backdate,
    check,
    make_exam,
    practise_all,
    start,
    wrong_answer,
)


def _review(client: TestClient, exam_id: int) -> dict[int, dict]:
    return {q["id"]: q for q in client.get(f"{API}/exams/{exam_id}/questions").json()}


def _exam(client: TestClient, exam_id: int) -> dict:
    return client.get(f"{API}/exams/{exam_id}").json()


def _first(client: TestClient, exam_id: int, q_type: str) -> dict:
    return next(q for q in _review(client, exam_id).values() if q["type"] == q_type)


# --- Report and resolve (EXM-17) ---


def test_cannot_report_an_unseen_question(signed_in: TestClient):
    exam = make_exam(signed_in)
    qid = next(iter(answer_key(exam["id"])))
    for path, body in (("report", {}), ("resolve", {"action": "reject"}), ("recheck", None)):
        res = signed_in.post(f"{API}/questions/{qid}/{path}", json=body)
        assert res.status_code == 409, path
        assert res.json()["error"]["code"] == "QUESTION_HIDDEN"
    assert signed_in.get(f"{API}/questions/{qid}/source").status_code == 409


def test_report_takes_the_question_out_of_the_score(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    questions = signed_in.get(f"{API}/attempts/{aid}/questions").json()
    bad, good = questions[0], questions[1]
    check(signed_in, aid, bad["id"], wrong_answer(bad, key))
    check(signed_in, aid, good["id"], key[good["id"]])
    body = {"reason": "wrong_answer", "attempt_id": aid}
    res = signed_in.post(f"{API}/questions/{bad['id']}/report", json=body)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "reported"
    assert res.json()["report_reason"] == "wrong_answer"
    result = signed_in.post(f"{API}/attempts/{aid}/submit").json()
    counted = len(questions) - 1
    assert result["attempt"]["score"] == round(100 / counted, 1)
    reported = next(a for a in result["attempt"]["answers"] if a["question_id"] == bad["id"])
    assert reported["reported"] is True
    assert sum(t["total"] for t in result["topic_scores"]) == counted
    assert _exam(signed_in, exam["id"])["verified_count"] == counted  # reported is not verified


def test_report_after_submit_recounts_the_score(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    first = next(iter(key))
    signed_in.post(f"{API}/attempts/{aid}/submit")  # every answer blank: 0 %
    others = [qid for qid in key if qid != first]
    for qid in others:
        body = {"reason": "unclear", "attempt_id": aid}
        assert signed_in.post(f"{API}/questions/{qid}/report", json=body).status_code == 200
    result = signed_in.get(f"{API}/attempts/{aid}/result").json()
    assert result["attempt"]["score"] == 0
    assert sum(t["total"] for t in result["topic_scores"]) == 1


def test_report_checks_the_attempt_owns_the_question(signed_in: TestClient):
    first = make_exam(signed_in)
    practise_all(signed_in, first["id"])
    other = make_exam(signed_in)
    other_attempt = start(signed_in, other["id"])["id"]
    qid = next(iter(answer_key(first["id"])))
    body = {"reason": "wrong_answer", "attempt_id": other_attempt}
    assert signed_in.post(f"{API}/questions/{qid}/report", json=body).status_code == 404


def test_fix_keeps_the_first_answer_and_needs_force_when_unsupported(signed_in: TestClient):
    exam = make_exam(signed_in, types=("multiple_choice",))
    practise_all(signed_in, exam["id"])
    question = _first(signed_in, exam["id"], "multiple_choice")
    old = question["correct_answer"]
    new = next(o for o in question["options"] if o != old)
    url = f"{API}/questions/{question['id']}/resolve"
    res = signed_in.post(url, json={"action": "fix", "correct_answer": "not an option"})
    assert res.status_code == 422
    res = signed_in.post(url, json={"action": "fix"})
    assert res.status_code == 422  # a fix needs the new answer
    res = signed_in.post(url, json={"action": "fix", "correct_answer": new, "force": True})
    assert res.status_code == 200, res.text
    fixed = res.json()
    assert fixed["correct_answer"] == new
    assert fixed["original_answer"] == old
    assert fixed["status"] == "verified" and fixed["edited"] is True
    # an answer that code cannot find in the passage is refused until the student insists
    signed_in.patch(
        f"{API}/questions/{question['id']}",
        json={"options": [new, "zzqx", "bbb", "ccc"], "correct_answer": new},
    )
    res = signed_in.post(url, json={"action": "fix", "correct_answer": "zzqx"})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ANSWER_NOT_SUPPORTED"
    res = signed_in.post(url, json={"action": "fix", "correct_answer": "zzqx", "force": True})
    assert res.status_code == 200
    assert res.json()["original_answer"] == old  # still the AI's first answer


def test_reject_drops_the_question_and_keep_restores_it(signed_in: TestClient):
    exam = make_exam(signed_in)
    practise_all(signed_in, exam["id"])
    total = _exam(signed_in, exam["id"])["question_count"]
    qid = next(iter(answer_key(exam["id"])))
    res = signed_in.post(f"{API}/questions/{qid}/resolve", json={"action": "reject"})
    assert res.json()["status"] == "rejected"
    assert _exam(signed_in, exam["id"])["question_count"] == total - 1
    attempt = start(signed_in, exam["id"])
    asked = signed_in.get(f"{API}/attempts/{attempt['id']}/questions").json()
    assert qid not in [q["id"] for q in asked]
    res = signed_in.post(f"{API}/questions/{qid}/resolve", json={"action": "keep"})
    assert res.json()["status"] == "verified"
    assert _exam(signed_in, exam["id"])["question_count"] == total


def test_ai_recheck_proposes_and_saves_nothing(signed_in: TestClient):
    exam = make_exam(signed_in, types=("multiple_choice",))
    practise_all(signed_in, exam["id"])
    question = _first(signed_in, exam["id"], "multiple_choice")
    url = f"{API}/questions/{question['id']}/recheck"
    res = signed_in.post(url)
    assert res.status_code == 503  # no AI: the student fixes it by hand
    assert res.json()["error"]["code"] == "LLM_UNAVAILABLE"

    seen = {}

    def agree(_system: str, user: str) -> AnswerCheck:
        seen["request"] = user
        return AnswerCheck(
            correct_answer=question["correct_answer"].upper(),
            explanation="The passage says so.",
            confidence=0.9,
        )

    StubClient.register(AnswerCheck, agree)
    proposal = signed_in.post(url).json()
    assert proposal["agrees"] is True and proposal["supported"] is True
    assert proposal["correct_answer"] == question["correct_answer"]  # the option's own spelling
    assert "<source id=" in seen["request"]
    assert "stored_answer" not in seen["request"]  # the AI answers without seeing the key

    other = next(o for o in question["options"] if o != question["correct_answer"])
    StubClient.register(
        AnswerCheck,
        lambda _s, _u: AnswerCheck(correct_answer=other, explanation="x", confidence=0.4),
    )
    proposal = signed_in.post(url).json()
    assert proposal["agrees"] is False and proposal["correct_answer"] == other
    assert _review(signed_in, exam["id"])[question["id"]]["correct_answer"] != other

    StubClient.register(
        AnswerCheck,
        lambda _s, _u: AnswerCheck(correct_answer="none of them", explanation="x", confidence=1),
    )
    res = signed_in.post(url)
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "LLM_BAD_OUTPUT"


def test_source_gives_the_sentence_with_the_answer(signed_in: TestClient):
    """EXM-21."""
    exam = make_exam(signed_in, types=("multiple_choice",))
    practise_all(signed_in, exam["id"])
    question = _first(signed_in, exam["id"], "multiple_choice")
    source = signed_in.get(f"{API}/questions/{question['id']}/source").json()
    assert source["file_name"] == "rec.txt"
    assert question["correct_answer"].lower() in source["snippet"].lower()
    assert source["snippet"].count(".") == 1  # one sentence, not the whole passage


# --- The real exam (EXM-18) ---


def test_real_exam_needs_verified_questions(signed_in: TestClient):
    exam = make_exam(signed_in)
    res = signed_in.post(f"{API}/exams/{exam['id']}/attempts", json={"mode": "exam"})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "NOT_VERIFIED"


def test_real_exam_asks_verified_questions_reworded(signed_in: TestClient):
    exam = make_exam(signed_in)
    key = answer_key(exam["id"])
    practice = start(signed_in, exam["id"])["id"]
    seen = list(key)[:3]
    for qid in seen:
        check(signed_in, practice, qid, key[qid])
    originals = {qid: q["text"] for qid, q in _review(signed_in, exam["id"]).items()}
    calls = []

    def reword(_system: str, user: str) -> RewordedBatch:
        calls.append(user)
        items = QUESTION_TAG.findall(user)
        out = [Reworded(id=int(items[0][0]), text=f"Decide this: {items[0][2]}")]
        out.append(Reworded(id=int(items[1][0]), text=f"{items[1][2]} It has 42 parts."))
        return RewordedBatch(questions=out)  # the third question gets no reworded text

    StubClient.register(RewordedBatch, reword)
    attempt = start(signed_in, exam["id"], "exam")
    assert attempt["mode"] == "exam"
    asked = signed_in.get(f"{API}/attempts/{attempt['id']}/questions").json()
    assert sorted(q["id"] for q in asked) == sorted(seen)  # only what was practised
    assert [q["position"] for q in asked] == [0, 1, 2]
    texts = {q["id"]: q["text"] for q in asked}
    ordered = [int(item[0]) for item in QUESTION_TAG.findall(calls[0])]
    assert texts[ordered[0]] == f"Decide this: {originals[ordered[0]]}"
    assert texts[ordered[1]] == originals[ordered[1]]  # a new number: refused by the checks
    assert texts[ordered[2]] == originals[ordered[2]]

    res = check(signed_in, attempt["id"], asked[0]["id"], "anything")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "NO_FEEDBACK"

    for question in asked:
        body = {"question_id": question["id"], "answer": key[question["id"]]}
        signed_in.put(f"{API}/attempts/{attempt['id']}/answers", json=body)
    result = signed_in.post(f"{API}/attempts/{attempt['id']}/submit").json()
    assert result["attempt"]["score"] == 100  # the answer key did not change
    assert {q["text"] for q in result["questions"]} == set(texts.values())

    # The accepted wording is stored: the next real exam asks the AI only for what is missing
    second = start(signed_in, exam["id"], "exam")
    assert len(calls) == 2
    assert f'id="{ordered[0]}"' not in calls[1]
    again = signed_in.get(f"{API}/attempts/{second['id']}/questions").json()
    assert {q["id"]: q["text"] for q in again}[ordered[0]] == texts[ordered[0]]


def test_real_exam_is_timed_and_closes_itself(signed_in: TestClient):
    exam = make_exam(signed_in, time_limit_min=5)
    practise_all(signed_in, exam["id"])
    attempt = start(signed_in, exam["id"], "exam")
    backdate(attempt["id"], 10)
    qid = next(iter(answer_key(exam["id"])))
    res = signed_in.put(
        f"{API}/attempts/{attempt['id']}/answers", json={"question_id": qid, "answer": "x"}
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ATTEMPT_SUBMITTED"
    assert signed_in.get(f"{API}/attempts/{attempt['id']}/result").status_code == 200


def test_history_closes_an_abandoned_timed_exam(signed_in: TestClient):
    """EXM-12: a timed exam the student walked away from still ends up in the history."""
    exam = make_exam(signed_in, time_limit_min=5)
    practise_all(signed_in, exam["id"])
    attempt = start(signed_in, exam["id"], "exam")
    backdate(attempt["id"], 10)
    listed = signed_in.get(f"{API}/attempts").json()
    row = next(a for a in listed if a["id"] == attempt["id"])
    assert row["submitted_at"] is not None and row["score"] == 0


# --- Weak-topic exam (EXM-20) ---


def _topic_exam(client: TestClient) -> tuple[dict, dict[str, list[int]]]:
    """An exam with two hand-written topics, two questions each."""
    exam = make_exam(client)
    for q in client.get(f"{API}/exams/{exam['id']}/questions").json():
        client.delete(f"{API}/questions/{q['id']}")
    ids: dict[str, list[int]] = {"Loops": [], "Trees": []}
    for topic in ids:
        for n in (1, 2):
            body = {
                "type": "true_false",
                "text": f"{topic} statement number {n} holds",
                "correct_answer": "true",
                "topic": topic,
            }
            res = client.post(f"{API}/exams/{exam['id']}/questions", json=body)
            ids[topic].append(res.json()["id"])
    return exam, ids


def test_weak_topic_exam_needs_history(signed_in: TestClient):
    _topic_exam(signed_in)
    res = signed_in.post(f"{API}/exams/weak-topics", json={})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "NO_WEAK_TOPICS"


def test_weak_topic_exam_picks_the_weak_topic(signed_in: TestClient):
    exam, ids = _topic_exam(signed_in)
    aid = start(signed_in, exam["id"])["id"]
    check(signed_in, aid, ids["Loops"][0], "false")  # wrong
    check(signed_in, aid, ids["Loops"][1], "false", sure=True)  # wrong and sure: misconception
    for qid in ids["Trees"]:
        check(signed_in, aid, qid, "true")
    signed_in.post(f"{API}/attempts/{aid}/submit")
    res = signed_in.post(f"{API}/exams/weak-topics", json={"title": "Ôn chỗ yếu"})
    assert res.status_code == 201, res.text
    weak = res.json()
    assert weak["title"] == "Ôn chỗ yếu" and weak["status"] == "ready"
    assert weak["question_count"] == 2 and weak["verified_count"] == 2
    questions = signed_in.get(f"{API}/exams/{weak['id']}/questions").json()
    assert {q["topic"] for q in questions} == {"Loops"}
    assert questions[0]["text"] == "Loops statement number 2 holds"  # the misconception leads

    # the retry copy repeats the same texts: they must not be picked twice
    signed_in.post(f"{API}/attempts/{aid}/retry")
    again = signed_in.post(f"{API}/exams/weak-topics", json={}).json()
    assert again["question_count"] == 2


# --- Ask why (EXM-22) ---


def test_why_explains_once_and_stores_it(signed_in: TestClient):
    from src.models.schemas import WhyText

    exam = make_exam(signed_in, types=("multiple_choice",))
    practise_all(signed_in, exam["id"])
    question = _first(signed_in, exam["id"], "multiple_choice")
    wrong = next(o for o in question["options"] if o != question["correct_answer"])
    url = f"{API}/questions/{question['id']}/why"

    # Without AI: the stored explanation and the source sentence, nothing stored
    res = signed_in.post(url, json={"answer": wrong})
    assert res.status_code == 200, res.text
    assert res.json()["from_ai"] is False
    assert question["correct_answer"].lower() in res.json()["sentence"].lower()

    calls = []

    def explain(_system: str, user: str) -> WhyText:
        calls.append(user)
        return WhyText(text="Because the passage says so.")

    StubClient.register(WhyText, explain)
    first = signed_in.post(url, json={"answer": wrong}).json()
    assert first == {**first, "text": "Because the passage says so.", "from_ai": True}
    assert f"<student_answer>{wrong}</student_answer>" in calls[0]
    assert "<source id=" in calls[0]
    signed_in.post(url, json={"answer": wrong.upper()})  # same answer, other spelling
    assert len(calls) == 1  # served from the stored explanation

    # A fix changes the answer key: old explanations are thrown away
    signed_in.post(
        f"{API}/questions/{question['id']}/resolve",
        json={"action": "fix", "correct_answer": wrong, "force": True},
    )
    signed_in.post(url, json={"answer": question["correct_answer"]})
    assert len(calls) == 2


def test_why_needs_a_seen_question(signed_in: TestClient):
    exam = make_exam(signed_in)
    qid = next(iter(answer_key(exam["id"])))
    res = signed_in.post(f"{API}/questions/{qid}/why", json={"answer": "x"})
    assert res.status_code == 409


def test_review_list_reads_old_questions_without_a_rubric(signed_in: TestClient) -> None:
    """A question made before schema v1.6 has rubric = NULL in an upgraded database (EXM-04)."""
    from sqlalchemy import update

    from src.db import SessionLocal
    from src.models.tables import QuestionRow

    exam = make_exam(signed_in)
    with SessionLocal() as db:
        db.execute(update(QuestionRow).where(QuestionRow.exam_id == exam["id"]).values(rubric=None))
        db.commit()
    res = signed_in.get(f"{API}/exams/{exam['id']}/questions")
    assert res.status_code == 200, res.text
    assert all(q["rubric"] == [] for q in res.json())
