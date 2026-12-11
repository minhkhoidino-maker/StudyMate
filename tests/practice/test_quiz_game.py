"""Quiz game "Luyện liên tục" (A14, v2 WP15): FSRS, the picker, sessions of 15, the 30 s gate,
"3 wrong answers and it stops", records per Course, study time and due-card review missions."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.db import engine
from src.models.schemas import CardState
from src.models.tables import (
    QuestionRow,
    QuizSessionRow,
    ReviewCardRow,
    StudyTimeEventRow,
    UserRow,
)
from src.planner import work
from src.planner.service import _card_reviews
from src.practice import fsrs, picker

API = "/api/v1"
NOW = datetime(2026, 12, 1, tzinfo=UTC)
CARDS = [{"front": f"Term {n}", "back": f"Meaning number {n}"} for n in range(20)]


# --- Pure parts --------------------------------------------------------------------------------


def test_good_answers_space_a_card_further_and_again_brings_it_back_soon() -> None:
    state, s1, d, due1 = fsrs.review(CardState.new, 0, 0, None, NOW, fsrs.GOOD)
    _, s2, _, due2 = fsrs.review(state, s1, d, NOW, due1, fsrs.GOOD)
    assert (due2 - due1) > (due1 - NOW) and s2 > s1
    lapsed, s3, d3, due3 = fsrs.review(state, s2, d, due1, due2, fsrs.AGAIN)
    assert lapsed == CardState.relearning and due3 - due2 == timedelta(minutes=10)
    assert s3 <= s2 and d3 > d


def test_recall_is_ninety_percent_after_stability_days() -> None:
    assert round(fsrs.recall(10, 10), 3) == 0.9 and fsrs.interval(10) == 10


def test_grades_come_from_credit_certainty_and_speed() -> None:
    assert fsrs.grade_of(0) == fsrs.AGAIN and fsrs.grade_of(0.6) == fsrs.HARD
    assert fsrs.grade_of(1) == fsrs.GOOD and fsrs.grade_of(1, sure=True, fast=True) == fsrs.EASY


def test_the_picker_prefers_weak_and_forgotten_skips_recent_and_mixes_courses() -> None:
    weak = (1, 1, 0.1, 0.2, 0.75, True)
    strong = (2, 1, 0.9, 0.95, 0.75, True)
    other = (3, 2, 0.5, None, 0.75, False)
    assert picker.score(weak) > picker.score(strong)
    order = picker.pick([weak, strong, other], 3, seed=1)
    assert order[0] == 1 and order[1] == 3  # Course 2 between the two of Course 1
    assert 1 not in picker.pick([weak, strong, other], 3, recent=[1], seed=1)
    assert len(picker.pick([weak], 15)) == 1  # a small pool gives a short session


# --- Through the API ---------------------------------------------------------------------------


def _book(client: TestClient, schedule: bool = False) -> int:
    course = client.post(f"{API}/courses", json={"code": "BIO", "name": "Biology"}).json()["id"]
    book = client.post(
        f"{API}/books", json={"name": "Cells", "course_id": course, "schedule": schedule}
    ).json()["id"]
    body = {"title": "Cards", "content": {"format": "flashcard", "cards": CARDS}}
    assert client.post(f"{API}/books/{book}/assets", json=body).status_code == 201
    return book


def _right(question_id: int) -> str:
    with Session(engine) as db:
        return db.get(QuestionRow, question_id).correct_answer


def _play(client: TestClient, session: int, right: bool = True) -> dict:
    view = client.get(f"{API}/quiz/sessions/{session}").json()
    q = view["question"]
    given = _right(q["id"]) if right else "certainly not this"
    res = client.post(f"{API}/quiz/sessions/{session}/answer",
                      json={"question_id": q["id"], "answer": given})  # fmt: skip
    assert res.status_code == 200, res.text
    return res.json()


def test_a_session_of_up_to_15_questions_without_answers_shown(signed_in: TestClient) -> None:
    book = _book(signed_in)
    res = signed_in.post(f"{API}/quiz", json={"mode": "one_book", "book_id": book})
    assert res.status_code == 201, res.text
    view = res.json()
    total = len(view["session"]["question_ids"])
    assert 1 <= total <= 15 and view["question"]["number"] == 1
    assert "correct_answer" not in view["question"]
    feedback = _play(signed_in, view["session"]["id"])
    assert feedback["correct"] and feedback["answered"] == 1 and feedback["correct_answer"]
    again = {"question_id": feedback["question_id"], "answer": "x"}
    dup = signed_in.post(f"{API}/quiz/sessions/{view['session']['id']}/answer", json=again)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "ALREADY_ANSWERED"
    with Session(engine) as db:
        card = db.query(ReviewCardRow).one()
        assert card.state == "review" and card.due_at is not None


def test_three_wrong_answers_stop_a_survival_session(signed_in: TestClient) -> None:
    _book(signed_in)
    session = signed_in.post(f"{API}/quiz", json={"mode": "survival"}).json()["session"]["id"]
    results = [_play(signed_in, session, right=False) for _ in range(3)]
    assert [r["finished"] for r in results] == [False, False, True]
    over = signed_in.get(f"{API}/quiz/sessions/{session}").json()
    assert over["session"]["status"] == "finished" and over["question"] is None


def test_the_next_session_waits_30_seconds_after_the_last(signed_in: TestClient) -> None:
    _book(signed_in)
    first = signed_in.post(f"{API}/quiz", json={}).json()
    nxt = first["next_session_id"]
    early = signed_in.post(f"{API}/quiz/sessions/{nxt}/start")
    assert early.status_code == 409 and early.json()["error"]["code"] == "QUIZ_NOT_READY"
    summary = signed_in.post(f"{API}/quiz/sessions/{first['session']['id']}/leave").json()
    assert summary["next_session_id"] == nxt and summary["session"]["status"] == "finished"
    gated = signed_in.post(f"{API}/quiz/sessions/{nxt}/start")
    assert gated.status_code == 409 and 0 < gated.json()["error"]["details"]["seconds"] <= 31
    with Session(engine) as db:  # 31 s later
        last = db.get(QuizSessionRow, first["session"]["id"])
        last.finished_at = datetime.now(UTC) - timedelta(seconds=31)
        db.commit()
    started = signed_in.post(f"{API}/quiz/sessions/{nxt}/start")
    assert started.status_code == 200 and started.json()["session"]["status"] == "active"
    assert started.json()["session"]["number"] == 2 and started.json()["question"]


def test_records_per_course_and_study_time(signed_in: TestClient) -> None:
    _book(signed_in)
    session = signed_in.post(f"{API}/quiz", json={}).json()["session"]["id"]
    _play(signed_in, session)
    _play(signed_in, session, right=False)
    summary = signed_in.post(f"{API}/quiz/sessions/{session}/leave").json()
    assert summary["score"] == 50 and summary["courses"][0]["answered"] == 2
    records = signed_in.get(f"{API}/quiz/records").json()
    assert records[0]["session_id"] == session and records[0]["score"] == 50
    with Session(engine) as db:
        assert db.query(StudyTimeEventRow).filter_by(source="quiz_game").count() >= 1


def test_no_questions_and_other_students(signed_in: TestClient, client: TestClient) -> None:
    res = signed_in.post(f"{API}/quiz", json={})
    assert res.status_code == 422 and res.json()["error"]["code"] == "NOT_ENOUGH_CONTENT"
    _book(signed_in)
    session = signed_in.post(f"{API}/quiz", json={}).json()["session"]["id"]
    other = TestClient(client.app)
    body = {"name": "Bo", "email": "bo@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    other.post(f"{API}/auth/signup", json=body)
    assert other.get(f"{API}/quiz/sessions/{session}").status_code == 404


def test_due_cards_of_a_chosen_book_become_a_review_mission(signed_in: TestClient) -> None:
    book = _book(signed_in, schedule=True)
    session = signed_in.post(f"{API}/quiz", json={}).json()["session"]["id"]
    _play(signed_in, session, right=False)  # again: due in 10 minutes
    with Session(engine) as db:
        user = db.query(UserRow).one()
        items = _card_reviews(db, user, [])
    assert [(i.key, i.kind) for i in items] == [(f"cards:{book}", "review")]
    assert work.CARD_REVIEW_MIN <= items[0].minutes <= work.CARD_REVIEW_MAX
