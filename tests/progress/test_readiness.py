"""Exam readiness per course and topic mastery after reports (PRG-02, PRG-05)."""

from fastapi.testclient import TestClient

from tests.exams.helpers import API, check, make_exam, start


def _two_topic_exam(client: TestClient) -> tuple[dict, dict[str, list[int]]]:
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
            ids[topic].append(
                client.post(f"{API}/exams/{exam['id']}/questions", json=body).json()["id"]
            )
    return exam, ids


def test_readiness_is_empty_without_exams(signed_in: TestClient):
    assert signed_in.get(f"{API}/progress/readiness").json() == []


def test_readiness_has_no_number_before_the_first_answer(signed_in: TestClient):
    _two_topic_exam(signed_in)
    rows = signed_in.get(f"{API}/progress/readiness").json()
    assert len(rows) == 1
    assert rows[0]["course_id"] is None
    assert rows[0]["percent"] is None
    assert rows[0]["topics"] == 2 and rows[0]["answered_topics"] == 0


def test_readiness_counts_unanswered_topics_as_zero(signed_in: TestClient):
    exam, ids = _two_topic_exam(signed_in)
    aid = start(signed_in, exam["id"], "survival")["id"]  # three lives: only reached ones count
    asked = signed_in.get(f"{API}/attempts/{aid}/questions").json()
    trees = [q for q in asked if q["id"] in ids["Trees"]]
    loops = [q for q in asked if q["id"] in ids["Loops"]]
    for question in trees:
        check(signed_in, aid, question["id"], "true")
    for question in loops:
        check(signed_in, aid, question["id"], "false")
    row = signed_in.get(f"{API}/progress/readiness").json()[0]
    assert row["percent"] == 50  # Trees 100 %, Loops 0 %
    assert row["answered_topics"] == 2
    assert row["weakest"][0]["topic"] == "Loops" and row["weakest"][0]["accuracy"] == 0


def test_readiness_groups_by_course(signed_in: TestClient):
    course = signed_in.post(
        f"{API}/courses", json={"code": "CSC10002", "name": "Programming", "color": "#1f56d6"}
    )
    assert course.status_code == 201, course.text
    make_exam(signed_in)  # no course
    file_id = signed_in.get(f"{API}/files").json()[0]["id"]
    body = {
        "title": "With course",
        "course_id": course.json()["id"],
        "source_file_ids": [file_id],
        "settings": {"num_questions": 5, "types": ["true_false"]},
    }
    assert signed_in.post(f"{API}/exams", json=body).status_code == 201
    rows = signed_in.get(f"{API}/progress/readiness").json()
    assert [r["course_id"] for r in rows] == [course.json()["id"], None]  # no-course row last
    assert rows[0]["code"] == "CSC10002" and rows[0]["color"] == "#1f56d6"
    assert rows[1]["code"] == "" and rows[1]["topics"] >= 1


def test_topic_mastery_skips_reported_answers(signed_in: TestClient):
    exam, ids = _two_topic_exam(signed_in)
    aid = start(signed_in, exam["id"])["id"]
    for qid in ids["Loops"] + ids["Trees"]:
        check(signed_in, aid, qid, "false")  # all wrong
    for qid in ids["Loops"]:
        body = {"reason": "wrong_answer", "attempt_id": aid}
        assert signed_in.post(f"{API}/questions/{qid}/report", json=body).status_code == 200
    signed_in.post(f"{API}/attempts/{aid}/submit")
    topics = {t["topic"]: t for t in signed_in.get(f"{API}/progress/topics").json()}
    assert "Loops" not in topics  # both answers were reported, so nothing is left to count
    assert topics["Trees"]["total"] == 2 and topics["Trees"]["correct"] == 0
