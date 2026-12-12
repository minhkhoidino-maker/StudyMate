"""Courses API (SET-01): one active course per code."""

from fastapi.testclient import TestClient

API = "/api/v1"


def _add(client: TestClient, code: str, name: str = "Objects") -> dict:
    res = client.post(f"{API}/courses", json={"code": code, "name": name})
    return {"status": res.status_code, **res.json()}


def test_same_code_twice_is_refused(signed_in: TestClient) -> None:
    assert _add(signed_in, "CSC10002")["status"] == 201
    again = _add(signed_in, " csc10002 ", "Programming Techniques")
    assert again["status"] == 409
    assert again["error"]["code"] == "COURSE_CODE_TAKEN"
    assert len(signed_in.get(f"{API}/courses").json()) == 1


def test_code_can_be_reused_after_archiving(signed_in: TestClient) -> None:
    first = _add(signed_in, "OOP")
    signed_in.patch(f"{API}/courses/{first['id']}", json={"archived": True})
    second = _add(signed_in, "OOP")
    assert second["status"] == 201
    # unarchiving the old one now clashes with the active course
    res = signed_in.patch(f"{API}/courses/{first['id']}", json={"archived": False})
    assert res.status_code == 409


def test_renaming_to_a_taken_code_is_refused(signed_in: TestClient) -> None:
    _add(signed_in, "OOP")
    other = _add(signed_in, "DSA")
    res = signed_in.patch(f"{API}/courses/{other['id']}", json={"code": "oop"})
    assert res.status_code == 409
    assert signed_in.patch(f"{API}/courses/{other['id']}", json={"name": "Data"}).status_code == 200


def test_delete_course_keeps_books_and_drops_tasks(signed_in: TestClient) -> None:
    course = _add(signed_in, "DEL1")
    book = signed_in.post(f"{API}/books", json={"name": "Notes", "course_id": course["id"]})
    assert book.status_code == 201
    task = signed_in.post(
        f"{API}/tasks",
        json={
            "course_id": course["id"],
            "title": "Quiz",
            "type": "exam",
            "deadline": "2030-01-10T09:00:00Z",
            "est_hours": 2,
        },
    )
    assert task.status_code == 201
    slot = signed_in.post(
        f"{API}/free-slots",
        json={
            "kind": "class",
            "weekday": 1,
            "start": "08:00",
            "end": "09:30",
            "course_id": course["id"],
        },
    )
    assert slot.status_code == 201

    assert signed_in.delete(f"{API}/courses/{course['id']}").status_code == 204

    courses = signed_in.get(f"{API}/courses?include_archived=true").json()
    assert course["id"] not in [c["id"] for c in courses]
    unsorted = next(c for c in courses if c["unsorted"])
    moved = signed_in.get(f"{API}/books/{book.json()['id']}").json()
    assert moved["course_id"] == unsorted["id"]
    assert signed_in.get(f"{API}/tasks").json() == []
    assert slot.json()["id"] not in [s["id"] for s in signed_in.get(f"{API}/free-slots").json()]


def test_unsorted_and_other_users_courses_cannot_be_deleted(signed_in: TestClient) -> None:
    signed_in.post(f"{API}/books", json={"name": "Loose"})
    unsorted = next(c for c in signed_in.get(f"{API}/courses").json() if c["unsorted"])
    res = signed_in.delete(f"{API}/courses/{unsorted['id']}")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "COURSE_UNSORTED"
    assert signed_in.delete(f"{API}/courses/99999").status_code == 404
