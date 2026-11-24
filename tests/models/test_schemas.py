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
