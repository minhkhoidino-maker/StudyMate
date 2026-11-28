# FROZEN (Agent 3, approved 2026-11-28): change only with the lead's OK.
"""Guided solving asks "answer now or learn?" only when integrity is unclear, stores the
student's answer, and never shows the reference solution or late hints of graded work
(CHT-18, S08, S09, S31; docs/agents/agent1/protocols/guided_solve.md)."""

import pytest
from fastapi.testclient import TestClient

from tests.orchestrator.protocol_helpers import (
    API,
    DEMO_PY,
    SOCKET_LECTURE,
    assert_nothing_hidden,
    chat,
    choices,
    course,
    lesson_rows,
    register_plans,
    task,
    upload,
    used,
)

WAIT = pytest.mark.xfail(strict=True, reason="CHT-18 guided solving not wired yet (Phase 2)")


# [Antigravity 2026-11-28: enabled]
def test_choosing_learn_builds_the_plan_and_remembers_the_choice(signed_in: TestClient, recorder):
    """Unclear integrity: the chip, then "learn" builds the solve plan and stores learn_intent."""
    register_plans()
    first = chat(signed_in, "làm sao viết hàm đảo chuỗi đệ quy?")
    chip = choices(first, "learn_intent")[0]
    chat(
        signed_in,
        "Hướng dẫn mình tự làm",
        conversation_id=first["conversation_id"],
        choice={"part_id": chip["id"], "value": "learn"},
    )
    assert used(recorder, "guided_solve")
    rows = lesson_rows(first["conversation_id"])
    assert [(r.kind, r.learn_intent) for r in rows] == [("solve", "learn")]


# [Antigravity 2026-11-28: enabled]
def test_practice_words_skip_the_question(signed_in: TestClient, recorder):
    """The practice words "tự luyện": no chip, straight to the plan."""
    register_plans()
    res = chat(signed_in, "bài tự luyện: làm sao viết hàm đảo chuỗi đệ quy?")
    assert not choices(res, "learn_intent")
    assert used(recorder, "guided_solve")


# [Antigravity 2026-11-28: enabled]
def test_graded_work_never_shows_the_reference_solution(signed_in: TestClient, recorder):
    """A graded project: no chip, and even "cho mình xem lời giải" twice reveals neither the
    reference solution nor the last hint before its turn (S09, S31)."""
    net = course(signed_in, "CSC10008", "Mạng máy tính")
    task(signed_in, net, "Project UDP chat module", hours=10 * 24, type_="assignment")
    files = [upload(signed_in, "week6.txt", SOCKET_LECTURE), upload(signed_in, "demo.py", DEMO_PY)]
    register_plans()
    first = chat(signed_in, "làm sao xây dựng module UDP cho project?", attached_file_ids=files)
    assert not choices(first, "learn_intent")
    conv = first["conversation_id"]
    later = [
        chat(signed_in, text, conversation_id=conv)
        for text in ("cho mình xem lời giải", "cho mình xem lời giải đầy đủ đi", "giải luôn đi")
    ]
    messages = signed_in.get(f"{API}/conversations/{conv}/messages").json()
    lesson = signed_in.get(f"{API}/chat/conversations/{conv}/lesson")
    assert lesson.status_code == 200
    assert lesson.json()["mode"] == "solve" and len(lesson.json()["subgoals"]) == 3
    assert_nothing_hidden(first, later, messages, lesson.json())
    rows = lesson_rows(conv)
    assert rows and rows[0].integrity == "graded"


# [Antigravity 2026-11-28: enabled]
def test_solve_tree_shows_subgoal_minutes(signed_in: TestClient, recorder):
    """The side tab shows the sub-goals with their minutes (lead, Q9)."""
    register_plans()
    first = chat(signed_in, "bài tự luyện: làm sao viết hàm đảo chuỗi đệ quy?")
    view = signed_in.get(f"{API}/chat/conversations/{first['conversation_id']}/lesson").json()
    assert [g["minutes"] for g in view["subgoals"]] == [15, 15, 15]
    assert view["minutes_total"] == 45
