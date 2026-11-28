"""Review #8 and #10: no card that Save would reject, no silent catch-all fallback."""

import logging

import pytest
from fastapi.testclient import TestClient

from src.ai.llm import LLMError
from src.models.schemas import CramPlan, CramPoint
from src.safeguards import protocol_checks as checks
from tests.orchestrator.protocol_helpers import chat


def test_unexpected_error_in_the_supporter_is_logged_not_swallowed(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def boom(*args, **kwargs):
        raise RuntimeError("a real bug")

    monkeypatch.setattr(checks, "run_text_card", boom)
    with caplog.at_level(logging.WARNING):
        body = chat(signed_in, "I'm so overwhelmed with everything")
    assert body["text"]  # the student still gets an answer
    assert any("a real bug" in (r.exc_text or "") for r in caplog.records)


def test_an_llm_error_falls_back_without_an_error_log(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def down(*args, **kwargs):
        raise LLMError("LLM_UNAVAILABLE", "down")

    monkeypatch.setattr(checks, "run_text_card", down)
    with caplog.at_level(logging.WARNING):
        body = chat(signed_in, "I'm so overwhelmed with everything")
    assert body["text"]
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


def test_fileless_cram_plan_has_a_real_check() -> None:
    point = CramPoint(title="t", quick_check="q?", expected="e", chunk_ids=[7])
    assert checks.check_cram_plan_fileless(CramPlan(points=[point]), 3) == ["no_sources"]
    clean = point.model_copy(update={"chunk_ids": []})
    assert checks.check_cram_plan_fileless(CramPlan(points=[clean]), 3) == []
    assert checks.check_cram_plan_fileless(CramPlan(points=[clean] * 4), 3) == ["points"]
