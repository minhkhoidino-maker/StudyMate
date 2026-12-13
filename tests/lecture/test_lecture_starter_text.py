"""Lecture fixes from the break-it test run (B19): an untouched whiteboard Text box is not taught,
and a gap found on folded words keeps its Vietnamese accents."""

from fastapi.testclient import TestClient

from src.lecture.service import _spelled

API = "/api/v1"
STARTER = "## Key Concept\nWrite notes here.\n\n$E = mc^2$"
NOTE = (
    "Recursion is a function calling itself on a smaller input. A base case stops the recursion. "
    "Every recursion needs a base case and a step towards it."
)


def _asset(client: TestClient, book: int, title: str, text: str) -> int:
    body = {"title": title, "content": {"format": "text", "markdown": text}}
    res = client.post(f"{API}/books/{book}/assets", json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_an_untouched_text_box_is_left_out_of_the_lecture(signed_in: TestClient) -> None:
    course = signed_in.post(f"{API}/courses", json={"code": "DSA", "name": "DSA"}).json()["id"]
    book = signed_in.post(f"{API}/books", json={"name": "Algo", "course_id": course}).json()["id"]
    real = _asset(signed_in, book, "Recursion", NOTE)
    starter = _asset(signed_in, book, "New Text Box #2", STARTER)
    view = signed_in.post(f"{API}/lectures", json={"book_ids": [book]}).json()
    lessons = [lesson for unit in view["units"] for lesson in unit["lessons"]]
    taught = [a for lesson in lessons for a in lesson["asset_ids"]]
    assert real in taught and starter not in taught


def test_a_gap_keeps_the_accents_the_book_uses() -> None:
    texts = ["Gốc là nút đầu tiên của cây.", "Mỗi Khóa chỉ xuất hiện một lần."]
    assert _spelled("goc", texts) == "gốc"
    assert _spelled("khoa", texts) == "khóa"
    assert _spelled("la", ["không có"]) == "la"
