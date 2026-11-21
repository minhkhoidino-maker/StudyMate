from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from src.models.schemas import Priority, TaskType
from src.planner.quick_add import parse_fields, short_title

NOW = datetime(2026, 10, 26, 10, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))  # a Monday
API = "/api/v1"


def fields(text: str) -> dict:
    return parse_fields(text, NOW)


def test_case_1():
    assert (
        fields("OOP lab 3 due Friday 4h").items()
        >= {
            "deadline": datetime(2026, 10, 30, 23, 59, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")),
            "est_hours": 4.0,
            "type": TaskType.lab,
        }.items()
    )


def test_case_2():
    assert (
        fields("Thi giữa kỳ Giải tích ngày 15/11 lúc 9h30, ôn 10 tiếng").items()
        >= {
            "deadline": datetime(2026, 11, 15, 9, 30, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")),
            "est_hours": 10.0,
            "type": TaskType.exam,
        }.items()
    )


def test_case_3():
    assert (
        fields("urgent report tomorrow 11pm").items()
        >= {
            "deadline": datetime(2026, 10, 27, 23, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")),
            "est_hours": None,
            "priority": Priority.high,
            "type": TaskType.assignment,
        }.items()
    )


def test_case_4():
    assert (
        fields("quiz in 3 days").items()
        >= {
            "deadline": datetime(2026, 10, 29, 23, 59, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")),
            "type": TaskType.quiz,
        }.items()
    )


def test_case_5():
    assert (
        fields("học chương 2 thứ 7 tuần sau 2.5h").items()
        >= {
            "deadline": datetime(2026, 11, 7, 23, 59, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")),
            "est_hours": 2.5,
            "type": TaskType.self_study,
        }.items()
    )


def test_case_6():
    assert (
        fields("essay day after tomorrow").items()
        >= {
            "deadline": datetime(2026, 10, 28, 23, 59, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")),
        }.items()
    )


def test_case_7():
    assert (
        fields("project 31/02").items()
        >= {
            "deadline": None,
        }.items()
    )


def test_case_8():
    assert (
        fields("read something").items()
        >= {
            "deadline": None,
            "priority": Priority.normal,
        }.items()
    )


def test_api_case_9(signed_in: TestClient):
    response = signed_in.post(f"{API}/tasks/parse", json={"text": "lab friday"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NO_COURSE"


def test_api_case_10(signed_in: TestClient):
    signed_in.post(f"{API}/courses", json={"code": "OOP", "name": "Object Oriented Programming"})
    response = signed_in.post(f"{API}/tasks/parse", json={"text": "OOP lab due friday 4h"})
    assert response.status_code == 200
    assert response.json()["type"] == "task_confirm"
    assert len(response.json()["payload"]["tasks"]) == 1
    assert response.json()["payload"]["tasks"][0]["type"] == "lab"
    assert response.json()["payload"]["tasks"][0]["est_hours"] == 4.0
    assert signed_in.get(f"{API}/tasks").json() == []


def test_api_case_11(signed_in: TestClient):
    signed_in.post(f"{API}/courses", json={"code": "OOP", "name": "Object Oriented Programming"})
    signed_in.post(f"{API}/courses", json={"code": "MTH", "name": "Calculus"})
    response = signed_in.post(f"{API}/tasks/parse", json={"text": "homework due friday"})
    assert len(response.json()["payload"]["tasks"]) == 0
    assert response.json()["payload"]["question"] != ""


@pytest.mark.parametrize(
    "text,title",
    [
        (
            "Programming Techniques lab 4 due next Wednesday 23:59, about 4 hours",
            "Programming Techniques lab 4",
        ),
        ("OOP lab 3 due Friday 23:59, about 4 hours", "OOP lab 3"),
        ("CT midterm exam on 2/12, need 8 hours, important", "CT midterm exam"),
        ("DSA quiz next Tuesday, 3h", "DSA quiz"),
        (
            "Nộp bài tập Kỹ thuật lập trình thứ 6 tuần sau, khoảng 3 tiếng",
            "Bài tập Kỹ thuật lập trình",
        ),
        ("Báo cáo đồ án hạn nộp 15/11, 6 tiếng", "Báo cáo đồ án"),
        ("Report on sorting due Monday", "Report on sorting"),
        ("Tomorrow: OOP lab", "Tomorrow: OOP lab"),  # nothing before the date: keep the sentence
    ],
)
def test_fallback_title_is_short(text: str, title: str) -> None:
    """DSH-05: the rules fallback keeps only the words before the deadline, time or hours."""
    assert short_title(text) == title
