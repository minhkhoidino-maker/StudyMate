"""The answer pipeline (v2 WP07): luck checks (A21 part 2), mastery (A08), free-text and
comparison grading (A16), and `record_answer`, the one door for graded answers (seam S7)."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db import engine, utcnow
from src.exams.grading import free_text_grade
from src.models.schemas import (
    AnswerFlag,
    AnswerLogCreate,
    AnswerSource,
    Certainty,
    QuestionType,
    StarAction,
)
from src.models.tables import (
    AnswerLogRow,
    AttemptRow,
    ExamRow,
    MasteryStateRow,
    QuestionRow,
    RefereeLogRow,
    UserRow,
)
from src.practice import mastery
from src.practice.answers import record_answer
from src.practice.luck import judge, usual_seconds
from src.progress.mastery import weak_topics

API = "/api/v1"
MC, TF, SHORT = QuestionType.multiple_choice, QuestionType.true_false, QuestionType.short_answer
SURE, NOT_SURE, DONT_KNOW = Certainty.sure, Certainty.not_sure, Certainty.dont_know


# --- A21 part 2 ---------------------------------------------------------------------------------


def test_sure_and_right_counts_fully() -> None:
    assert judge(1, SURE, MC) == ([], 1)
    assert judge(1, None, MC, time_ms=20_000, usual_s=20, expected=0.6) == ([], 1)


def test_luck_counts_less_and_never_below_the_floor() -> None:
    flags, typed = judge(1, NOT_SURE, SHORT)
    assert flags == [AnswerFlag.maybe_luck] and typed == 0.5
    assert judge(1, NOT_SURE, TF)[1] < judge(1, NOT_SURE, MC)[1] < typed
    assert judge(1, SURE, SHORT, expected=0.1) == ([AnswerFlag.maybe_luck], 0.5)
    assert judge(1, NOT_SURE, TF, expected=0.1)[1] == 0.3


def test_wrong_answers_and_dont_know_count_fully() -> None:
    assert judge(0, NOT_SURE, MC, expected=0.1) == ([], 1)
    assert judge(0, DONT_KNOW, MC, time_ms=10, usual_s=60) == ([AnswerFlag.dont_know], 1)


def test_rapid_guesses_do_not_count() -> None:
    assert judge(1, SURE, MC, time_ms=1500, usual_s=20) == ([AnswerFlag.rapid_guess], 0)
    assert judge(0, None, MC, time_ms=1500, usual_s=20)[1] == 0
    assert judge(1, SURE, SHORT, time_ms=11_000, usual_s=600)[1] == 1  # never above 10 seconds


def test_usual_time_is_the_median_once_there_are_five() -> None:
    assert usual_seconds(MC, 40) == pytest.approx(20.1, abs=0.1)
    assert usual_seconds(MC, 40, [1000, 9000, 9000, 9000]) > 20
    assert usual_seconds(MC, 40, [1000, 8000, 9000, 10_000, 90_000]) == 9


# --- A08 ----------------------------------------------------------------------------------------


def after(credits: list[float], qtype: QuestionType = MC, **more) -> float:
    known = mastery.PRIOR
    for credit in credits:
        known = mastery.bkt_update(known, credit, qtype, **more)
    return known


def test_right_answers_raise_and_wrong_answers_lower_mastery() -> None:
    assert after([1]) > mastery.PRIOR > after([0])
    assert after([1]) > after([0.5]) > after([0])
    assert after([1], SHORT) > after([1], MC) > after([1], TF)  # harder to guess, says more
    assert after([1], weight=0) == mastery.PRIOR
    assert after([1], weight=0.5) < after([1])


def test_a_sure_mistake_costs_more() -> None:
    known = after([1, 1])
    unsure = mastery.bkt_update(known, 0, MC)
    assert mastery.bkt_update(known, 0, MC, certainty=SURE) < unsure
    assert mastery.elo_update(0, 0, 0, 0, certainty=SURE)[0] < mastery.elo_update(0, 0, 0, 0)[0]


def test_weak_needs_three_answers_and_strong_recent_ones() -> None:
    assert not mastery.is_weak(after([0, 0]), 2)
    assert mastery.is_weak(after([0, 0, 0]), 3)
    assert not mastery.is_weak(after([1, 1, 1]), 3)
    assert mastery.is_weak(after([1] * 6 + [0.5] + [0] * 3), 10)  # 65 %, the last three wrong
    assert not mastery.is_weak(after([0] * 10 + [1] * 10), 20)  # learned since
    assert mastery.is_strong(after([1] * 5), 5)


def test_elo_moves_the_student_and_the_question_apart() -> None:
    ability, difficulty = mastery.elo_update(0, 0, 1, 0)
    assert ability == pytest.approx(0.2) and difficulty == pytest.approx(-0.1)
    late = mastery.elo_update(0, 0, 1, 40)[0]
    assert 0 < late < ability  # later answers move less


def test_forgetting_fades_toward_the_prior() -> None:
    now = utcnow()
    assert mastery.current(0.9, now, now) == pytest.approx(0.9)
    half = mastery.current(0.9, now - timedelta(days=21), now)
    assert half == pytest.approx(0.6)
    assert mastery.current(0.1, now - timedelta(days=90), now) == 0.1  # never rises by waiting


def test_a_weak_prerequisite_is_reviewed_first() -> None:
    needs = {3: [2], 2: [1], 5: [4]}
    assert mastery.review_first(3, {1, 2, 3}, needs) == 1
    assert mastery.review_first(3, {1, 3}, needs) is None  # 2 is known, so 3 is the problem
    assert mastery.review_first(5, {5}, needs) is None
    assert mastery.review_first(1, {1, 2}, {1: [2], 2: [1]}) == 2  # a circle ends


# --- A16 ----------------------------------------------------------------------------------------

REFERENCE = "Đệ quy là hàm tự gọi lại chính nó và cần trường hợp cơ sở để dừng"


def test_free_text_always_gets_a_grade() -> None:
    assert free_text_grade(REFERENCE, REFERENCE) == (1, 0.85, [])
    credit, sure, missing = free_text_grade(REFERENCE, "con mèo ngủ")
    assert credit == 0 and sure == 0.85 and "quy" in missing
    credit, sure, missing = free_text_grade(REFERENCE, "Đệ quy là hàm tự gọi lại chính nó")
    assert 0 < credit < 1 and 0.5 <= sure < 0.85 and "dừng" in missing


def test_a_negation_or_number_changed_is_not_full_credit() -> None:
    assert free_text_grade("Nước sôi ở 100 độ", "Nước sôi ở 90 độ")[0] < 1
    credit, sure, _ = free_text_grade("Hàm này trả về giá trị", "Hàm này không trả về giá trị")
    assert credit == 0.5 and sure == 0.5


# --- In the app -----------------------------------------------------------------------------------


def make_asset(client: TestClient, content: dict | None = None, book: str = "OOP") -> dict:
    book_id = client.post(f"{API}/books", json={"name": book}).json()["id"]
    content = content or {"format": "text", "markdown": "Đệ quy"}
    res = client.post(f"{API}/books/{book_id}/assets", json={"title": "Đệ quy", "content": content})
    assert res.status_code == 201, res.text
    return res.json()


def answer(asset_id: int, credit: float, **more) -> AnswerLogCreate:
    return AnswerLogCreate(source=AnswerSource.quiz_game, asset_id=asset_id, credit=credit, **more)


def test_wrong_answers_make_an_asset_weak_and_right_ones_clear_it(signed_in: TestClient) -> None:
    asset = make_asset(signed_in)
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalars(select(UserRow)).one()
        for _ in range(3):
            record_answer(db, user, answer(asset["id"], 0))
        [weak] = weak_topics(db, user)
        assert weak.asset_id == asset["id"] and weak.weak_since is not None
        assert weak.book_id == asset["book_id"] and weak.course_id is not None
        for _ in range(6):
            record_answer(db, user, answer(asset["id"], 1, certainty=SURE))
        assert weak_topics(db, user) == []
        state = db.scalars(select(MasteryStateRow)).one()
        assert state.answers == 9 and state.correct == 6 and state.weak_since is None
    [shown] = signed_in.get(f"{API}/progress/mastery").json()
    assert shown["title"] == "Đệ quy" and shown["strong"] is True
    assert signed_in.get(f"{API}/progress/mastery?weak_only=true").json() == []
    signed_in.delete(f"{API}/assets/{asset['id']}")
    assert signed_in.get(f"{API}/progress/mastery").json() == []


def test_dont_know_is_wrong_and_earns_no_stars(signed_in: TestClient, monkeypatch) -> None:
    given = []
    award = lambda db, user, action, inputs=None: given.append((action, inputs))  # noqa: E731
    monkeypatch.setattr("src.practice.answers.stars.award", award)
    asset = make_asset(signed_in)
    given.clear()  # the stars for making the asset itself
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalars(select(UserRow)).one()
        row = record_answer(db, user, answer(asset["id"], 1, certainty=DONT_KNOW))
        assert row.credit == 0 and row.flags == ["dont_know"] and given == []
        row = record_answer(db, user, answer(asset["id"], 1, certainty=NOT_SURE))
    [(action, inputs)] = given
    assert action == StarAction.answer_correct and inputs["answer_id"] == row.id
    assert row.credit_weight == 0.5


def test_an_exam_goes_through_the_same_door(signed_in: TestClient) -> None:
    asset = make_asset(signed_in)
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalars(select(UserRow)).one()
        exam = ExamRow(user_id=user.id, title="Đề 1", status="ready")
        db.add(exam)
        db.flush()
        exam_id = exam.id
        rows = [
            QuestionRow(
                exam_id=exam_id, asset_id=asset["id"], position=n, type=MC.value, text=f"Câu {n}?",
                options=["a", "b", "c", "d"], correct_answer="a", explanation="", status="verified",
            )
            for n in range(1, 5)
        ]  # fmt: skip
        db.add_all(rows)
        attempt = AttemptRow(exam_id=exam_id, user_id=user.id, mode="exam")
        db.add(attempt)
        db.commit()
        ids = [row.id for row in rows]
    url = f"{API}/attempts/{attempt.id}"
    marks = [
        {"answer": "a", "certainty": "sure", "time_ms": 15_000},
        {"answer": "a", "certainty": "not_sure", "time_ms": 15_000},
        {"answer": "a", "certainty": "sure", "time_ms": 300},
        {"answer": "a", "certainty": "dont_know"},
    ]
    for question_id, mark in zip(ids, marks, strict=True):
        body = {"question_id": question_id, **mark}
        res = signed_in.put(f"{url}/answers", json=body)
        assert res.status_code == 200, res.text
    result = signed_in.post(f"{url}/submit").json()
    assert result["attempt"]["score"] == 75  # "Don't know" is wrong even with the right letter
    assert result["certainty"]["sure_right"] == 2 and result["certainty"]["guess_right"] == 1
    signed_in.post(f"{url}/submit")
    with Session(engine) as db:
        logs = db.scalars(select(AnswerLogRow).order_by(AnswerLogRow.question_id)).all()
        assert [log.flags for log in logs] == [[], ["maybe_luck"], ["rapid_guess"], ["dont_know"]]
        assert logs[2].credit_weight == 0 and {log.asset_id for log in logs} == {asset["id"]}
        assert db.scalars(select(MasteryStateRow)).one().answers == 3  # the rapid guess is out
        assert db.get(QuestionRow, ids[0]).difficulty_elo < 0  # got easier
        assert db.get(QuestionRow, ids[2]).difficulty_elo is None


def test_an_exam_can_be_finished_when_its_book_is_in_the_trash(signed_in: TestClient) -> None:
    asset = make_asset(signed_in)
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalars(select(UserRow)).one()
        exam = ExamRow(user_id=user.id, title="Đề 2", status="ready")
        db.add(exam)
        db.flush()
        question = QuestionRow(
            exam_id=exam.id, asset_id=asset["id"], position=1, type=TF.value, text="Đúng?",
            options=[], correct_answer="true", explanation="", status="verified",
        )  # fmt: skip
        attempt = AttemptRow(exam_id=exam.id, user_id=user.id, mode="exam")
        db.add_all([question, attempt])
        db.commit()
    url = f"{API}/attempts/{attempt.id}"
    signed_in.put(f"{url}/answers", json={"question_id": question.id, "answer": "true"})
    assert signed_in.delete(f"{API}/books/{asset['book_id']}").status_code == 204
    assert signed_in.post(f"{url}/submit").json()["attempt"]["score"] == 100
    assert signed_in.get(f"{API}/progress/mastery").json() == []


TCP, UDP = "TCP tin cậy, có bắt tay ba bước", "UDP nhanh, không bảo đảm"
PANELS = [
    {"title": "Mẫu", "details": [TCP, UDP]},
    {"title": "Bài làm", "details": [TCP]},
    {"title": "Bài làm 2", "details": [f"{TCP}, {UDP}"]},
]


def test_a_comparison_is_graded_against_its_reference_panel(signed_in: TestClient) -> None:
    content = {"format": "comparison", "panels": PANELS, "reference_panel": 0}
    asset = make_asset(signed_in, content)
    url = f"{API}/assets/{asset['id']}/grade"
    first = signed_in.post(url, json={"certainty": "sure"})
    assert first.status_code == 200, first.text
    partly, full = first.json()["panels"]
    assert full["panel"] == 2 and full["credit"] == 1 and full["missing"] == []
    assert 0 < partly["credit"] < 1 and "udp" in partly["missing"]
    assert first.json()["credit"] == pytest.approx((partly["credit"] + 1) / 2, abs=0.01)
    assert signed_in.post(url, json={}).json() == first.json()
    with Session(engine) as db:
        assert len(db.scalars(select(AnswerLogRow)).all()) == 1  # the same text is logged once


HALF = "TCP tin cậy, dùng ba lượt chào hỏi để nối"


def ask_ai(monkeypatch, credit: float, reason: str, confidence: float = 0.9) -> None:
    class FakeAI:
        def generate_json(self, system, prompt, schema):
            return schema(credit=credit, reason=reason, confidence=confidence)

        def answered_name(self) -> str:
            return "fake"

    monkeypatch.setattr("src.referee.service.ai_available", lambda user: True)
    monkeypatch.setattr("src.referee.service._client", lambda db, user, tier: FakeAI())


@pytest.mark.parametrize(
    ("reason", "confidence", "by"),
    [
        ("'ba lượt chào hỏi' chính là bắt tay ba bước", 0.9, "ai"),
        ("Good answer", 0.9, "rules"),  # points to nothing in the answer
        ("'ba lượt chào hỏi' chính là bắt tay ba bước", 0.3, "rules"),  # AI is not sure
    ],
)
def test_ai_grades_an_unsure_panel_only_with_evidence(
    signed_in: TestClient, monkeypatch, reason: str, confidence: float, by: str
) -> None:
    ask_ai(monkeypatch, 1, reason, confidence)
    monkeypatch.setattr(
        "src.practice.comparison.free_text_grade", lambda reference, answer: (0.5, 0.5, ["tay"])
    )
    panels = [PANELS[0], {"title": "Bài làm", "details": [HALF]}]
    content = {"format": "comparison", "panels": panels, "reference_panel": 0}
    asset = make_asset(signed_in, content)
    [panel] = signed_in.post(f"{API}/assets/{asset['id']}/grade", json={}).json()["panels"]
    assert panel["graded_by"] == by and panel["credit"] == (1 if by == "ai" else 0.5)
    with Session(engine) as db:
        [log] = db.scalars(select(RefereeLogRow).where(RefereeLogRow.algorithm == "A16")).all()
        assert log.outcome == ("used_ai" if by == "ai" else "kept_algorithm")


def test_comparisons_without_a_reference_and_other_students(signed_in: TestClient) -> None:
    asset = make_asset(signed_in, {"format": "comparison", "panels": PANELS})
    url = f"{API}/assets/{asset['id']}/grade"
    assert signed_in.post(url, json={}).status_code == 422
    other = TestClient(signed_in.app)
    body = {"name": "Bo", "email": "bo@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    assert other.post(f"{API}/auth/signup", json=body).status_code == 201
    assert other.post(url, json={}).status_code == 404
