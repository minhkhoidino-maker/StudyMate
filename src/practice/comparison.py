"""Comparison assets: the other panels are graded against the one the student marked as the
reference (A16, v2 WP07). Rules first; a panel they are unsure about goes to the AI referee."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, load_prompt
from src.books.assets import get_asset_for
from src.core.errors import AppError
from src.exams.grading import free_text_grade, key_words
from src.models.schemas import (
    AnswerLogCreate,
    AnswerSource,
    ComparisonGrade,
    ComparisonGradeRequest,
    GradedBy,
    PanelGrade,
    ShortAnswerGrade,
)
from src.models.tables import AnswerLogRow, UserRow
from src.practice.answers import record_answer
from src.referee.service import needs_ai, review

AI_STEPS = (0, 0.5, 1)


def grade_panels(panels: list[dict[str, Any]], reference: int) -> list[PanelGrade]:
    """Each panel's details as one short answer to the reference panel's details. Pure."""
    texts = ["\n".join(panel.get("details") or []) for panel in panels]
    grades = []
    for number, text in enumerate(texts):
        if number != reference:
            credit, sure, missing = free_text_grade(texts[reference], text)
            grade = PanelGrade(panel=number, credit=credit, confidence=sure, missing=missing[:50])
            grades.append(grade)
    return grades


def _quotes(grade: PanelGrade, answer: str) -> bool:
    """AI's reason points to words that really are in the student's answer."""
    return bool(set(key_words(grade.reason)) & set(key_words(answer)))


def _checked(
    db: Session, user: UserRow, grade: PanelGrade, reference: str, answer: str
) -> PanelGrade:
    """The referee's word on a panel the rules are unsure about (A17): AI's credit replaces ours
    only when AI is sure and its reason quotes the answer."""
    if not answer.strip() or not needs_ai(grade.confidence):
        return grade

    def ask(client: LLMClient) -> PanelGrade:
        request = f"<reference>{reference}</reference>\n<student_answer>{answer}</student_answer>"
        said = client.generate_json(load_prompt("grade_comparison"), request, ShortAnswerGrade)
        credit = min(AI_STEPS, key=lambda step: abs(step - said.credit))
        changes = {"credit": credit, "confidence": said.confidence, "reason": said.reason}
        return grade.model_copy(update=changes | {"graded_by": GradedBy.ai})

    def backed(one: PanelGrade) -> float:
        if one.graded_by == GradedBy.rules:
            return 0.5
        return 1.0 if not needs_ai(one.confidence) and _quotes(one, answer) else 0.0

    decision = review(
        db,
        user,
        "A16",
        {"reference": reference, "answer": answer},
        grade,
        grade.confidence,
        ask,
        metric=backed,
        same=lambda ours, theirs: ours.credit == theirs.credit,
    )
    return decision.result


def grade_asset(
    db: Session, user: UserRow, asset_id: int, body: ComparisonGradeRequest
) -> ComparisonGrade:
    """Grade a comparison asset and log it as an answer on this topic. Grading the same text
    again gives the same grade and is not logged twice."""
    asset = get_asset_for(db, user, asset_id)
    content = asset.content or {}
    reference = content.get("reference_panel")
    if asset.format != "comparison" or reference is None:
        raise AppError("VALIDATION_ERROR", "Mark one panel of a comparison as the reference", 422)
    panels = content["panels"]
    if not any((line or "").strip() for line in panels[reference].get("details") or []):
        raise AppError("VALIDATION_ERROR", "The reference panel has no text to compare with", 422)
    texts = ["\n".join(panel.get("details") or []) for panel in panels]
    grades = [
        _checked(db, user, grade, texts[reference], texts[grade.panel])
        for grade in grade_panels(panels, reference)
    ]
    result = ComparisonGrade(
        panels=grades,
        credit=round(sum(grade.credit for grade in grades) / len(grades), 3),
        confidence=min(grade.confidence for grade in grades),
    )
    others = [p.get("details") or [] for i, p in enumerate(panels) if i != reference]
    given = "\n---\n".join("\n".join(lines) for lines in others)[:20_000]
    last = db.scalar(
        select(AnswerLogRow.answer)
        .where(
            AnswerLogRow.user_id == user.id,
            AnswerLogRow.asset_id == asset.id,
            AnswerLogRow.source == AnswerSource.comparison.value,
        )
        .order_by(AnswerLogRow.id.desc())
    )
    if given.strip("-\n ") and given != last:
        data = AnswerLogCreate(
            source=AnswerSource.comparison,
            asset_id=asset.id,
            answer=given,
            credit=result.credit,
            grade_confidence=result.confidence,
            certainty=body.certainty,
            time_ms=body.time_ms,
        )
        record_answer(db, user, data, commit=False)
    db.commit()
    return result
