"""Fill the database with the demo account: python -m demo.seed_demo

`python run.py --demo` does this for you in a separate database (data/demo.db). It uses the app's
own API, so every rule of the app applies. The two sample exams and the quiz questions are written
by hand in content.py, because the app itself needs an AI key to write questions.
Running it again changes nothing when the account already exists."""

import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from demo.content import BOOKS, COURSES, EXAMS, QUIZ, TASKS
from src.core.config import get_settings
from src.db import engine
from src.exams.from_books import rate
from src.main import app
from src.models.schemas import ExamSettings
from src.models.tables import ExamRow, QuestionRow, UserRow

API = "/api/v1"
# A made-up student: not a real person, address or password.
EMAIL, PASSWORD, NAME = "demo@example.com", "studymate-demo", "An (demo)"
ZONE = ZoneInfo(get_settings().APP_TIMEZONE)


def at(days: int, hour: int, minute: int = 0) -> datetime:
    """The local time `days` from today."""
    day = datetime.now(ZONE).date() + timedelta(days=days)
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE)


def call(client: TestClient, method: str, path: str, body: object = None) -> dict:
    """One API request; stops with the app's own message when it is refused."""
    res = client.request(method, API + path, json=body)
    if res.status_code >= 400:
        sys.exit(f"{method} {path}: {res.status_code} {res.text}")
    return res.json() if res.content else {}


def add_books(client: TestClient, courses: dict[str, int]) -> tuple[dict, dict]:
    """Books with their cards, arrows and a tidy layout. Returns the ids of Books and cards."""
    books, cards = {}, {}
    for book in BOOKS:
        due = at(book["due_days"], 23).isoformat()
        body = {"name": book["name"], "description": book["description"], "schedule": True,
                "course_id": courses[book["course"]], "deadline": due}  # fmt: skip
        book_id = books[book["name"]] = call(client, "POST", "/books", body)["id"]
        for card in book["cards"]:
            made = call(client, "POST", f"/books/{book_id}/assets", card)
            cards[book["name"], card["title"]] = made["id"]
        for start, end, label in book["arrows"]:
            ends = [cards[book["name"], title] for title in (start, end)]
            arrow = {"from_asset_id": ends[0], "to_asset_id": ends[1], "label": label}
            call(client, "POST", f"/books/{book_id}/links", arrow)
        call(client, "POST", f"/books/{book_id}/organize?suggest_arrows=false")
    return books, cards


def add_time(client: TestClient, courses: dict[str, int]) -> None:
    """Weekly free time and classes, then the deadlines."""
    slots = [{"kind": "free", "weekday": d, "start": "19:00", "end": "22:00"} for d in range(7)]
    slots += [{"kind": "free", "weekday": d, "start": "09:00", "end": "11:30"} for d in (5, 6)]
    for day, code in ((0, "CT101"), (2, "DS201")):
        slots.append({"kind": "class", "weekday": day, "start": "07:30", "end": "10:00",
                      "course_id": courses[code], "label": "Room B12"})  # fmt: skip
    call(client, "PUT", "/free-slots/weekly", slots)
    for task in TASKS:
        body = {key: value for key, value in task.items() if key not in ("course", "due")}
        due = at(*task["due"]).isoformat()
        call(
            client, "POST", "/tasks", body | {"course_id": courses[task["course"]], "deadline": due}
        )


def add_questions(courses: dict[str, int], books: dict, cards: dict) -> list[int]:
    """The prepared exams and quiz questions. Returns the ids of the exams."""
    course_of = {book["name"]: courses[book["course"]] for book in BOOKS}
    names = ("type", "text", "options", "correct_answer", "explanation")
    exam_ids = []
    with Session(engine) as db:
        user = db.scalars(select(UserRow).where(UserRow.email == EMAIL)).one()
        for exam in EXAMS:
            book, questions = exam["book"], exam["questions"]
            types = list(dict.fromkeys(q[1] for q in questions))
            settings = ExamSettings(num_questions=len(questions), types=types, time_limit_min=15)
            row = ExamRow(user_id=user.id, course_id=course_of[book], title=exam["title"],
                          status="ready", source_book_ids=[books[book]],
                          settings=settings.model_dump(mode="json"))  # fmt: skip
            db.add(row)
            db.flush()
            for position, (card, *fields) in enumerate(questions):
                db.add(QuestionRow(exam_id=row.id, asset_id=cards[book, card], book_id=books[book],
                                   position=position, topic=card, status="verified",
                                   **dict(zip(names, fields, strict=True))))  # fmt: skip
            db.flush()
            rate(db, user, row)
            exam_ids.append(row.id)
        for book, card, *fields in QUIZ:
            # `by_ai` marks the question bank of the Quiz game; these were written by hand.
            db.add(QuestionRow(asset_id=cards[book, card], book_id=books[book], position=0,
                               topic=card, status="verified", by_ai=True, difficulty_elo=0.0,
                               **dict(zip(names, fields, strict=True))))  # fmt: skip
        db.commit()
    return exam_ids


def add_history(client: TestClient, exam_ids: list[int], books: dict) -> None:
    """One finished exam with two mistakes, and some study time in the past days."""
    for exam_id, exam in zip(exam_ids, EXAMS, strict=True):
        if exam["wrong"] is None:
            continue
        attempt = call(client, "POST", f"/exams/{exam_id}/attempts", {"mode": "exam"})["id"]
        right = {q[2]: (n, q[3], q[4]) for n, q in enumerate(exam["questions"])}
        for asked in call(client, "GET", f"/attempts/{attempt}/questions"):
            number, options, answer = right[asked["text"]]
            wrong = number in exam["wrong"]
            given = next(o for o in options if o != answer) if wrong else answer
            body = {"question_id": asked["id"], "answer": given, "time_ms": 21000,
                    "certainty": "not_sure" if wrong else "sure"}  # fmt: skip
            call(client, "PUT", f"/attempts/{attempt}/answers", body)
        call(client, "POST", f"/attempts/{attempt}/submit")
    for days, minutes in ((-5, 45), (-4, 30), (-3, 60), (-2, 40), (-1, 55)):
        begin = at(days, 19)
        call(client, "POST", "/study-time", {
            "started_at": begin.isoformat(), "book_id": books["Divide and Conquer"],
            "ended_at": (begin + timedelta(minutes=minutes)).isoformat()})  # fmt: skip


def main() -> None:
    """Make the account once, then say how to sign in."""
    with TestClient(app) as client:
        person = {"name": NAME, "email": EMAIL, "password": PASSWORD,
                  "confirm_password": PASSWORD}  # fmt: skip
        made = client.post(f"{API}/auth/signup", json=person)
        if made.status_code == 201:
            call(client, "PATCH", "/auth/me", {"language": "en"})
            courses = {c["code"]: call(client, "POST", "/courses", c)["id"] for c in COURSES}
            books, cards = add_books(client, courses)
            add_time(client, courses)
            exam_ids = add_questions(courses, books, cards)
            for name, book_id in books.items():  # without AI: the Book's own cards in lesson order
                body = {"book_ids": [book_id], "title": name, "use_ai": False}
                call(client, "POST", "/lectures", body)
            call(client, "POST", "/plans/generate")
            add_history(client, exam_ids, books)
        elif made.json()["error"]["code"] != "EMAIL_TAKEN":
            sys.exit(f"Sign-up was refused: {made.text}")
    print(f"Demo account ready. Email: {EMAIL}   Password: {PASSWORD}")


if __name__ == "__main__":
    main()
