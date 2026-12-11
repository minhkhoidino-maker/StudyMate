"""Seam S5: which Books and assets reach the planner, and with how much work (A05, WP10)."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from src.books.service import schedulable_work
from src.db import SessionLocal
from src.models.schemas import WorkItem
from src.models.tables import AssetRow, BookRow, UserRow

API = "/api/v1"


def _book(client: TestClient, *minutes: float, schedule: bool = True, **more) -> int:
    body = {"name": "Graphs", "schedule": schedule} | more
    book = client.post(f"{API}/books", json=body).json()["id"]
    for n, value in enumerate(minutes):
        asset = {"title": f"A{n}", "content": {"format": "text", "markdown": f"note {n}"}}
        made = client.post(f"{API}/books/{book}/assets", json=asset).json()["id"]
        with SessionLocal() as db:  # exact minutes instead of measured ones
            row = db.get(AssetRow, made)
            row.measure = {"completion_minutes": value, "complexity": 0.5, "confidence": 0.1 * n}
            db.commit()
    return book


def _work() -> list[WorkItem]:
    with SessionLocal() as db:
        return schedulable_work(db, db.scalars(select(UserRow)).first())


def test_minutes_parts_and_confidence(signed_in: TestClient):
    """Assets in the order they were made; the surer asset counts by its minutes."""
    book = _book(signed_in, 10, 30)
    [item] = _work()
    assert (item.key, item.book_id, item.minutes) == (f"book:{book}", book, 40)
    assert [part.minutes for part in item.parts] == [10, 30]
    assert item.parts[0].complexity == 0.5
    assert round(item.confidence, 3) == 0.075


def test_unsorted_books_are_their_own_subject(signed_in: TestClient):
    """Two Books of one Course are one subject; two unsorted Books are not (R25)."""
    course = signed_in.post(f"{API}/courses", json={"code": "CS", "name": "CS"}).json()["id"]
    for course_id in (course, course, None, None):
        _book(signed_in, 10, course_id=course_id)
    subjects = [item.subject for item in _work()]
    assert subjects[0] == subjects[1] == f"course:{course}"
    assert len(set(subjects)) == 3


def test_finished_late_and_unchosen_books_are_left_out(signed_in: TestClient):
    """Nothing is planned for a Book that is done, past its deadline, not chosen or empty."""
    done = _book(signed_in, 10)
    late = _book(signed_in, 10, deadline=(datetime.now(UTC) + timedelta(days=2)).isoformat())
    _book(signed_in, 10, schedule=False)
    _book(signed_in)
    assert {item.book_id for item in _work()} == {done, late}
    signed_in.post(f"{API}/books/{done}/done")
    with SessionLocal() as db:
        db.get(BookRow, late).deadline = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert _work() == []
