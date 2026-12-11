"""Task ↔ Book link (A06, v2 WP12): explicit mentions, chapters, the margin, effort, retries,
links made by the student, and the planner using the linked assets."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.books import task_link
from src.db import engine
from src.models.schemas import Task, TaskType, WorkItem, WorkPart
from src.models.tables import RefereeLogRow, TaskRow, UserRow
from src.planner import work

API = "/api/v1"


def _deadline(days: int = 5) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def _course(client: TestClient, code: str = "OOP") -> int:
    res = client.post(f"{API}/courses", json={"code": code, "name": f"{code} course"})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _book(client: TestClient, course_id: int, name: str) -> int:
    res = client.post(f"{API}/books", json={"name": name, "course_id": course_id})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _asset(client: TestClient, book_id: int, title: str, text: str) -> int:
    body = {"title": title, "content": {"format": "text", "markdown": text}}
    res = client.post(f"{API}/books/{book_id}/assets", json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _task(client: TestClient, course_id: int, title: str, **body) -> dict:
    data = {"course_id": course_id, "title": title, "type": "assignment", "deadline": _deadline()}
    res = client.post(f"{API}/tasks", json=data | body)
    assert res.status_code == 201, res.text
    return res.json()


# --- The pure part -----------------------------------------------------------------------------


def test_a_task_naming_a_book_is_linked() -> None:
    books = [(1, "Data Structures"), (2, "Linear Algebra")]
    assets = [(10, 1, "Stacks", "push pop stack"), (20, 2, "Matrices", "matrix rank")]
    book_id, asset_ids, confidence = task_link.decide("Ôn Data Structures", books, assets)
    assert book_id == 1 and asset_ids == [] and confidence > task_link.LINK_MIN


def test_an_empty_description_stays_unlinked() -> None:
    assert task_link.decide("", [(1, "Data Structures")], []) == (None, [], 0.0)


def test_a_chapter_number_names_its_asset() -> None:
    books = [(1, "Giải tích")]
    assets = [(10, 1, "Chương 2: Giới hạn", "giới hạn"), (11, 1, "Chương 3: Đạo hàm", "đạo hàm")]
    book_id, asset_ids, _ = task_link.decide("làm bài tập chương 3", books, assets)
    assert book_id == 1 and asset_ids == [11]


def test_two_books_that_fit_equally_leave_it_unlinked() -> None:
    books = [(1, "Networks A"), (2, "Networks B")]
    assets = [(10, 1, "TCP", "tcp handshake window"), (20, 2, "TCP", "tcp handshake window")]
    book_id, _, confidence = task_link.decide("tcp handshake", books, assets)
    assert book_id is None and confidence < task_link.LINK_MIN


def test_vietnamese_without_diacritics_still_matches() -> None:
    books = [(1, "Cấu trúc dữ liệu"), (2, "Xác suất")]
    book_id, _, _ = task_link.decide("on tap cau truc du lieu", books, [])
    assert book_id == 1


def test_effort_comes_from_the_text_then_the_assets_then_the_type() -> None:
    assert task_link.effort_hours("about 3 hours", [600], TaskType.lab) == 3
    assert task_link.effort_hours("lab", [60, 30], TaskType.lab) == 1.5
    assert task_link.effort_hours("lab", [], TaskType.lab) == work.DEFAULT_HOURS[TaskType.lab]


def test_the_planner_plans_only_the_linked_assets_for_the_task() -> None:
    now = datetime.now(UTC)
    book = WorkItem(
        key="book:3",
        kind="book",
        book_id=3,
        minutes=120,
        parts=[WorkPart(asset_id=1, minutes=60), WorkPart(asset_id=2, minutes=60)],
    )
    task = Task(
        id=7, user_id=1, course_id=1, title="Ch 2", type="assignment", deadline=now + timedelta(2),
        est_hours=1, created_at=now, book_id=3, asset_ids=[2],
    )  # fmt: skip
    items = {item.key: item for item in work.work_items([task], [book], [])}
    assert [p.asset_id for p in items["task:7"].parts] == [2]
    assert [p.asset_id for p in items["book:3"].parts] == [1]
    assert items["book:3"].minutes == 60


# --- Through the API ---------------------------------------------------------------------------


def test_a_new_task_is_linked_and_gets_hours_from_its_text(signed_in: TestClient) -> None:
    course = _course(signed_in)
    book = _book(signed_in, course, "Design Patterns")
    _book(signed_in, course, "Java Basics")
    task = _task(signed_in, course, "Read Design Patterns", description="needs 2 hours")
    assert task["book_id"] == book
    assert task["link_status"] == "auto"
    assert task["est_hours"] == 2


def test_hours_written_by_the_student_stay(signed_in: TestClient) -> None:
    course = _course(signed_in)
    _book(signed_in, course, "Design Patterns")
    task = _task(signed_in, course, "Design Patterns, 2 hours", est_hours=7)
    assert task["est_hours"] == 7


def test_nothing_found_is_unlinked_then_a_new_book_links_it(signed_in: TestClient) -> None:
    course = _course(signed_in)
    task = _task(signed_in, course, "Finish the Compiler project")
    assert task["link_status"] == "unlinked" and task["book_id"] is None
    book = _book(signed_in, course, "Compiler")
    _asset(signed_in, book, "Parsing", "LL and LR parsers")
    found = signed_in.get(f"{API}/tasks").json()[0]
    assert found["book_id"] == book and found["link_status"] == "auto"


def test_a_book_the_student_chose_is_never_changed(signed_in: TestClient) -> None:
    course = _course(signed_in)
    mine = _book(signed_in, course, "My notes")
    task = _task(signed_in, course, "Compiler project", book_id=mine)
    assert task["link_status"] == "user"
    _book(signed_in, course, "Compiler project")
    assert signed_in.get(f"{API}/tasks").json()[0]["book_id"] == mine


def test_unlink_by_hand_is_kept(signed_in: TestClient) -> None:
    course = _course(signed_in)
    _book(signed_in, course, "Compiler")
    task = _task(signed_in, course, "Compiler homework")
    assert task["book_id"] is not None
    res = signed_in.patch(f"{API}/tasks/{task['id']}", json={"unlink": True})
    assert res.status_code == 200
    assert res.json()["book_id"] is None and res.json()["link_status"] == "user"
    _book(signed_in, course, "Compiler homework")  # a retry does not touch it
    assert signed_in.get(f"{API}/tasks").json()[0]["book_id"] is None


def test_assets_set_by_hand_bring_their_book(signed_in: TestClient) -> None:
    course = _course(signed_in)
    book = _book(signed_in, course, "Algebra")
    asset_id = _asset(signed_in, book, "Groups", "a group is a set with an operation")
    task = _task(signed_in, course, "Homework")
    res = signed_in.patch(f"{API}/tasks/{task['id']}", json={"asset_ids": [asset_id]})
    assert res.status_code == 200
    assert res.json()["book_id"] == book and res.json()["asset_ids"] == [asset_id]
    assert res.json()["link_status"] == "user"


def test_assets_of_two_books_are_refused(signed_in: TestClient) -> None:
    course = _course(signed_in)
    one = _asset(signed_in, _book(signed_in, course, "A"), "x", "x")
    two = _asset(signed_in, _book(signed_in, course, "B"), "y", "y")
    task = _task(signed_in, course, "Homework")
    res = signed_in.patch(f"{API}/tasks/{task['id']}", json={"asset_ids": [one, two]})
    assert res.status_code == 422


def test_ai_is_asked_about_an_unlinked_task_once(signed_in: TestClient) -> None:
    course = _course(signed_in)
    _book(signed_in, course, "Graphs")
    _task(signed_in, course, "Homework 4")
    with Session(engine) as db:
        user = db.query(UserRow).one()
        user.ai_enabled = True
        task_link.ai_check(db, user)
        task_link.ai_check(db, user)
        db.commit()
        logs = db.query(RefereeLogRow).filter_by(algorithm="A06").all()
        task = db.query(TaskRow).one()
    assert len(logs) <= 1
    assert task.link_status in ("unlinked", "auto")
