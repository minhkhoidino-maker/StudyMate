"""Review #2: an empty evidence must not bypass the child_evidence check (ACC-12)."""

import json

from src.orchestrator.level import guess_level
from tests.orchestrator.test_level import Scripted


def test_primary_guess_without_evidence_and_without_child_words_is_dropped() -> None:
    answer = {"level": "primary", "confidence": 0.9, "evidence": ""}
    llm = Scripted([json.dumps(answer)])
    assert guess_level(llm, ["explain the master theorem for recurrences"]) is None


def test_empty_evidence_is_still_fine_for_a_non_primary_guess() -> None:
    answer = {"level": "high", "confidence": 0.9, "evidence": ""}
    guess = guess_level(Scripted([json.dumps(answer)]), ["đạo hàm của hàm số"])
    assert guess is not None
