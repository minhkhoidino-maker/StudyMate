"""The essay-grading prompt is the card alone, small enough for an 8000 tokens/minute tier
(EXM-24, CHT-14)."""

from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.models.schemas import EssayGrade, RubricScore
from tests.exams.helpers import check, start
from tests.exams.test_essay import MODEL, _essay_exam


def test_essay_prompt_has_card_but_not_exam_protocol(signed_in: TestClient):
    """The essay prompt carries the card's rubric rules, not the whole exam protocol."""
    systems: list[str] = []

    def fixture(system, user):
        systems.append(system)
        return EssayGrade(
            scores=[
                RubricScore(name="Correct idea", score=1, comment="ok"),
                RubricScore(name="Clear steps", score=1, comment="ok"),
            ],
            reason="Good",
            confidence=0.9,
        )

    exam_id, qid = _essay_exam(signed_in)
    StubClient.register(EssayGrade, fixture)
    aid = start(signed_in, exam_id)["id"]
    res = check(signed_in, aid, qid, MODEL)
    assert res.status_code == 200, res.text
    assert systems, "the essay was not graded by the model"
    assert "# Exam protocol" not in systems[0]
    assert len(systems[0]) < 9000  # characters, about 2500 tokens
