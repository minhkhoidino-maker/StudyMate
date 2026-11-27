# FROZEN (Agent 3, approved 2026-11-27): change only with the lead's OK.
"""One definition of a weak topic everywhere (EXM-12, EXM-20, DSH-03, CHT-13; BUG-12).
Lead's decision (2026-11-27): level < 70 % over the topic's last 10 answers (30 days)."""

import pytest

from src.exams import mastery
from src.planner import service as planner


def _events(*topics: tuple[str, list[float]]) -> list[tuple]:
    """(question_id, topic, credit, sure, course_id), oldest first."""
    rows = []
    for topic, credits in topics:
        rows += [(len(rows) + i, topic, credit, None, None) for i, credit in enumerate(credits)]
    return rows


def _both(monkeypatch, events: list[tuple]) -> tuple[set[str], set[str]]:
    """Weak topics as the dashboard sees them and as the weak-topic exam sees them."""
    monkeypatch.setattr("src.exams.service.answer_events", lambda db, user, since=None: events)
    dashboard = {mastery.topic_key(t) for t in planner.weak_topics(None, None)}
    exam = set(mastery.weak_topics(mastery.topic_levels([(e[1], e[2]) for e in events])))
    return dashboard, exam


@pytest.mark.xfail(strict=True, reason="BUG-12")
def test_sixty_five_percent_is_weak_everywhere(monkeypatch):
    """65 % over the last 10 answers is under 70 %: weak for both (BUG-12)."""
    credits = [1] * 6 + [0.5] + [0] * 3
    dashboard, exam = _both(monkeypatch, _events(("Recursion", credits)))
    assert dashboard == exam == {"recursion"}


@pytest.mark.xfail(strict=True, reason="BUG-12")
def test_only_the_last_ten_answers_count_everywhere(monkeypatch):
    """Ten old wrong answers then ten right ones: not weak any more, for both (BUG-12)."""
    dashboard, exam = _both(monkeypatch, _events(("Stacks", [0] * 10 + [1] * 10)))
    assert dashboard == exam == set()


def test_a_strong_topic_is_weak_nowhere(monkeypatch):
    """90 % is fine for both."""
    dashboard, exam = _both(monkeypatch, _events(("Queues", [1] * 9 + [0])))
    assert dashboard == exam == set()


@pytest.mark.xfail(strict=True, reason="BUG-12")
def test_dashboard_names_keep_the_students_spelling(monkeypatch):
    """The dashboard shows the topic as written ("Đệ quy"), weakest first (DSH-03)."""
    monkeypatch.setattr(
        "src.exams.service.answer_events",
        lambda db, user, since=None: _events(("Đệ quy", [0, 0, 0]), ("Sorting", [1, 0, 0])),
    )
    assert planner.weak_topics(None, None) == ["Đệ quy", "Sorting"]
