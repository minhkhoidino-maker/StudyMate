from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from src.models.schemas import Priority, TaskType
from src.planner.quick_add import parse_fields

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
