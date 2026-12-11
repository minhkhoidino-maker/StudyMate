"""Books (v2 WP03, docs/v2/02 Core objects/Book.md): create into a Course or the Unsorted Course,
owner-only access (seam S2), trash for 30 days, done / late and the flag, the card."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.books import service
from src.core import jobs
from src.db import engine, utcnow
from src.models.tables import AssetRow, BookRow, StarEventRow, TaskRow, UserRow

API = "/api/v1"


def iso(dt: datetime) -> str:
    return dt.isoformat()


def make_course(client: TestClient, code: str = "OOP") -> int:
    res = client.post(f"{API}/courses", json={"code": code, "name": "Object-oriented"})
    assert res.status_code == 201
    return res.json()["id"]


def make_book(client: TestClient, **body) -> dict:
    res = client.post(f"{API}/books", json={"name": "OOP notes", **body})
    assert res.status_code == 201, res.text
    return res.json()


def other_client(client: TestClient) -> TestClient:
    other = TestClient(client.app)
    body = {
        "name": "Bo",
        "email": "bo@example.com",
        "password": "secret123",
        "confirm_password": "secret123",
    }
    assert other.post(f"{API}/auth/signup", json=body).status_code == 201
    return other


def test_book_without_course_goes_to_unsorted(signed_in: TestClient):
    first = make_book(signed_in)
    second = make_book(signed_in, name="Physics")
    assert first["course_id"] == second["course_id"]  # one Unsorted Course, reused
    courses = signed_in.get(f"{API}/courses").json()
    [unsorted] = [c for c in courses if c["unsorted"]]
    assert unsorted["id"] == first["course_id"] and unsorted["code"] == "UNS"
    assert first["status"] == "active" and first["source"] == "manual"
    assert first["schedule"] is False and first["board"] == {"positions": {}, "clusters": []}


def test_book_in_own_course_and_not_in_others(signed_in: TestClient):
    course = make_course(signed_in)
    book = make_book(signed_in, course_id=course, schedule=True)
    assert book["course_id"] == course and book["schedule"] is True
    other = other_client(signed_in)
    res = other.post(f"{API}/books", json={"name": "x", "course_id": course})
    assert res.status_code == 404 and res.json()["error"]["code"] == "NOT_FOUND"


def test_someone_elses_book_is_404_everywhere(signed_in: TestClient):
    book = make_book(signed_in)
    other = other_client(signed_in)
    bid = book["id"]
    for method, path in [
        ("get", f"/books/{bid}"),
        ("get", f"/books/{bid}/card"),
        ("patch", f"/books/{bid}"),
        ("delete", f"/books/{bid}"),
        ("post", f"/books/{bid}/restore"),
        ("post", f"/books/{bid}/done"),
    ]:
        kwargs = {"json": {"name": "hack"}} if method == "patch" else {}
        res = getattr(other, method)(f"{API}{path}", **kwargs)
        assert res.status_code == 404, (method, path)
    assert other.get(f"{API}/books").json() == []


def test_update_move_and_board(signed_in: TestClient):
    book = make_book(signed_in)
    course = make_course(signed_in)
    res = signed_in.patch(
        f"{API}/books/{book['id']}",
        json={
            "name": "OOP",
            "course_id": course,
            "board": {"positions": {"7": {"x": 1, "y": 2}}, "clusters": []},
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "OOP" and body["course_id"] == course
    assert body["board"]["positions"]["7"]["x"] == 1
    back = signed_in.patch(f"{API}/books/{book['id']}", json={"course_id": None}).json()
    assert back["course_id"] == book["course_id"]  # null → the Unsorted Course
    assert signed_in.patch(f"{API}/books/{book['id']}", json={"name": None}).status_code == 422


def test_naive_deadline_is_rejected(signed_in: TestClient):
    res = signed_in.post(f"{API}/books", json={"name": "B", "deadline": "2026-12-20T10:00:00"})
    assert res.status_code == 422


def test_trash_restore_and_list(signed_in: TestClient):
    book = make_book(signed_in)
    assert signed_in.delete(f"{API}/books/{book['id']}").status_code == 204
    assert signed_in.get(f"{API}/books/{book['id']}").status_code == 404
    assert signed_in.get(f"{API}/books").json() == []
    [trashed] = signed_in.get(f"{API}/books", params={"trash": True}).json()
    assert trashed["id"] == book["id"] and trashed["deleted_at"] is not None
    restored = signed_in.post(f"{API}/books/{book['id']}/restore")
    assert restored.status_code == 200 and restored.json()["deleted_at"] is None
    assert [b["id"] for b in signed_in.get(f"{API}/books").json()] == [book["id"]]


def test_trash_is_purged_after_30_days(signed_in: TestClient):
    keep = make_book(signed_in, name="Keep")
    old = make_book(signed_in, name="Old")
    recent = make_book(signed_in, name="Recent")
    with Session(engine) as db:
        user = db.query(UserRow).one()
        db.add(
            AssetRow(
                book_id=old["id"],
                user_id=user.id,
                format="text",
                title="a",
                content={"format": "text", "markdown": "x"},
            )
        )
        db.add(StarEventRow(user_id=user.id, action="asset_created", amount=2, book_id=old["id"]))
        db.get(BookRow, old["id"]).deleted_at = utcnow() - timedelta(days=31)
        db.get(BookRow, recent["id"]).deleted_at = utcnow() - timedelta(days=2)
        db.commit()
        service.purge_trash(db, user, utcnow())
        assert db.get(BookRow, old["id"]) is None
        assert db.query(AssetRow).count() == 0  # its assets went with it
        assert db.get(BookRow, recent["id"]) is not None and db.get(BookRow, keep["id"])
        star = db.query(StarEventRow).one()  # stars are effort: never removed
        assert star.book_id is None and star.amount == 2
    assert "books.purge_trash" in jobs.registered()


def test_done_button_closes_the_flag(signed_in: TestClient):
    book = make_book(signed_in)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        db.add(StarEventRow(user_id=user.id, action="asset_created", amount=3, book_id=book["id"]))
        db.commit()
    done = signed_in.post(f"{API}/books/{book['id']}/done").json()
    assert done["status"] == "done" and done["finished_at"] and done["stars_total"] == 3
    # done Books stay editable and stay done
    edited = signed_in.patch(f"{API}/books/{book['id']}", json={"description": "still here"})
    assert edited.status_code == 200 and edited.json()["status"] == "done"


def test_deadline_passed_means_late_and_moving_it_reopens(signed_in: TestClient):
    soon = utcnow() + timedelta(hours=1)
    book = make_book(signed_in, deadline=iso(soon))
    assert book["status"] == "active"
    with Session(engine) as db:
        db.get(BookRow, book["id"]).deadline = utcnow() - timedelta(hours=1)
        db.commit()
    late = signed_in.get(f"{API}/books/{book['id']}").json()
    assert late["status"] == "late" and late["finished_at"] is not None
    later = utcnow() + timedelta(days=3)
    reopened = signed_in.patch(f"{API}/books/{book['id']}", json={"deadline": iso(later)}).json()
    assert reopened["status"] == "active" and reopened["finished_at"] is None
    assert signed_in.get(f"{API}/books", params={"status": "active"}).json()[0]["id"] == book["id"]


def test_card_numbers(signed_in: TestClient):
    course = make_course(signed_in)
    book = make_book(signed_in, course_id=course, schedule=True)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        for i, (done, minutes) in enumerate([(True, 10), (False, 25), (False, 5.5)]):
            db.add(
                AssetRow(
                    book_id=book["id"],
                    user_id=user.id,
                    format="text",
                    title=f"a{i}",
                    content={"format": "text", "markdown": "x"},
                    done=done,
                    measure={"completion_minutes": minutes},
                )
            )
        db.add(
            AssetRow(  # in the trash: not counted
                book_id=book["id"],
                user_id=user.id,
                format="text",
                title="gone",
                content={"format": "text", "markdown": "x"},
                deleted_at=utcnow(),
            )
        )
        db.add(StarEventRow(user_id=user.id, action="asset_created", amount=4, book_id=book["id"]))
        db.add(
            TaskRow(
                user_id=user.id,
                course_id=course,
                title="Lab",
                type="lab",
                deadline=datetime(2026, 12, 30, tzinfo=UTC),
                est_hours=2,
                book_id=book["id"],
            )
        )
        db.commit()
    card = signed_in.get(f"{API}/books/{book['id']}/card").json()
    assert card["course_code"] == "OOP"
    assert (card["assets_count"], card["assets_done"]) == (3, 1)
    assert card["percent_studied"] == pytest.approx(33.3)
    assert card["minutes_left"] == pytest.approx(30.5)
    assert card["stars"] == 4 and card["linked_tasks"] == 1
    assert card["scheduled"] is True and card["members_count"] == 0
    [listed] = signed_in.get(f"{API}/books/cards").json()
    assert listed["book"]["id"] == book["id"]


def test_archived_course_hides_its_books(signed_in: TestClient):
    course = make_course(signed_in)
    book = make_book(signed_in, course_id=course)
    make_book(signed_in, name="Other")
    signed_in.patch(f"{API}/courses/{course}", json={"archived": True})
    names = [b["name"] for b in signed_in.get(f"{API}/books").json()]
    assert names == ["Other"]
    archived = signed_in.get(f"{API}/books", params={"include_archived": True}).json()
    assert book["id"] in [b["id"] for b in archived]


def test_sorting(signed_in: TestClient):
    make_book(signed_in, name="b-late", deadline=iso(utcnow() + timedelta(days=9)))
    make_book(signed_in, name="a-none")
    make_book(signed_in, name="c-soon", deadline=iso(utcnow() + timedelta(days=1)))
    by_deadline = [b["name"] for b in signed_in.get(f"{API}/books").json()]
    assert by_deadline == ["c-soon", "b-late", "a-none"]  # no deadline last
    by_name = signed_in.get(f"{API}/books", params={"sort": "name"}).json()
    assert [b["name"] for b in by_name] == ["a-none", "b-late", "c-soon"]
    by_created = signed_in.get(f"{API}/books", params={"sort": "created"}).json()
    assert by_created[0]["name"] == "c-soon"  # newest first
    assert signed_in.get(f"{API}/books", params={"sort": "size"}).status_code == 422
