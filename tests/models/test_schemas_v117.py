"""Schema v1.17: teaching protocols (ACC-12, CHT-17, CHT-18, LIB-14, LIB-15, SET-07) and the
validators for BUG-03 (null in PATCH), BUG-04 (naive deadlines) and BUG-16 (study window)."""

from datetime import UTC, datetime, time

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.models.schemas import (
    ALLOWED_FILE_TYPES,
    ChatTaskIntent,
    ConversationUpdate,
    CourseUpdate,
    LessonState,
    Message,
    QuizItem,
    Response,
    RubricScore,
    StudyPreferences,
    StudyPreferencesUpdate,
    TaskUpdate,
    UnitPlan,
    UserUpdate,
)

API = "/api/v1"
NOW = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)


# --- BUG-03: null in a PATCH body -----------------------------------------------------------


@pytest.mark.parametrize(
    ("schema", "body"),
    [
        (UserUpdate, {"name": None}),
        (UserUpdate, {"language": None}),
        (StudyPreferencesUpdate, {"session_minutes": None}),
        (StudyPreferencesUpdate, {"daily_rest_intervals": None}),
        (StudyPreferencesUpdate, {"aquarium_scene": None}),
        (CourseUpdate, {"code": None}),
        (CourseUpdate, {"name": None}),
        (ConversationUpdate, {"title": None}),
    ],
)
def test_null_is_rejected_for_not_null_fields(schema, body) -> None:
    with pytest.raises(ValidationError):
        schema.model_validate(body)


def test_null_still_clears_nullable_fields() -> None:
    assert UserUpdate.model_validate({"school_year": None, "study_goal": None}).school_year is None
    prefs = StudyPreferencesUpdate.model_validate({"preferred_start": None, "preferred_end": None})
    assert prefs.preferred_start is None
    assert UserUpdate.model_validate({}).model_dump(exclude_unset=True) == {}


def test_patch_with_null_name_is_422_not_500(signed_in: TestClient) -> None:
    res = signed_in.patch(f"{API}/auth/me", json={"name": None})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"
    res = signed_in.patch(f"{API}/settings/study-preferences", json={"session_minutes": None})
    assert res.status_code == 422


# --- BUG-04: deadlines need a time zone -----------------------------------------------------


def test_task_update_rejects_a_naive_deadline() -> None:
    with pytest.raises(ValidationError):
        TaskUpdate(deadline=datetime(2030, 1, 1, 10, 0))
    assert TaskUpdate(deadline=datetime(2030, 1, 1, 10, 0, tzinfo=UTC)).deadline is not None


def test_chat_intent_rejects_a_naive_deadline() -> None:
    with pytest.raises(ValidationError):
        ChatTaskIntent.model_validate_json(
            '{"op": "task_deadline", "deadline": "2030-01-05T23:59:00"}'
        )
    intent = ChatTaskIntent.model_validate_json(
        '{"op": "task_deadline", "deadline": "2030-01-05T23:59:00+07:00"}'
    )
    assert intent.deadline is not None and intent.deadline.tzinfo is not None


# --- BUG-16: study window ------------------------------------------------------------------


def test_study_window_must_end_after_it_starts() -> None:
    with pytest.raises(ValidationError):
        StudyPreferencesUpdate(preferred_start=time(22, 0), preferred_end=time(8, 0))
    ok = StudyPreferencesUpdate(preferred_start=time(8, 0), preferred_end=time(22, 0))
    assert ok.preferred_end == time(22, 0)


# --- v1.17 additions -------------------------------------------------------------------------


def test_learner_level_chosen_by_the_student_sets_the_source(signed_in: TestClient) -> None:
    me = signed_in.get(f"{API}/auth/me").json()
    assert me["learner_level"] is None and me["learner_level_source"] is None
    res = signed_in.patch(f"{API}/auth/me", json={"learner_level": "middle"})
    assert res.status_code == 200
    assert res.json()["learner_level"] == "middle"
    assert res.json()["learner_level_source"] == "student"
    assert (
        signed_in.patch(f"{API}/auth/me", json={"learner_level": "kindergarten"}).status_code == 422
    )


def test_aquarium_scene_is_stored_on_the_account(signed_in: TestClient) -> None:
    assert signed_in.get(f"{API}/settings/study-preferences").json()["aquarium_scene"] == "lively"
    res = signed_in.patch(f"{API}/settings/study-preferences", json={"aquarium_scene": "calm"})
    assert res.status_code == 200 and res.json()["aquarium_scene"] == "calm"
    assert StudyPreferences(user_id=1).aquarium_scene.value == "lively"


def test_code_files_are_allowed_and_read_as_text(signed_in: TestClient) -> None:
    assert "py" in ALLOWED_FILE_TYPES and "cpp" in ALLOWED_FILE_TYPES
    code = b"import socket\n\nsock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
    res = signed_in.post(f"{API}/files", files={"file": ("demo.py", code, "text/plain")})
    assert res.status_code in (200, 201, 202)
    file = signed_in.get(f"{API}/files/{res.json()['id']}").json()
    assert file["status"] == "ready"
    assert "SOCK_DGRAM" in signed_in.get(f"{API}/files/{file['id']}/pages/1").json()["text"]


def _plan() -> dict:
    step = {
        "title": "Con trỏ và địa chỉ",
        "terms": [{"term": "con trỏ", "definition": "biến lưu địa chỉ", "page": 7, "chunk_id": 3}],
        "check_questions": [{"question": "Vì sao?", "expected_answer": "Vì p lưu địa chỉ."}],
        "est_minutes": 10,
    }
    return {"topic": "Con trỏ", "units": [{"title": "Con trỏ", "sub_units": [step]}]}


def test_unit_plan_is_a_tree_with_time_estimates() -> None:
    plan = UnitPlan.model_validate(_plan())
    assert plan.units[0].sub_units[0].est_minutes == 10
    too_many_terms = _plan()
    too_many_terms["units"][0]["sub_units"][0]["terms"] *= 5
    with pytest.raises(ValidationError):
        UnitPlan.model_validate(too_many_terms)


def test_lesson_state_keeps_the_plan_of_its_kind() -> None:
    base = {"id": 1, "user_id": 1, "conversation_id": 1, "started_at": NOW, "updated_at": NOW}
    LessonState.model_validate({**base, "kind": "lesson", "unit_plan": _plan()})
    with pytest.raises(ValidationError):
        LessonState.model_validate({**base, "kind": "cram", "unit_plan": _plan()})


def test_quiz_items_are_never_essays() -> None:
    item = {"type": "essay", "text": "Explain", "answer": "...", "chunk_id": 1}
    with pytest.raises(ValidationError):
        QuizItem.model_validate(item)


def test_response_parts_are_a_discriminated_union() -> None:
    response = Response.model_validate(
        {
            "route": "explain",
            "text": "...",
            "parts": [
                {"kind": "text"},
                {
                    "kind": "choices",
                    "id": "lvl",
                    "purpose": "level",
                    "options": [{"label": "Đúng rồi", "value": "middle"}],
                },
                {
                    "kind": "safety_banner",
                    "id": "sb",
                    "contacts": [{"label": "Cấp cứu", "number": "115"}],
                },
            ],
        }
    )
    assert [p.kind for p in response.parts] == ["text", "choices", "safety_banner"]
    with pytest.raises(ValidationError):
        Response.model_validate({"route": "explain", "text": "", "parts": [{"kind": "poster"}]})


def test_message_saved_before_v1_17_reads_parts_as_empty() -> None:
    message = Message.model_validate(
        {
            "id": 1,
            "conversation_id": 1,
            "role": "assistant",
            "text": "hi",
            "parts": None,
            "created_at": NOW,
        }
    )
    assert message.parts == []


def test_rubric_score_evidence_is_optional() -> None:
    assert RubricScore(name="Nội dung", score=0.5).evidence == ""
