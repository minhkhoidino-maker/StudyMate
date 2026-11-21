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
