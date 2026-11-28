"""A general explanation (no hits) is written with the general_question card (CHT-10, CHT-14)."""

from src.ai.stub import StubClient
from src.orchestrator.handlers import compose_answer

ANSWER = (
    "A **base case** stops a recursive function.\n\n"
    "For example: factorial(0) returns 1 and the calls stop.\n\n"
    "Why would factorial never end without it?"
)


class Recorder(StubClient):
    def __init__(self) -> None:
        super().__init__()
        self.systems: list[str] = []
        self.users: list[str] = []

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        self.systems.append(system)
        self.users.append(user)
        return ANSWER


def test_no_hits_uses_the_general_question_card() -> None:
    llm = Recorder()
    text, checks = compose_answer(llm, "What is a base case?", "normal", "en", [])
    assert text == ANSWER and "labelled" in checks
    assert "You are StudyMate, a patient teacher" in llm.systems[0]
    assert "Explanation level: normal" in llm.users[0]
    assert "Reply in language: en" in llm.users[0]
    assert "<message>What is a base case?</message>" in llm.users[0]


def test_sources_still_use_answer_with_sources() -> None:
    from src.models.schemas import SearchHit

    hit = SearchHit(
        chunk_id=1, file_id=1, file_name="n.md", page=1, snippet="A base case stops.", score=0.9
    )
    llm = Recorder()
    compose_answer(llm, "What is a base case?", "normal", "en", [hit])
    assert "You are StudyMate, a patient teacher" not in llm.systems[0]


def test_card_asks_for_paragraphs_and_a_bold_cap() -> None:
    """The structure and bold_cap rules are in the card text, not left to chance (CHT-14)."""
    from src.orchestrator.protocols import render_card

    card = render_card("general_question")
    assert "blank line" in card and "at most 2 spans" in card
