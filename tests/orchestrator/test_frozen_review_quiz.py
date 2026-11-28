"""Review #1: a unit quiz is graded against its own unit, never against the current one."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from src.db import SessionLocal
from src.models.schemas import (
    CheckQuestion,
    QuestionType,
    QuizAnswerIn,
    QuizItem,
    QuizSubmit,
    SubUnit,
    Unit,
    UnitPlan,
    UnitQuiz,
)
from src.models.tables import ConversationRow, LessonStateRow, UserRow
from src.orchestrator import teaching


def _plan() -> UnitPlan:
    def unit(title: str) -> Unit:
        check = CheckQuestion(question="q?", expected_answer="a")
        sub = SubUnit(
            title=title, goal=title, check_questions=[check], chunk_ids=[1], est_minutes=5
        )
        return Unit(title=title, goal=title, sub_units=[sub])

    return UnitPlan(topic="T", units=[unit("Một"), unit("Hai"), unit("Ba")])


def _quiz() -> UnitQuiz:
    item = QuizItem(type=QuestionType.true_false, text="x?", answer="true", chunk_id=1)
    return UnitQuiz(items=[item, item, item])


def _lesson(db, current_unit: int) -> tuple[UserRow, LessonStateRow]:
    """Unit 1's quiz is pending while the student already stands in `current_unit`."""
    user = db.scalars(select(UserRow)).first()
    conv = ConversationRow(user_id=user.id, title="c")
    db.add(conv)
    db.flush()
    progress = [
        {"unit_index": u, "sub_unit_index": s, "status": "pending"}
        for u in (1, 2, 3)
        for s in (0, 1)
    ]
    row = LessonStateRow(
        user_id=user.id,
        conversation_id=conv.id,
        kind="lesson",
        unit_plan=_plan().model_dump(mode="json"),
        current_unit=current_unit,
        current_sub_unit=1,
        progress=progress,
        pending_quiz=_quiz().model_dump(mode="json"),
    )
    db.add(row)
    db.flush()
    row.pending_quiz_id = f"L{row.id}-U1"
    db.commit()
    return user, row


def _status(row: LessonStateRow, unit: int, sub: int) -> str:
    return next(
        p["status"] for p in row.progress if p["unit_index"] == unit and p["sub_unit_index"] == sub
    )


def _submit(row: LessonStateRow, answer: str) -> QuizSubmit:
    return QuizSubmit(
        quiz_id=row.pending_quiz_id,
        answers=[QuizAnswerIn(item_id=f"i{i}", answer=answer) for i in (1, 2, 3)],
    )


def test_old_quiz_after_moving_on_marks_its_own_unit(signed_in: TestClient) -> None:
    with SessionLocal() as db:
        user, row = _lesson(db, current_unit=2)
        result = teaching.grade_unit_quiz(db, user, row.id, _submit(row, "true"))
        db.refresh(row)
        assert result.passed
        assert _status(row, 1, 0) == "done"
        assert _status(row, 2, 0) == "pending"  # unit 2 is not marked
        assert row.current_unit == 2  # and not skipped to 3


def test_weak_result_of_an_old_quiz_does_not_touch_the_current_unit(
    signed_in: TestClient,
) -> None:
    with SessionLocal() as db:
        user, row = _lesson(db, current_unit=2)
        result = teaching.grade_unit_quiz(db, user, row.id, _submit(row, "false"))
        db.refresh(row)
        assert not result.passed
        assert _status(row, 1, 0) == "weak"
        assert _status(row, 2, 0) == "pending"
        assert row.current_unit == 2


def test_advance_clears_the_pending_quiz_and_keeps_weak() -> None:
    row = LessonStateRow(
        user_id=1,
        conversation_id=1,
        kind="lesson",
        current_unit=1,
        current_sub_unit=1,
        progress=[{"unit_index": 1, "sub_unit_index": 0, "status": "weak"}],
        pending_quiz=_quiz().model_dump(mode="json"),
        pending_quiz_id="L1-U1",
    )
    assert teaching._advance(row, _plan())
    assert row.current_unit == 2
    assert row.pending_quiz is None and row.pending_quiz_id is None
    assert row.progress[0]["status"] == "weak"  # leaving a unit must not turn weak into done
