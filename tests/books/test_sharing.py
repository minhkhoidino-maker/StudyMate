"""Sharing a Book (v2 WP17): roles, invites, a viewer cannot edit, each member schedules for
themself, shared lectures, hand-over to the longest-standing editor, and outsiders still 404."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.books.service import schedulable_work
from src.db import engine
from src.models.tables import BookRow, UserRow

API = "/api/v1"


def _user(client: TestClient, name: str) -> TestClient:
    other = TestClient(client.app)
    body = {"name": name, "email": f"{name.lower()}@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    assert other.post(f"{API}/auth/signup", json=body).status_code == 201
    return other


def _book(client: TestClient) -> int:
    book = client.post(f"{API}/books", json={"name": "Graphs"}).json()["id"]
    text = "BFS visits the graph by layers. " + "A queue keeps the frontier of the search. " * 40
    body = {"title": "BFS", "content": {"format": "text", "markdown": text}}
    assert client.post(f"{API}/books/{book}/assets", json=body).status_code == 201
    return book


def _invite(owner: TestClient, book: int, email: str, role: str = "viewer"):
    return owner.post(f"{API}/books/{book}/members", json={"email": email, "role": role})


def _me(client: TestClient) -> int:
    return client.get(f"{API}/auth/me").json()["id"]


def test_a_viewer_reads_but_cannot_edit_an_editor_can(signed_in: TestClient) -> None:
    book = _book(signed_in)
    bo, cy = _user(signed_in, "Bo"), _user(signed_in, "Cy")
    assert _invite(signed_in, book, "bo@example.com").status_code == 201
    assert _invite(signed_in, book, "cy@example.com", "editor").status_code == 201
    assert [b["id"] for b in bo.get(f"{API}/books").json()] == [book]
    assert len(bo.get(f"{API}/books/{book}/assets").json()) == 1
    body = {"title": "DFS", "content": {"format": "text", "markdown": "DFS goes deep first."}}
    assert bo.post(f"{API}/books/{book}/assets", json=body).status_code == 404
    assert cy.post(f"{API}/books/{book}/assets", json=body).status_code == 201
    assert bo.patch(f"{API}/books/{book}", json={"name": "Mine"}).status_code == 404
    assert cy.delete(f"{API}/books/{book}").status_code == 404  # only the owner deletes
    roles = [m["role"] for m in signed_in.get(f"{API}/books/{book}/members").json()]
    assert roles == ["owner", "viewer", "editor"]
    hits = bo.get(f"{API}/assets/search", params={"q": "layers"}).json()
    assert [h["book_id"] for h in hits] == [book]  # search finds shared Books too


def test_only_the_owner_invites_and_changes_roles(signed_in: TestClient) -> None:
    book = _book(signed_in)
    bo = _user(signed_in, "Bo")
    _user(signed_in, "Cy")
    _invite(signed_in, book, "bo@example.com", "editor")
    assert _invite(bo, book, "cy@example.com").status_code == 404
    again = _invite(signed_in, book, "bo@example.com")
    assert again.status_code == 409 and again.json()["error"]["code"] == "ALREADY_MEMBER"
    assert _invite(signed_in, book, "nobody@example.com").status_code == 404
    bo_id = _me(bo)
    res = signed_in.patch(f"{API}/books/{book}/members/{bo_id}", json={"role": "viewer"})
    assert res.status_code == 200 and res.json()["role"] == "viewer"


def test_outsiders_still_get_404(signed_in: TestClient) -> None:
    book = _book(signed_in)
    eve = _user(signed_in, "Eve")
    assert eve.get(f"{API}/books/{book}").status_code == 404
    assert eve.get(f"{API}/books/{book}/members").status_code == 404
    assert eve.get(f"{API}/books").json() == []


def test_each_member_schedules_for_themself(signed_in: TestClient) -> None:
    book = _book(signed_in)
    bo = _user(signed_in, "Bo")
    _invite(signed_in, book, "bo@example.com")
    with Session(engine) as db:
        bo_row = db.query(UserRow).filter_by(email="bo@example.com").one()
        assert [i.book_id for i in schedulable_work(db, bo_row)] == []
    res = bo.put(f"{API}/books/{book}/my-schedule", json={"schedule": True})
    assert res.status_code == 200 and res.json()["schedule"] is True
    with Session(engine) as db:
        bo_row = db.query(UserRow).filter_by(email="bo@example.com").one()
        an_row = db.query(UserRow).filter_by(email="an@example.com").one()
        assert [i.book_id for i in schedulable_work(db, bo_row)] == [book]
        assert [i.book_id for i in schedulable_work(db, an_row)] == []  # the owner did not


def test_leaving_members_and_the_owner_hand_over(signed_in: TestClient) -> None:
    book = _book(signed_in)
    bo, cy = _user(signed_in, "Bo"), _user(signed_in, "Cy")
    _invite(signed_in, book, "bo@example.com")
    assert bo.delete(f"{API}/books/{book}/members/{_me(bo)}").status_code == 204
    assert bo.get(f"{API}/books/{book}").status_code == 404
    me = _me(signed_in)
    no_editor = signed_in.delete(f"{API}/books/{book}/members/{me}")
    assert no_editor.status_code == 409 and no_editor.json()["error"]["code"] == "NO_EDITOR"
    _invite(signed_in, book, "cy@example.com", "editor")
    assert signed_in.delete(f"{API}/books/{book}/members/{me}").status_code == 204
    with Session(engine) as db:
        assert db.get(BookRow, book).user_id == db.query(UserRow).filter_by(
            email="cy@example.com").one().id  # fmt: skip
    assert cy.get(f"{API}/books/{book}/members").json()[0]["role"] == "owner"
    assert signed_in.get(f"{API}/books/{book}").status_code == 404


def test_deleting_the_owners_account_passes_the_book_on(signed_in: TestClient) -> None:
    book = _book(signed_in)
    cy = _user(signed_in, "Cy")
    _invite(signed_in, book, "cy@example.com", "editor")
    res = signed_in.post(f"{API}/account/delete", json={"confirm": "DELETE"})
    assert res.status_code == 204
    assert cy.get(f"{API}/books/{book}").status_code == 200
    assert cy.get(f"{API}/books/{book}/members").json()[0]["user_id"] == _me(cy)


def test_a_shared_lecture_is_seen_by_members_a_personal_one_is_not(
    signed_in: TestClient,
) -> None:
    book = _book(signed_in)
    bo = _user(signed_in, "Bo")
    _invite(signed_in, book, "bo@example.com")
    personal = signed_in.post(f"{API}/lectures", json={"book_ids": [book]}).json()
    shared = signed_in.post(f"{API}/lectures", json={"book_ids": [book], "scope": "shared"}).json()
    assert bo.get(f"{API}/lectures/{personal['lecture']['id']}").status_code == 404
    assert bo.get(f"{API}/lectures/{shared['lecture']['id']}").status_code == 200
    assert [x["id"] for x in bo.get(f"{API}/lectures").json()] == [shared["lecture"]["id"]]
    own = bo.post(f"{API}/lectures", json={"book_ids": [book]})  # a member makes their own
    assert own.status_code == 201
