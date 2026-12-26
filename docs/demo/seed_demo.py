"""Make the demo account for the 5-minute demo (docs/demo/README.md).

Run it while the server is up (backend on port 8000):

    .venv\\Scripts\\python.exe docs\\demo\\seed_demo.py

It talks to the running server over HTTP, so it fills whatever database that server uses.
Use a separate database for the demo (see README), never your real one. Running it again
on the same database only adds what is missing.
"""

import sys
from datetime import datetime, timedelta, timezone

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/") + "/api/v1"
# Test account for the demo only (not a real person's password).
EMAIL = "demo@studymate.dev"
PASSWORD = "demo12345"
NAME = "An"
VN = timezone(timedelta(hours=7))

COURSES = [
    {"code": "CSC10004", "name": "Cấu trúc dữ liệu và giải thuật", "credits": 4, "color": "#E86F24"},
    {"code": "BAA00101", "name": "Triết học Mác - Lênin", "credits": 2, "color": "#9D5E34"},
]


def at(days: int, hour: int) -> str:
    """A time `days` from today at `hour`:00, Vietnam time."""
    day = datetime.now(VN).date() + timedelta(days=days)
    return datetime(day.year, day.month, day.day, hour, tzinfo=VN).isoformat()


def main() -> None:
    client = httpx.Client(timeout=30)
    made = client.post(
        f"{BASE}/auth/signup",
        json={"name": NAME, "email": EMAIL, "password": PASSWORD, "confirm_password": PASSWORD},
    )
    if made.status_code not in (200, 201):  # already there: sign in
        signed = client.post(f"{BASE}/auth/signin", json={"email": EMAIL, "password": PASSWORD})
        signed.raise_for_status()
    have = {c["code"]: c for c in client.get(f"{BASE}/courses").json()}
    ids = {}
    for course in COURSES:
        if course["code"] not in have:
            res = client.post(f"{BASE}/courses", json=course)
            res.raise_for_status()
            have[course["code"]] = res.json()
        ids[course["code"]] = have[course["code"]]["id"]
    titles = {t["title"] for t in client.get(f"{BASE}/tasks").json()}
    tasks = [
        {"course_id": ids["CSC10004"], "title": "Thi giữa kỳ CTDL", "type": "exam",
         "deadline": at(5, 7), "est_hours": 6, "priority": "normal"},
        {"course_id": ids["BAA00101"], "title": "Tiểu luận Triết", "type": "assignment",
         "deadline": at(5, 23), "est_hours": 6, "priority": "normal"},
    ]  # fmt: skip
    for task in tasks:
        if task["title"] not in titles:
            client.post(f"{BASE}/tasks", json=task).raise_for_status()
    print(f"Demo account ready: {EMAIL} / {PASSWORD}")
    print("Courses:", ", ".join(f"{c['code']} ({c['credits']} tín chỉ)" for c in COURSES))
    print("Tasks: CTDL midterm and the philosophy essay, both due in 5 days")


if __name__ == "__main__":
    main()
