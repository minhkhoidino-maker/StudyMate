"""A17 AI referee (seam S6, WP02): only low-confidence results go to AI (D7), AI's result is kept
only when a measurable check says it is better, every asked case is logged, and No-AI mode skips
AI entirely (D10). Runs with the stub provider: the "AI" here is the `ai_call` the test passes."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMError
from src.ai.mode import no_ai
from src.db import engine
from src.models.schemas import RefereeOutcome
from src.models.tables import RefereeLogRow, UserRow
from src.referee import review, win_rates
from src.referee.service import ai_wins, input_hash, needs_ai


@pytest.fixture
def db():
    with Session(engine) as session:
        yield session


@pytest.fixture
def user(db):
    row = UserRow(name="An", email="an@example.com", password_hash="x")
    db.add(row)
    db.flush()
    return row


def ai_says(value):
    return lambda client: value


def logs(db):
    return db.scalars(select(RefereeLogRow)).all()


def test_confident_result_is_not_sent_to_ai(db, user):
    called = []
    decision = review(db, user, "A01", {"t": 1}, 12, 0.9, lambda c: called.append(1))
    assert decision.outcome == RefereeOutcome.skipped and decision.result == 12
    assert called == [] and logs(db) == []  # nothing asked, nothing logged


def test_same_answer_is_confirmed(db, user):
    decision = review(db, user, "A06", "x", "book:3", 0.3, ai_says("book:3"))
    assert decision.outcome == RefereeOutcome.confirmed and decision.result == "book:3"
    [row] = logs(db)
    assert row.outcome == "confirmed" and row.algo_confidence == pytest.approx(0.3)


def test_ai_result_failing_hard_checks_is_dropped(db, user):
    decision = review(
        db, user, "A09", "exam", 3, 0.2, ai_says(9), hard_checks=lambda level: 1 <= level <= 5
    )
    assert decision.outcome == RefereeOutcome.kept_algorithm and decision.result == 3
    assert not decision.used_ai


def test_without_metric_ai_result_is_shadowed(db, user):
    decision = review(db, user, "A01", "asset", 10.0, 0.4, ai_says(14.0))
    assert decision.outcome == RefereeOutcome.shadow and decision.result == 10.0
    [row] = logs(db)
    assert row.ai_result == 14.0 and row.algo_result == 10.0  # both stored for later scoring


def test_ai_wins_only_by_the_margin(db, user):
    # metric = higher is better; 1.04 is not 5 % better than 1.0, 1.2 is
    small = review(db, user, "A02", "b", 1.0, 0.1, ai_says(1.04), metric=lambda r: r)
    assert small.outcome == RefereeOutcome.kept_algorithm and small.result == 1.0
    big = review(db, user, "A02", "b", 1.0, 0.1, ai_says(1.2), metric=lambda r: r)
    assert big.outcome == RefereeOutcome.used_ai and big.result == 1.2 and big.used_ai
    assert big.log_id is not None
    row = db.get(RefereeLogRow, big.log_id)
    assert row.algo_score == 1.0 and row.ai_score == 1.2


def test_ai_failure_keeps_the_algorithm(db, user):
    def down(client):
        raise LLMError("LLM_UNAVAILABLE", "timed out")

    decision = review(db, user, "A03", "img", "text", 0.1, down)
    assert decision.outcome == RefereeOutcome.timeout and decision.result == "text"
    assert "timed out" in logs(db)[0].reason


def test_no_ai_mode_skips_ai(db, user):
    with no_ai():
        decision = review(db, user, "A01", "a", 1, 0.0, ai_says(2), metric=lambda r: r)
    assert decision.outcome == RefereeOutcome.skipped and decision.result == 1


def test_student_with_ai_switched_off_is_skipped(db, user):
    user.ai_enabled = False
    decision = review(db, user, "A01", "a", 1, 0.0, ai_says(2), metric=lambda r: r)
    assert decision.outcome == RefereeOutcome.skipped


def test_no_ai_call_means_skipped(db, user):
    assert review(db, user, "A18", "count", 5, 0.0, None).outcome == RefereeOutcome.skipped


def test_win_rate_table(db, user):
    review(db, user, "A02", "1", 1.0, 0.1, ai_says(2.0), metric=lambda r: r)  # AI wins, 0.0–0.2
    review(db, user, "A02", "2", 1.0, 0.15, ai_says(1.0), metric=lambda r: r)  # confirmed
    review(db, user, "A02", "3", 1.0, 0.5, ai_says(0.5), metric=lambda r: r)  # kept, 0.4–0.6
    review(db, user, "A07", "4", "q", 0.3, ai_says("q2"))  # shadow, other algorithm
    rates = {(r.algorithm, r.bucket_low): r for r in win_rates(db, "A02")}
    low = rates[("A02", 0.0)]
    assert (low.checked, low.ai_wins, low.win_rate) == (2, 1, 0.5)
    assert rates[("A02", 0.4)].win_rate == 0.0
    assert {r.algorithm for r in win_rates(db)} == {"A02", "A07"}


def test_helpers():
    assert needs_ai(0.59) and not needs_ai(0.6)
    assert ai_wins(1.0, 1.05) and not ai_wins(1.0, 1.04)
    assert ai_wins(0.0, 0.01)  # from zero, any improvement counts
    assert input_hash({"b": 1, "a": 2}) == input_hash({"a": 2, "b": 1})
