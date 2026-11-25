"""Smart cross-referencing tests: question -> matching lecture pages (EXM-21, LIB-06)."""

from fastapi.testclient import TestClient

from src.db import SessionLocal
from src.models.tables import ChunkRow
from src.retrieval import search as search_module
from tests.exams.helpers import API, answer_key, check, make_exam, practise_all, start

LECTURE_A = (
    "Recursion is a technique where a function calls itself to solve smaller subproblems. "
    "Every recursion needs a base case to stop infinite calls. "
    "A stack overflow happens when recursion never reaches the base case. "
) * 25

LECTURE_B = (
    "Lecture notes on recursion, function calls, and base case termination. "
    "A recursive function calls itself to solve smaller subproblems until the base case stops it. "
    "Without a base case, recursive calls exhaust the call stack and cause a stack overflow. "
    "Memoization caches recursive subproblem results in a table. "
) * 15

UNRELATED_LECTURE = (
    "Photosynthesis converts sunlight into chemical energy inside plant chloroplasts. "
    "Chlorophyll pigments absorb red and blue wavelengths of light. "
) * 15


def _upload(client: TestClient, name: str, text: str, course_id: int | None = None) -> dict:
    data = {"course_id": str(course_id)} if course_id is not None else {}
    res = client.post(
        f"{API}/files",
        files={"file": (name, text.encode(), "text/plain")},
        data=data,
    )
    assert res.status_code == 202, res.text
    return res.json()


def _create_course(client: TestClient, code: str, name: str) -> dict:
    res = client.post(f"{API}/courses", json={"code": code, "name": name})
    assert res.status_code == 201, res.text
    return res.json()


def _first_question(client: TestClient, exam_id: int) -> dict:
    questions = client.get(f"{API}/exams/{exam_id}/questions").json()
    assert questions
    return questions[0]


def test_references_hidden_for_unseen_question(signed_in: TestClient) -> None:
    """EXM-16: unseen questions must not reveal cross-references."""
    exam = make_exam(signed_in)
    qid = next(iter(answer_key(exam["id"])))
    res = signed_in.get(f"{API}/questions/{qid}/references")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "QUESTION_HIDDEN"


def test_references_include_primary_source_and_related_lecture(signed_in: TestClient) -> None:
    """EXM-21, LIB-06: primary source comes first, followed by related lecture pages."""
    file_a = _upload(signed_in, "lecture-recursion-1.txt", LECTURE_A)
    file_b = _upload(signed_in, "lecture-recursion-2.txt", LECTURE_B)
    _upload(signed_in, "biology.txt", UNRELATED_LECTURE)

    exam_res = signed_in.post(
        f"{API}/exams",
        json={
            "title": "Recursion Quiz",
            "source_file_ids": [file_a["id"]],
            "settings": {"num_questions": 5, "types": ["multiple_choice"]},
        },
    )
    assert exam_res.status_code == 201, exam_res.text
    exam = exam_res.json()
    practise_all(signed_in, exam["id"])
    q = _first_question(signed_in, exam["id"])

    res = signed_in.get(f"{API}/questions/{q['id']}/references")
    assert res.status_code == 200, res.text
    refs = res.json()
    assert len(refs) >= 2
    assert refs[0]["file_id"] == file_a["id"]
    assert refs[0]["score"] == 1.0
    assert refs[0]["page"] >= 1
    assert refs[0]["snippet"]
    returned_file_ids = [r["file_id"] for r in refs]
    assert file_b["id"] in returned_file_ids
    # Each (file_id, page) pair appears at most once
    assert len({(r["file_id"], r["page"]) for r in refs}) == len(refs)


def test_references_work_for_manual_question_without_source_chunk(signed_in: TestClient) -> None:
    """Manually added questions (source_chunk_id=None) still cross-reference lecture files."""
    exam = make_exam(signed_in)
    _upload(signed_in, "lecture-memoization.txt", LECTURE_B)
    add_res = signed_in.post(
        f"{API}/exams/{exam['id']}/questions",
        json={
            "type": "short_answer",
            "text": "What happens when recursion has no base case?",
            "correct_answer": "stack overflow",
            "explanation": "Recursive calls exhaust the call stack.",
            "topic": "recursion",
        },
    )
    assert add_res.status_code == 201, add_res.text
    qid = add_res.json()["id"]

    # Manual questions have no static source_chunk_id
    assert signed_in.get(f"{API}/questions/{qid}/source").status_code == 404

    # Smart cross-referencing still locates the theory page
    refs_res = signed_in.get(f"{API}/questions/{qid}/references")
    assert refs_res.status_code == 200, refs_res.text
    refs = refs_res.json()
    assert len(refs) >= 1
    assert refs[0]["page"] >= 1
    assert refs[0]["snippet"]


def test_references_recover_when_original_source_file_is_deleted(signed_in: TestClient) -> None:
    """Deleting the original file falls back to another matching lecture file in Library."""
    file_a = _upload(signed_in, "lecture-orig.txt", LECTURE_A)
    file_b = _upload(signed_in, "lecture-backup.txt", LECTURE_B)
    exam_res = signed_in.post(
        f"{API}/exams",
        json={
            "title": "Orig Quiz",
            "source_file_ids": [file_a["id"]],
            "settings": {"num_questions": 5, "types": ["multiple_choice"]},
        },
    )
    assert exam_res.status_code == 201, exam_res.text
    exam = exam_res.json()
    practise_all(signed_in, exam["id"])
    q = _first_question(signed_in, exam["id"])

    # Delete original source file
    assert signed_in.delete(f"{API}/files/{file_a['id']}").status_code == 204
    assert signed_in.get(f"{API}/questions/{q['id']}/source").status_code == 404

    # Cross-referencing recovers using the remaining lecture file
    refs_res = signed_in.get(f"{API}/questions/{q['id']}/references")
    assert refs_res.status_code == 200, refs_res.text
    refs = refs_res.json()
    assert refs and refs[0]["file_id"] == file_b["id"]


def test_references_prioritize_same_course_files(signed_in: TestClient) -> None:
    """Files belonging to the exam's course rank ahead of other courses."""
    course_cs = _create_course(signed_in, "CSC101", "Algorithms")
    course_other = _create_course(signed_in, "OTH999", "Other")
    _upload(signed_in, "other-course-rec.txt", LECTURE_B, course_id=course_other["id"])
    same_course = _upload(signed_in, "cs-course-rec.txt", LECTURE_B, course_id=course_cs["id"])
    seed_file = _upload(signed_in, "seed.txt", LECTURE_A, course_id=course_cs["id"])

    exam_res = signed_in.post(
        f"{API}/exams",
        json={
            "title": "CS Exam",
            "course_id": course_cs["id"],
            "source_file_ids": [seed_file["id"]],
            "settings": {"num_questions": 5, "types": ["multiple_choice"]},
        },
    )
    assert exam_res.status_code == 201, exam_res.text
    exam = exam_res.json()
    add_res = signed_in.post(
        f"{API}/exams/{exam['id']}/questions",
        json={
            "type": "short_answer",
            "text": "How does memoization help recursive subproblems?",
            "correct_answer": "caches recursive subproblem results in a table",
            "topic": "memoization",
        },
    )
    assert add_res.status_code == 201, add_res.text
    qid = add_res.json()["id"]

    refs = signed_in.get(f"{API}/questions/{qid}/references", params={"limit": 1}).json()
    assert len(refs) == 1
    assert refs[0]["file_id"] == same_course["id"]


def test_references_return_empty_when_no_relevant_files_exist(signed_in: TestClient) -> None:
    """When no library file matches above RETRIEVAL_MIN_SCORE, return an empty list."""
    exam = make_exam(signed_in)
    add_res = signed_in.post(
        f"{API}/exams/{exam['id']}/questions",
        json={
            "type": "short_answer",
            "text": "Explain quantum chromodynamics quark confinement.",
            "correct_answer": "gluon flux tube",
            "topic": "quantum physics",
        },
    )
    assert add_res.status_code == 201, add_res.text
    qid = add_res.json()["id"]

    res = signed_in.get(f"{API}/questions/{qid}/references")
    assert res.status_code == 200
    assert res.json() == []


def test_references_respect_limit_and_validate_bounds(signed_in: TestClient) -> None:
    """Query param `limit` caps results and rejects out-of-range values."""
    file_a = _upload(signed_in, "rec-1.txt", LECTURE_A)
    _upload(signed_in, "rec-2.txt", LECTURE_B)
    exam_res = signed_in.post(
        f"{API}/exams",
        json={
            "title": "Limit Quiz",
            "source_file_ids": [file_a["id"]],
            "settings": {"num_questions": 5, "types": ["multiple_choice"]},
        },
    )
    exam = exam_res.json()
    key = answer_key(exam["id"])
    attempt = start(signed_in, exam["id"])
    qid = next(iter(key))
    assert check(signed_in, attempt["id"], qid, "wrong").status_code == 200

    res = signed_in.get(f"{API}/questions/{qid}/references", params={"limit": 1})
    assert res.status_code == 200
    assert len(res.json()) == 1
    url = f"{API}/questions/{qid}/references"
    assert signed_in.get(url, params={"limit": 0}).status_code == 422
    assert signed_in.get(url, params={"limit": 6}).status_code == 422


def test_references_enforces_user_ownership(signed_in: TestClient) -> None:
    """Another user's question returns 404 NOT_FOUND."""
    from src.main import app

    exam = make_exam(signed_in)
    practise_all(signed_in, exam["id"])
    qid = _first_question(signed_in, exam["id"])["id"]

    other = TestClient(app)
    signup = other.post(
        f"{API}/auth/signup",
        json={
            "email": "other@example.com",
            "password": "password123",
            "confirm_password": "password123",
            "name": "Other",
        },
    )
    assert signup.status_code == 201
    res = other.get(f"{API}/questions/{qid}/references")
    assert res.status_code == 404


def test_references_use_hybrid_embeddings_across_languages(
    signed_in: TestClient, monkeypatch
) -> None:
    """When embeddings exist, semantic similarity links Vietnamese questions to English lectures."""
    exam = make_exam(signed_in)
    lecture = _upload(signed_in, "english-lecture.txt", LECTURE_B)
    with SessionLocal() as db:
        for chunk in db.query(ChunkRow).filter(ChunkRow.file_id == lecture["id"]):
            chunk.embedding = [1.0, 0.0]
        db.commit()
    monkeypatch.setattr(search_module, "_query_vector", lambda _q: [1.0, 0.0])

    add_res = signed_in.post(
        f"{API}/exams/{exam['id']}/questions",
        json={
            "type": "short_answer",
            "text": "Trường hợp cơ sở trong đệ quy dùng để làm gì?",
            "correct_answer": "dừng lời gọi đệ quy",
            "topic": "đệ quy",
        },
    )
    assert add_res.status_code == 201, add_res.text
    qid = add_res.json()["id"]

    refs = signed_in.get(f"{API}/questions/{qid}/references").json()
    assert refs and any(r["file_id"] == lecture["id"] for r in refs)
