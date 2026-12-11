"""Study roadmap to task_confirm card (CHT-02): routing, normalization, file context, fallback."""

from datetime import timedelta

from src.ai.stub import StubClient
from src.models.schemas import ParsedTasks, Priority, Route, TaskCreate, TaskType
from src.orchestrator.course import wants_course
from src.orchestrator.rules import classify_by_rules
from src.planner import service as planner


def _create_course(client, code: str = "DSA101", name: str = "Cấu trúc dữ liệu") -> int:
    res = client.post("/api/v1/courses", json={"code": code, "name": name})
    assert res.status_code == 201
    return res.json()["id"]


def test_roadmap_routing_rules() -> None:
    d_vi = classify_by_rules("Lập lộ trình học DSA trong 4 tuần")
    assert d_vi is not None and d_vi.route == Route.planner
    assert not wants_course("Lập lộ trình học DSA trong 4 tuần")

    d_en = classify_by_rules("Build a study roadmap for Calculus in 2 weeks")
    assert d_en is not None and d_en.route == Route.planner

    # Plan-in-words still goes to explain, not planner.
    d_words = classify_by_rules("Chỉ đề xuất lộ trình học DSA, không thêm vào lịch")
    assert d_words is not None and d_words.route == Route.explain

    # Explicit web search still goes to web.
    d_web = classify_by_rules("Tìm trên mạng lộ trình học Python")
    assert d_web is not None and d_web.route == Route.web


def test_roadmap_returns_task_confirm_and_horizon_note(signed_in) -> None:
    course_id = _create_course(signed_in)
    now = planner.local_now()

    def fake_roadmap(_system: str, _user: str) -> ParsedTasks:
        return ParsedTasks(
            tasks=[
                TaskCreate(
                    course_id=999999,  # invalid id -> normalized to user's course
                    title="Tuần 1: Mảng & Danh sách liên kết",
                    type=TaskType.assignment,  # forced to self_study
                    deadline=now + timedelta(days=5),
                    est_hours=4.0,
                    priority=Priority.normal,
                ),
                TaskCreate(
                    course_id=course_id,
                    title="Tuần 2: Stack & Queue",
                    type=TaskType.self_study,
                    deadline=now + timedelta(days=3),  # earlier than step 1 -> shifted after it
                    est_hours=4.0,
                ),
                TaskCreate(
                    course_id=course_id,
                    title="Tuần 4: Đồ thị & Ôn tập",
                    type=TaskType.self_study,
                    deadline=now + timedelta(days=28),
                    est_hours=6.0,
                    priority=Priority.high,
                ),
            ]
        )

    StubClient.register(ParsedTasks, fake_roadmap)
    res = signed_in.post(
        "/api/v1/chat",
        json={"text": "Lập lộ trình học DSA trong 4 tuần"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "planner"
    assert "roadmap" in body["checks_passed"]
    assert "butler_plan" in body["checks_passed"]  # v2 WP20: a butler plan, not a card
    assert "14 ngày" in body["text"]

    planned = signed_in.get("/api/v1/butler/actions").json()
    tasks = [a["args"] for a in planned if a["action"] == "task.add"]
    assert len(tasks) == 3
    assert all(t["course_id"] == course_id for t in tasks)
    assert all(t["type"] == "self_study" for t in tasks)
    # Nothing is saved to Tasks until the student says yes.
    assert signed_in.get("/api/v1/tasks").json() == []


def test_roadmap_uses_attached_file_sources(signed_in) -> None:
    course_id = _create_course(signed_in)
    upload = signed_in.post(
        "/api/v1/files",
        data={"course_id": str(course_id)},
        files={
            "file": (
                "dsa_outline.txt",
                b"Chuong 1: Mang va danh sach lien ket.\nChuong 2: Cay nhi phan va do thi.",
                "text/plain",
            )
        },
    )
    assert upload.status_code == 202
    file_id = upload.json()["id"]

    seen_prompts: list[str] = []
    now = planner.local_now()

    def fake_roadmap(_system: str, user: str) -> ParsedTasks:
        seen_prompts.append(user)
        return ParsedTasks(
            tasks=[
                TaskCreate(
                    course_id=course_id,
                    title="Chặng 1: Chương 1 — Mảng và danh sách liên kết",
                    type=TaskType.self_study,
                    deadline=now + timedelta(days=5),
                    est_hours=3.0,
                ),
                TaskCreate(
                    course_id=course_id,
                    title="Chặng 2: Chương 2 — Cây nhị phân và đồ thị",
                    type=TaskType.self_study,
                    deadline=now + timedelta(days=12),
                    est_hours=4.0,
                ),
            ]
        )

    StubClient.register(ParsedTasks, fake_roadmap)
    res = signed_in.post(
        "/api/v1/chat",
        json={
            "text": "Lập lộ trình ôn tập theo tài liệu này",
            "attached_file_ids": [file_id],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "planner"
    assert "sources_attached" in body["checks_passed"]
    assert len(body["sources"]) >= 1
    assert any("<source " in p for p in seen_prompts)
    assert "butler_plan" in body["checks_passed"]


def test_roadmap_without_course_returns_plan_in_words(signed_in) -> None:
    res = signed_in.post("/api/v1/chat", json={"text": "Lập lộ trình học Python 2 tuần"})
    assert res.status_code == 200
    body = res.json()
    assert body["action"] is None
    assert "chưa có môn học" in body["text"].lower()


def test_roadmap_ai_unavailable_returns_fallback(signed_in) -> None:
    _create_course(signed_in)
    # No StubClient fixture registered -> LLMError("LLM_UNAVAILABLE")
    res = signed_in.post("/api/v1/chat", json={"text": "Lập lộ trình học DSA trong 2 tuần"})
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "planner"
    assert body["action"] is None
    assert "không khả dụng" in body["text"].lower()
