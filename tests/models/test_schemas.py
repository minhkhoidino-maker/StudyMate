from datetime import UTC, datetime, time, timedelta

import pytest
from pydantic import ValidationError

from src.models.schemas import FreeSlotCreate, Message, Question, TaskCreate


def test_free_slot_needs_exactly_one_of_weekday_or_date() -> None:
    with pytest.raises(ValidationError):
        FreeSlotCreate(kind="free", start=time(9), end=time(10))


def test_free_slot_end_after_start() -> None:
    with pytest.raises(ValidationError):
        FreeSlotCreate(kind="free", weekday=0, start=time(10), end=time(9))


def test_task_deadline_must_be_future() -> None:
    with pytest.raises(ValidationError):
        TaskCreate(
            course_id=1, title="Lab", type="lab", deadline=datetime.now(UTC) - timedelta(hours=1)
        )


def test_multiple_choice_needs_four_distinct_options() -> None:
    with pytest.raises(ValidationError):
        Question(
            id=1,
            exam_id=1,
            position=0,
            type="multiple_choice",
            text="Q?",
            options=["a", "a", "b", "c"],
            correct_answer="a",
            explanation="",
            source_chunk_id=1,
        )


def test_message_saved_before_v1_10_reads_web_sources_as_empty() -> None:
    """v1.10: old rows have NULL in messages.web_sources (IDEA-001 Phase 5)."""
    row = {
        "id": 1,
        "conversation_id": 1,
        "role": "assistant",
        "text": "hi",
        "web_sources": None,
        "created_at": datetime.now(UTC),
    }
    assert Message.model_validate(row).web_sources == []


def test_ai_key_create_rejects_a_too_short_key_and_unknown_provider() -> None:
    """v1.11 (IDEA-005)."""
    from src.models.schemas import AiKeyCreate, AiKeyPublic

    assert AiKeyCreate(provider="openrouter", api_key="sk-or-12345678").model is None
    with pytest.raises(ValidationError):
        AiKeyCreate(provider="openrouter", api_key="short")
    with pytest.raises(ValidationError):
        AiKeyCreate(provider="unknown", api_key="sk-12345678")
    assert "api_key" not in AiKeyPublic.model_fields  # the key is never returned
