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


def test_quiz_game_only_mc_tf_ignores_legacy_rule_rows_and_scopes_to_lecture(
    signed_in: TestClient,
) -> None:
    course = signed_in.post(f"{API}/courses", json={"code": "NET", "name": "Networking"}).json()[
        "id"
    ]
    b1 = signed_in.post(f"{API}/books", json={"name": "UDP", "course_id": course}).json()["id"]
    b2 = signed_in.post(f"{API}/books", json={"name": "TCP", "course_id": course}).json()["id"]
    other = signed_in.post(f"{API}/books", json={"name": "Other", "course_id": course}).json()[
        "id"
    ]
    a1 = signed_in.post(
        f"{API}/books/{b1}/assets",
        json={"title": "UDP Discovery", "content": {"format": "text", "markdown": "UDP HELLO."}},
    ).json()["id"]
    signed_in.post(
        f"{API}/books/{b2}/assets",
        json={"title": "TCP Handshake", "content": {"format": "text", "markdown": "SYN ACK."}},
    )
    signed_in.post(
        f"{API}/books/{other}/assets",
        json={"title": "Unrelated", "content": {"format": "text", "markdown": "Unrelated notes."}},
    )

    # Plant a legacy rule-based garbage question (by_ai=False) to verify it is ignored
    with Session(engine) as db:
        db.add(
            QuestionRow(
                exam_id=None,
                asset_id=a1,
                book_id=b1,
                position=0,
                type="true_false",
                text="File/Hàm: Command.py (handle_status L87).",
                options=["true", "false"],
                correct_answer="true",
                explanation="legacy rule garbage",
                by_ai=False,
            )
        )
        db.commit()

    lec = signed_in.post(f"{API}/lectures", json={"book_ids": [b1, b2]}).json()["lecture"]["id"]
    res = signed_in.post(f"{API}/quiz", json={"lecture_id": lec})
    assert res.status_code == 201, res.text
    view = res.json()
    assert view["session"]["lecture_id"] == lec
    with Session(engine) as db:
        picked = [db.get(QuestionRow, qid) for qid in view["session"]["question_ids"]]
    assert picked
    assert all(q.type in ("multiple_choice", "true_false") for q in picked)
    assert all(q.by_ai is True for q in picked)
    assert all(q.book_id in (b1, b2) for q in picked)
    assert all("File/Hàm:" not in q.text for q in picked)


def test_quiz_game_requires_ai_when_disabled(signed_in: TestClient) -> None:
    book = _book(signed_in)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        user.ai_enabled = False
        db.commit()
    res = signed_in.post(f"{API}/quiz", json={"mode": "one_book", "book_id": book})
    assert res.status_code == 503, res.text
    body = res.json()["error"]
    assert body["code"] == "AI_UNAVAILABLE" and body["details"]["reason"] == "disabled"


def test_quiz_question_count_scales_with_content_length() -> None:
    from src.practice.quiz import _target_count

    class _FakeAsset:
        content = {"format": "text", "markdown": ""}

    tiny = ['<source id="1" file="Short" page="1">\nUDP sends packets.\n</source>']
    medium = ['<source id="1" file="Med" page="1">\n' + ("concept " * 325) + "\n</source>"]
    long_doc = ['<source id="1" file="Long" page="1">\n' + ("concept " * 1200) + "\n</source>"]
    assert _target_count([_FakeAsset()], tiny) <= 2
    assert 4 <= _target_count([_FakeAsset()], medium) <= 6
    assert _target_count([_FakeAsset()], long_doc) == 15


def test_three_option_mc_rejected_filtered_and_never_500s_on_answer(
    signed_in: TestClient, monkeypatch
) -> None:
    from src.models.schemas import QuizGameBatch, QuizGameDraft
    from src.practice import quiz

    book = _book(signed_in)
    with Session(engine) as db:
        from src.models.tables import AssetRow

        asset = db.query(AssetRow).filter_by(book_id=book).first()
        user = db.query(UserRow).one()
        # Plant a legacy broken 3-option MC row in the DB (the exact bug that caused 500)
        legacy_bad = QuestionRow(
            exam_id=None,
            asset_id=asset.id,
            book_id=book,
            position=0,
            type="multiple_choice",
            text="Ma trận vuông A khả nghịch khi và chỉ khi:",
            options=["det(A) != 0", "có hàng toàn 0", "có cột toàn 0"],
            correct_answer="det(A) != 0",
            explanation="det(A) != 0",
            by_ai=True,
        )
        db.add(legacy_bad)
        db.flush()
        bad_id = legacy_bad.id
        # Also simulate an already-active legacy session that contains this 3-option question
        legacy_sess = QuizSessionRow(
            user_id=user.id,
            mode="one_book",
            book_id=book,
            number=1,
            status="active",
            question_ids=[bad_id],
        )
        db.add(legacy_sess)
        db.commit()
        legacy_sess_id = legacy_sess.id

    # 1. Answering the legacy 3-option question must grade cleanly (200), never 500
    ans = signed_in.post(
        f"{API}/quiz/sessions/{legacy_sess_id}/answer",
        json={"question_id": bad_id, "answer": "det(A) != 0", "certainty": "sure"},
    )
    assert ans.status_code == 200, ans.text
    assert ans.json()["correct"] is True

    # 2. AI returning a 3-option MC alongside a valid 4-option MC only saves the valid 4-option one
    class _FakeLLM:
        def generate_json(self, system, user_prompt, schema):
            return QuizGameBatch(
                questions=[
                    QuizGameDraft(
                        type="multiple_choice",
                        text="Bad three-option question from LLM?",
                        options=["Only A", "Only B", "Only C"],
                        correct_answer="Only A",
                        explanation="Missing 4th option",
                    ),
                    QuizGameDraft(
                        type="multiple_choice",
                        text="Valid four-option question from LLM?",
                        options=["Opt 1", "Opt 2", "Opt 3", "Opt 4"],
                        correct_answer="Opt 2",
                        explanation="Opt 2 is right",
                    ),
                ]
            )

    monkeypatch.setattr(quiz, "_llm", lambda db, user: _FakeLLM())
    started = signed_in.post(f"{API}/quiz", json={"mode": "one_book", "book_id": book})
    assert started.status_code == 201, started.text
    qids = started.json()["session"]["question_ids"]
    assert bad_id not in qids
    with Session(engine) as db:
        picked = [db.get(QuestionRow, qid) for qid in qids]
    assert len(picked) == 1
    assert picked[0].text == "Valid four-option question from LLM?"
    assert len(picked[0].options) == 4


def test_background_prepare_never_calls_ai(signed_in: TestClient, monkeypatch) -> None:
    from src.practice import quiz

    book = _book(signed_in)
    first = signed_in.post(f"{API}/quiz", json={"mode": "one_book", "book_id": book})
    assert first.status_code == 201, first.text

    called = {"ai": 0}

    def _boom(*args, **kwargs):
        called["ai"] += 1
        raise AssertionError("prepare_job must not call AI in the background")

    monkeypatch.setattr(quiz, "_generate_with_ai", _boom)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        quiz.prepare_job(db, user, NOW)
    assert called["ai"] == 0


def test_creating_lecture_pregenerates_quiz_and_ready_endpoint_reports_cached(
    signed_in: TestClient,
) -> None:
    course = signed_in.post(f"{API}/courses", json={"code": "ALG", "name": "Algebra"}).json()["id"]
    book = signed_in.post(f"{API}/books", json={"name": "Matrices", "course_id": course}).json()[
        "id"
    ]
    signed_in.post(
        f"{API}/books/{book}/assets",
        json={
            "title": "Invertible Matrix",
            "content": {
                "format": "text",
                "markdown": "A square matrix A is invertible iff det(A) != 0.",
            },
        },
    )
    # Before lecture exists, book pool has no cached questions yet
    before = signed_in.get(f"{API}/quiz/ready", params={"mode": "one_book", "book_id": book})
    assert before.status_code == 200 and before.json()["ready"] is False

    # Creating the lecture triggers background Quiz Game pre-generation for that lecture
    lec = signed_in.post(f"{API}/lectures", json={"book_ids": [book]}).json()["lecture"]["id"]
    after = signed_in.get(f"{API}/quiz/ready", params={"lecture_id": lec})
    assert after.status_code == 200
    assert after.json()["ready"] is True
    assert after.json()["count"] >= 1
    assert after.json()["generating"] is False
