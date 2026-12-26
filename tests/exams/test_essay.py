"""Essay questions graded by rubric, and reading a photo of a handwritten answer
(EXM-24, EXM-25)."""

from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.exams import grading, service
from src.exams.checks import structure_problem
from src.models.schemas import (
    EssayGrade,
    GeneratedQuestion,
    OcrResult,
    QuestionType,
    RubricCriterion,
    RubricScore,
)
from tests.exams.helpers import API, check, make_exam, start

MODEL = "A function calls itself on a smaller input and stops at a base case."
RUBRIC = [
    {"name": "Correct idea", "weight": 60},
    {"name": "Clear steps", "weight": 40},
]
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def _essay_exam(client: TestClient) -> tuple[int, int]:
    """An exam with one own essay question (own questions start verified)."""
    exam = make_exam(client)
    body = {
        "type": "essay",
        "text": "Explain recursion and why it needs a base case.",
        "correct_answer": MODEL,
        "rubric": RUBRIC,
    }
    res = client.post(f"{API}/exams/{exam['id']}/questions", json=body)
    assert res.status_code == 201, res.text
    assert res.json()["rubric"] == RUBRIC
    return exam["id"], res.json()["id"]


def _grade(scores: tuple[float, float], confidence: float = 0.9):
    def fixture(system, user):
        assert "<rubric>" in user and "rubric" in system.lower()
        return EssayGrade(
            scores=[  # out of order on purpose: matched by name
                RubricScore(name="clear steps", score=scores[1], comment="ok"),
                RubricScore(name="Correct idea", score=scores[0], comment="good"),
            ],
            reason="Good start",
            confidence=confidence,
        )

    return fixture


def test_weighted_credit_rounds_to_quarters():
    rubric = [RubricCriterion(name="a", weight=60), RubricCriterion(name="b", weight=40)]
    scores = [RubricScore(name="a", score=1), RubricScore(name="b", score=0.5)]
    assert grading.weighted_credit(rubric, scores) == 0.75  # 0.8 → nearest quarter


def test_rubric_weights_must_add_up():
    q = GeneratedQuestion(
        type=QuestionType.essay,
        text="Explain",
        correct_answer=MODEL,
        explanation="",
        topic="",
        source_chunk_id=0,
        rubric=[RubricCriterion(name="a", weight=50), RubricCriterion(name="b", weight=40)],
    )
    assert structure_problem(q) == "rubric weights must add up to 100"


def test_default_rubric_follows_language():
    assert grading.default_rubric(True)[0].name == "Đúng và đủ ý"
    assert sum(c.weight for c in grading.default_rubric(False)) == 100


def test_essay_graded_by_rubric(signed_in: TestClient):
    exam_id, qid = _essay_exam(signed_in)
    StubClient.register(EssayGrade, _grade((1, 0.5)))
    aid = start(signed_in, exam_id)["id"]
    res = check(signed_in, aid, qid, "It calls itself on a smaller input and stops at a base case")
    assert res.status_code == 200, res.text
    answer = next(a for a in res.json()["attempt"]["answers"] if a["question_id"] == qid)
    assert answer["credit"] == 0.75 and answer["graded_by"] == "ai"
    assert [s["name"] for s in answer["rubric_scores"]] == ["Correct idea", "Clear steps"]


def _named(*names: str, seen: list[str] | None = None):
    """An AI that gives every criterion full marks under the names it is told to use."""

    def fixture(system, user):
        if seen is not None:
            seen.append(user)
        scores = [RubricScore(name=n, score=1, evidence="calls itself") for n in names]
        return EssayGrade(scores=scores, reason="All there", confidence=0.9)

    return fixture


def _check_model(client: TestClient) -> dict:
    exam_id, qid = _essay_exam(client)
    aid = start(client, exam_id)["id"]
    res = check(client, aid, qid, MODEL)
    assert res.status_code == 200, res.text
    return next(a for a in res.json()["attempt"]["answers"] if a["question_id"] == qid)


def test_weight_copied_into_the_criterion_name_still_counts(signed_in: TestClient):
    """The AI copied "Correct idea (60%)" from the request, and a right essay got 0 points."""
    StubClient.register(EssayGrade, _named("Correct idea (60%)", "- Clear steps: 40%"))
    answer = _check_model(signed_in)
    assert answer["credit"] == 1 and answer["graded_by"] == "ai"
    assert answer["grade_confidence"] >= 0.6
    assert [s["score"] for s in answer["rubric_scores"]] == [1, 1]


def test_the_ai_is_not_shown_the_weights(signed_in: TestClient):
    seen: list[str] = []
    StubClient.register(EssayGrade, _named("Correct idea", "Clear steps", seen=seen))
    _check_model(signed_in)
    rubric = seen[0].split("<rubric>")[1].split("</rubric>")[0]
    assert rubric.split("\n") == ["", "- Correct idea", "- Clear steps", ""]


def test_scores_for_unknown_criteria_are_not_a_zero(signed_in: TestClient):
    """No name is ours: graded by key words and marked "check yourself", never a silent 0."""
    StubClient.register(EssayGrade, _named("Grammar", "Style"))
    answer = _check_model(signed_in)
    assert answer["graded_by"] == "fallback" and answer["credit"] == 1
    assert answer["grade_confidence"] < 0.6


def test_a_skipped_criterion_says_check_yourself(signed_in: TestClient):
    StubClient.register(EssayGrade, _named("Correct idea"))
    answer = _check_model(signed_in)
    assert answer["credit"] == 0.5 and answer["grade_confidence"] < 0.6  # 60 of 100 → 0.5


def test_criterion_key():
    key = grading.criterion_key
    assert key("- Correct idea (60%)") == key("1. correct  idea: 60 %") == "correct idea"
    assert key("Đúng và đủ ý [50%]") == "dung va du y"
    assert key("Top 10 facts") == "top 10 facts" and key("50%") == "50%"


def test_big_gap_with_key_words_lowers_confidence(signed_in: TestClient):
    exam_id, qid = _essay_exam(signed_in)
    StubClient.register(EssayGrade, _grade((1, 1), confidence=0.95))  # full marks...
    aid = start(signed_in, exam_id)["id"]
    res = check(signed_in, aid, qid, "Bananas are yellow")  # ...for an off-topic answer
    answer = next(a for a in res.json()["attempt"]["answers"] if a["question_id"] == qid)
    assert answer["grade_confidence"] < 0.6


def test_essay_without_ai_uses_key_words(signed_in: TestClient):
    exam_id, qid = _essay_exam(signed_in)
    aid = start(signed_in, exam_id)["id"]
    res = check(signed_in, aid, qid, MODEL)
    answer = next(a for a in res.json()["attempt"]["answers"] if a["question_id"] == qid)
    assert answer["graded_by"] == "fallback" and answer["credit"] == 1
    assert answer["grade_confidence"] == 0.3


def _photo(client: TestClient, aid: int, qid: int, data: bytes = PNG, mime: str = "image/png"):
    return client.post(
        f"{API}/attempts/{aid}/photo",
        data={"question_id": str(qid)},
        files={"file": ("answer.png", data, mime)},
    )


def test_photo_is_read_into_text(signed_in: TestClient):
    exam_id, qid = _essay_exam(signed_in)
    StubClient.register(OcrResult, lambda s, u: OcrResult(text="f(n) = n * f(n-1)", confidence=0.8))
    aid = start(signed_in, exam_id)["id"]
    res = _photo(signed_in, aid, qid)
    assert res.status_code == 200, res.text
    assert res.json()["text"] == "f(n) = n * f(n-1)"
    answers = signed_in.get(f"{API}/attempts").json()[0]["answers"]
    assert all(a["answer"] == "" for a in answers)  # nothing saved: the student checks it first


def test_photo_rules(signed_in: TestClient):
    exam_id, qid = _essay_exam(signed_in)
    aid = start(signed_in, exam_id)["id"]
    assert _photo(signed_in, aid, qid, b"not an image").status_code == 415
    other = next(
        q["id"] for q in signed_in.get(f"{API}/attempts/{aid}/questions").json() if q["id"] != qid
    )
    assert _photo(signed_in, aid, other).status_code == 422
    assert _photo(signed_in, aid, qid).status_code == 503  # no OCR fixture: the AI is down


def test_essay_file_upload_reads_md_code_and_pdf_without_ai(signed_in: TestClient):
    import io

    from pypdf import PdfWriter

    exam_id, qid = _essay_exam(signed_in)
    aid = start(signed_in, exam_id)["id"]
    other = next(
        q["id"] for q in signed_in.get(f"{API}/attempts/{aid}/questions").json() if q["id"] != qid
    )

    md_bytes = b"# Base Case\nRecursion stops when `n == 0`."
    md_res = signed_in.post(
        f"{API}/attempts/{aid}/file",
        data={"question_id": str(qid)},
        files={"file": ("solution.md", md_bytes, "text/markdown")},
    )
    assert md_res.status_code == 200, md_res.text
    assert "Base Case" in md_res.json()["text"]

    cpp_bytes = b"int fact(int n) { return n <= 1 ? 1 : n * fact(n-1); }"
    cpp_res = signed_in.post(
        f"{API}/attempts/{aid}/file",
        data={"question_id": str(qid)},
        files={"file": ("fact.cpp", cpp_bytes, "text/plain")},
    )
    assert cpp_res.status_code == 200, cpp_res.text
    assert "```cpp" in cpp_res.json()["text"] and "**fact.cpp**" in cpp_res.json()["text"]

    # Valid blank/text PDF parses cleanly via parsing.extract_pages without AI
    buf = io.BytesIO()
    PdfWriter().add_blank_page(width=200, height=200)
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    w.write(buf)
    pdf_res = signed_in.post(
        f"{API}/attempts/{aid}/file",
        data={"question_id": str(qid)},
        files={"file": ("notes.pdf", buf.getvalue(), "application/pdf")},
    )
    assert pdf_res.status_code == 200

    # Validation / limits: non-essay (422), unsupported ext / binary (415), too large (413)
    assert (
        signed_in.post(
            f"{API}/attempts/{aid}/file",
            data={"question_id": str(other)},
            files={"file": ("a.md", b"hello", "text/markdown")},
        ).status_code
        == 422
    )
    assert (
        signed_in.post(
            f"{API}/attempts/{aid}/file",
            data={"question_id": str(qid)},
            files={"file": ("bad.exe", b"MZ", "application/octet-stream")},
        ).status_code
        == 415
    )
    assert (
        signed_in.post(
            f"{API}/attempts/{aid}/file",
            data={"question_id": str(qid)},
            files={"file": ("bin.py", b"\x00\x01\x02", "text/plain")},
        ).status_code
        == 415
    )
    big = b"a" * (service.MAX_PHOTO_MB * 1024 * 1024 + 10)
    assert (
        signed_in.post(
            f"{API}/attempts/{aid}/file",
            data={"question_id": str(qid)},
            files={"file": ("huge.md", big, "text/markdown")},
        ).status_code
        == 413
    )
