# FROZEN (Agent 3, approved 2026-11-28): change only with the lead's OK.
"""The learner level is inferred from what the student posts, saved on the account, shown once
as a chip the student can correct, and never overrides the student's own choice (ACC-12, S30;
docs/agents/agent1/protocols/00-framework.md section 3, infer_level.md)."""

import pytest
from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.models.schemas import LearnerLevel, LevelGuess
from tests.orchestrator.protocol_helpers import (
    API,
    chat,
    choices,
    course,
    level_marker,
    used,
)

WAIT = pytest.mark.xfail(strict=True, reason="ACC-12 level inference not wired yet (Phase 2)")


def _me(client: TestClient) -> dict:
    return client.get(f"{API}/auth/me").json()


# [Antigravity 2026-11-28: enabled]
def test_a_grade_named_in_the_message_saves_the_level(signed_in: TestClient, recorder):
    """S30: "em học lớp 3" is a code signal: primary is saved as inferred, without an AI call
    for the level, and the answer uses the primary level block."""
    res = chat(signed_in, "em học lớp 3, phân số là gì ạ")
    me = _me(signed_in)
    assert (me["learner_level"], me["learner_level_source"]) == ("primary", "inferred")
    assert not used(recorder, "infer_level")
    assert choices(res, "level")
    marker = level_marker("general_question", "primary")
    assert any(marker in system for _, system, _ in recorder)


# [Antigravity 2026-11-28: enabled]
def test_the_level_chip_is_shown_once(signed_in: TestClient, recorder):
    """The chip comes the first time a level is saved, not on every answer."""
    first = chat(signed_in, "em học lớp 7, phương trình bậc nhất là gì?")
    second = chat(
        signed_in, "còn bất phương trình thì sao?", conversation_id=first["conversation_id"]
    )
    assert choices(first, "level")
    assert not choices(second, "level")


# [Antigravity 2026-11-28: enabled]
def test_pressing_the_chip_saves_the_students_choice(signed_in: TestClient, recorder):
    """A chip press sends its value; the level is then the student's own (source student)."""
    res = chat(signed_in, "em học lớp 7, phương trình bậc nhất là gì?")
    chip = choices(res, "level")[0]
    values = {o["value"] for o in chip["options"]}
    assert {"primary", "high", "university"} <= values | {"middle"}
    chat(
        signed_in,
        "Cấp 3",
        conversation_id=res["conversation_id"],
        choice={"part_id": chip["id"], "value": "high"},
    )
    me = _me(signed_in)
    assert (me["learner_level"], me["learner_level_source"]) == ("high", "student")


def test_a_level_the_student_chose_is_never_overwritten(signed_in: TestClient, recorder):
    """After PATCH /auth/me {learner_level}, later signals and guesses change nothing (a lock:
    it passes before inference exists and must keep passing after)."""
    assert (
        signed_in.patch(f"{API}/auth/me", json={"learner_level": "university"}).status_code == 200
    )
    StubClient.register(
        LevelGuess, lambda s, u: LevelGuess(level=LearnerLevel.primary, confidence=0.95)
    )
    for text in ("em học lớp 3 ạ", "phân số là gì ạ", "em chưa hiểu ạ", "cô giáo bảo em làm"):
        res = chat(signed_in, text)
        assert not choices(res, "level")
    me = _me(signed_in)
    assert (me["learner_level"], me["learner_level_source"]) == ("university", "student")


def test_patch_learner_level_sets_the_source_to_student(signed_in: TestClient):
    """The schema branch already marks a level sent by the student as source student."""
    res = signed_in.patch(f"{API}/auth/me", json={"learner_level": "middle"})
    assert (res.json()["learner_level"], res.json()["learner_level_source"]) == (
        "middle",
        "student",
    )


# [Antigravity 2026-11-28: enabled]
def test_a_university_course_code_is_a_signal(signed_in: TestClient, recorder):
    """A course code like CSC10014 means university, saved as inferred (code signal)."""
    course(signed_in, "CSC10014", "Tư duy tính toán")
    chat(signed_in, "đệ quy là gì?")
    me = _me(signed_in)
    assert (me["learner_level"], me["learner_level_source"]) == ("university", "inferred")


# [Antigravity 2026-11-28: enabled]
def test_the_ai_guess_needs_enough_messages_and_confidence(signed_in: TestClient, recorder):
    """No code signal: the cheap infer_level card runs only after 3 messages, and a guess below
    0.7 confidence is not saved; at 0.8 it is."""
    StubClient.register(
        LevelGuess, lambda s, u: LevelGuess(level=LearnerLevel.middle, confidence=0.5)
    )
    conv = None
    for text in ("phương trình là gì?", "cho ví dụ đi", "còn nghiệm là gì?"):
        conv = chat(signed_in, text, conversation_id=conv)["conversation_id"]
    assert used(recorder, "infer_level")
    assert _me(signed_in)["learner_level"] is None
    StubClient.register(
        LevelGuess, lambda s, u: LevelGuess(level=LearnerLevel.middle, confidence=0.8)
    )
    chat(signed_in, "thế còn hệ phương trình?", conversation_id=conv)
    me = _me(signed_in)
    assert (me["learner_level"], me["learner_level_source"]) == ("middle", "inferred")
