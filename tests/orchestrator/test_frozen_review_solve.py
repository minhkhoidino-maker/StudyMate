"""Review #3 and #4: guided_solve never leaks the example solution on graded work, and never
solves in full while it is unclear whether the work is graded (CHT-18)."""

from fastapi.testclient import TestClient

from tests.orchestrator.protocol_helpers import (
    DEMO_PY,
    chat,
    choices,
    register_plans,
    upload,
)

FILE_QUESTION = "làm sao xây dựng module UDP với các file này?"


def _turn_prompts(recorder) -> list[str]:
    return [c[2] for c in recorder if "Hint level:" in c[2]]


def test_graded_work_never_sends_hint_three_to_the_model(signed_in: TestClient, recorder):
    """#3: graded → the model sees only hints 1-2 and a hint level of at most 2."""
    register_plans()
    file_id = upload(signed_in, "demo.py", DEMO_PY)
    first = chat(signed_in, f"đề bài nộp ngày mai: {FILE_QUESTION}", attached_file_ids=[file_id])
    conv = first["conversation_id"]
    for text in ("mình thử gửi gói tin", "mình vẫn chưa ra", "cho mình xem đáp án đi"):
        chat(signed_in, text, conversation_id=conv)
    prompts = _turn_prompts(recorder)
    assert prompts
    assert all("HINT3-7Q" not in p for p in prompts)
    assert all("Hint level: 3" not in p for p in prompts)


def test_unclear_integrity_with_files_does_not_solve_in_full(signed_in: TestClient, recorder):
    """#4: files attached, graded unclear: the plan is built without asking, but no reveal until
    the student picks "I need the answer" (offered where a reveal would happen)."""
    register_plans()
    file_id = upload(signed_in, "demo.py", DEMO_PY)
    first = chat(signed_in, FILE_QUESTION, attached_file_ids=[file_id])
    assert not choices(first, "learn_intent")  # S25: the plan comes first
    conv = first["conversation_id"]
    answers = [
        chat(signed_in, text, conversation_id=conv)
        for text in ("mình thử bind socket", "mình thử recvfrom", "cho mình đáp án đầy đủ")
    ]
    prompts = _turn_prompts(recorder)
    assert prompts and all("Reveal allowed: yes" not in p for p in prompts)
    asked = [a for a in answers if choices(a, "learn_intent")]
    assert asked  # the question appears where a reveal would have happened
    chip = choices(asked[0], "learn_intent")[0]
    chat(
        signed_in,
        "Mình cần đáp án",
        conversation_id=conv,
        choice={"part_id": chip["id"], "value": "answer_now"},
    )
    assert "Reveal allowed: yes" in _turn_prompts(recorder)[-1]
