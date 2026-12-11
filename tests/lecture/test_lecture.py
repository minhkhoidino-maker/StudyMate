"""Lecture module (A12, v2 WP14): order, units, lessons, gaps and reuse, rebuilds, the unit quiz,
the cram drill, guided solving, "explain this spot" and lessons in the plan (seam S5)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.books.service import schedulable_work
from src.db import engine
from src.lecture import pattern
from src.lecture.service import rebuild_changed
from src.models.tables import StarEventRow, UserRow

API = "/api/v1"
NOTES = [
    ("Merge sort", "Merge sort splits the array in halves, sorts each half by recursion and then "
     "merges the halves. Merge sort runs in n log n time and needs extra memory for merging."),
    ("Recursion", "Recursion is a function calling itself on a smaller input. A base case stops "
     "the recursion. Every recursion needs a base case and a step towards it."),
    ("Factorial", "Example of recursion: factorial of n is n times factorial of n minus one, with "
     "factorial of zero equal to one as the base case of the recursion."),
]  # fmt: skip


def _item(n: int, difficulty: float = 0.5, minutes: float = 10, weak: bool = False):
    return (n, 1, f"A{n}", "", n, difficulty, minutes, "text", weak)


# --- The pure part -----------------------------------------------------------------------------


def test_prerequisites_first_then_easy_before_hard() -> None:
    items = [_item(1, 0.9), _item(2, 0.2), _item(3, 0.5)]
    sequence, broken = pattern.order(items, [(3, 1, 0.8)])
    assert sequence == [2, 3, 1] and broken == []


def test_weak_topics_come_earlier_at_the_same_difficulty() -> None:
    sequence, _ = pattern.order([_item(1), _item(2, weak=True)], [])
    assert sequence == [2, 1]


def test_a_cycle_is_broken_at_its_weakest_arrow() -> None:
    sequence, broken = pattern.order([_item(1), _item(2)], [(1, 2, 0.9), (2, 1, 0.3)])
    assert sequence == [1, 2] and broken == [(2, 1, 0.3)]


def test_units_follow_groups_and_lessons_stay_between_20_and_60_minutes() -> None:
    minutes = {1: 15, 2: 15, 3: 40, 4: 10, 5: 70}
    assert pattern.units([1, 2, 3, 4, 5], [[1, 2], [3, 4]], minutes) == [[1, 2], [3, 4, 5]]
    assert pattern.lessons([1, 2, 3, 4, 5], minutes) == [[1, 2], [3, 4], [5]]


def test_a_concept_used_twice_and_never_explained_is_a_gap() -> None:
    body = "the pointer moves; the pointer points to memory"
    items = [(1, 1, "Lists", body, 0, 0.5, 10, "text", False),
             (2, 1, "Arrays", body, 1, 0.5, 10, "text", False)]  # fmt: skip
    assert "pointer" in pattern.concept_gaps(items)
    explained = [*items, (3, 1, "Pointer", "A pointer is an address.", 2, 0.5, 5, "text", False)]
    assert "pointer" not in pattern.concept_gaps(explained)


# --- Through the API ---------------------------------------------------------------------------


def _course(client: TestClient, code: str = "DSA") -> int:
    return client.post(f"{API}/courses", json={"code": code, "name": code}).json()["id"]


def _book(client: TestClient, course: int, name: str = "Algorithms", **body) -> int:
    res = client.post(f"{API}/books", json={"name": name, "course_id": course, **body})
    return res.json()["id"]


def _asset(client: TestClient, book: int, title: str, text: str) -> int:
    body = {"title": title, "content": {"format": "text", "markdown": text}}
    res = client.post(f"{API}/books/{book}/assets", json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _lecture(client: TestClient, **book_body) -> tuple[int, list[int], dict]:
    course = _course(client)
    book = _book(client, course, **book_body)
    ids = [_asset(client, book, title, text) for title, text in NOTES]
    res = client.post(f"{API}/lectures", json={"book_ids": [book]})
    assert res.status_code == 201, res.text
    return book, ids, res.json()


def _order(view: dict) -> list[int]:
    return [a for unit in view["units"] for lesson in unit["lessons"] for a in lesson["asset_ids"]]


def test_a_lecture_teaches_the_basics_first(signed_in: TestClient) -> None:
    _, ids, view = _lecture(signed_in)
    order = _order(view)
    assert sorted(order) == sorted(ids)
    assert order.index(ids[1]) < order.index(ids[2])  # recursion before its example
    assert view["lecture"]["title"] == "Algorithms" and view["units"]
    assert 0 <= view["lecture"]["confidence"] <= 1


def test_books_of_two_courses_are_refused(signed_in: TestClient) -> None:
    one = _book(signed_in, _course(signed_in, "A1"), "One")
    two = _book(signed_in, _course(signed_in, "B2"), "Two")
    assert signed_in.post(f"{API}/lectures", json={"book_ids": [one, two]}).status_code == 422


def test_an_explanation_from_another_book_of_the_course_is_reused(signed_in: TestClient) -> None:
    course = _course(signed_in)
    book = _book(signed_in, course)
    body = "the pointer moves to the next node; the pointer points to memory"
    _asset(signed_in, book, "Linked lists", body)
    _asset(signed_in, book, "Trees", body)
    other = _book(signed_in, course, "Basics")
    explained = _asset(signed_in, other, "Pointer", "A pointer is the address of a value.")
    view = signed_in.post(f"{API}/lectures", json={"book_ids": [book]}).json()
    order = _order(view)
    assert order[0] == explained and "pointer" not in view["gaps"]


def test_lessons_done_finish_the_unit_and_earn_stars(signed_in: TestClient) -> None:
    _, _, view = _lecture(signed_in)
    lessons = [lesson for unit in view["units"] for lesson in unit["lessons"]]
    for lesson in lessons:
        res = signed_in.patch(f"{API}/lessons/{lesson['id']}", json={"status": "done"})
        assert res.status_code == 200 and res.json()["status"] == "done"
    again = signed_in.get(f"{API}/lectures/{view['lecture']['id']}").json()
    assert all(unit["done"] for unit in again["units"])
    with Session(engine) as db:
        actions = {row.action for row in db.query(StarEventRow)}
    assert {"lesson_done", "unit_done"} <= actions


def test_a_changed_book_rebuilds_the_lecture_and_says_what_changed(signed_in: TestClient) -> None:
    book, ids, view = _lecture(signed_in)
    lecture = view["lecture"]["id"]
    lesson = next(x for unit in view["units"] for x in unit["lessons"] if ids[1] in x["asset_ids"])
    signed_in.patch(f"{API}/lessons/{lesson['id']}", json={"status": "done"})
    edited = {"content": {"format": "text", "markdown": NOTES[1][1] + " Tail recursion too."}}
    assert signed_in.patch(f"{API}/assets/{ids[1]}", json=edited).status_code == 200
    _asset(signed_in, book, "Binary search", "Binary search halves the range each step.")
    with Session(engine) as db:
        rebuild_changed(db, db.query(UserRow).one(), None)
    again = signed_in.get(f"{API}/lectures/{lecture}").json()
    changes = again["lecture"]["changes"]
    assert any(c.startswith("new: ") for c in changes)
    redone = next(x for unit in again["units"] for x in unit["lessons"] if ids[1] in x["asset_ids"])
    assert redone["status"] == "todo" and redone["changed"]


def test_unit_quiz_cram_drill_and_guided_solving(signed_in: TestClient) -> None:
    _, _, view = _lecture(signed_in)
    unit = view["units"][0]["unit"]["id"]
    quiz = signed_in.post(f"{API}/units/{unit}/quiz")
    if quiz.status_code == 422:  # too little text for five questions in this unit
        assert quiz.json()["error"]["code"] == "NOT_ENOUGH_CONTENT"
        quiz = signed_in.post(f"{API}/lectures/{view['lecture']['id']}/cram")
    assert quiz.status_code == 201, quiz.text
    exam = quiz.json()["id"]
    question = signed_in.get(f"{API}/exams/{exam}/questions").json()[0]["id"]
    hint = signed_in.post(f"{API}/lectures/guided-hint", json={"question_id": question, "step": 1})
    assert hint.status_code == 200 and not hint.json()["final"]
    full = signed_in.post(f"{API}/lectures/guided-hint", json={"question_id": question, "step": 3})
    assert full.json()["final"] and full.json()["text"]
    cram = signed_in.post(f"{API}/lectures/{view['lecture']['id']}/cram")
    assert cram.status_code == 201 and cram.json()["title"].startswith("Cram: ")


def test_explain_puts_a_highlighted_note_in_the_ai_column(signed_in: TestClient) -> None:
    _, ids, _ = _lecture(signed_in)
    body = {"asset_id": ids[1], "selection": "A base case stops the recursion"}
    res = signed_in.post(f"{API}/lectures/explain", json=body)
    if res.status_code == 503:  # the AI is off for this account
        assert res.json()["error"]["code"] == "AI_UNAVAILABLE"
        return
    assert res.status_code == 200, res.text
    note = res.json()["ai_notes"][-1]
    assert note["highlight"] == body["selection"] and not note["accepted"]
    assert res.json()["content"]["markdown"] == NOTES[1][1]  # the content never changes
    bad = {"asset_id": ids[1], "selection": "something not in the note"}
    assert signed_in.post(f"{API}/lectures/explain", json=bad).status_code == 422


def test_a_scheduled_lecture_plans_its_book_in_lecture_order(signed_in: TestClient) -> None:
    book, ids, view = _lecture(signed_in, schedule=True)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        items = [i for i in schedulable_work(db, user) if i.book_id == book]
    assert len(items) == 1 and items[0].kind == "lesson"
    assert [p.asset_id for p in items[0].parts] == _order(view)
    first = view["units"][0]["lessons"][0]
    signed_in.patch(f"{API}/lessons/{first['id']}", json={"status": "done"})
    signed_in.patch(f"{API}/lectures/{view['lecture']['id']}", json={"schedule": False})
    with Session(engine) as db:
        user = db.query(UserRow).one()
        items = [i for i in schedulable_work(db, user) if i.book_id == book]
    assert items[0].kind == "book"  # the switch is off: the Book is planned as it is


def test_another_students_lecture_is_not_found(signed_in: TestClient, client: TestClient) -> None:
    _, _, view = _lecture(signed_in)
    other = TestClient(client.app)
    body = {"name": "Bo", "email": "bo@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    other.post(f"{API}/auth/signup", json=body)
    assert other.get(f"{API}/lectures/{view['lecture']['id']}").status_code == 404
    assert other.get(f"{API}/lectures").json() == []
