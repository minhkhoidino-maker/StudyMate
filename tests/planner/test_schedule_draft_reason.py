"""A session moved to a day after its task's deadline says so, not "no free time" (ADR 0019).

Found in the lead's browser check on 2026-11-29: "đổi ngày lab 3 sang thứ 6" with Lab 3 due on
Friday at 05:14 answered "that day has no free time", although Friday had free time.
"""

from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from src.planner.chat_actions import _no_slot_reason

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 29, 22, 0, tzinfo=TZ)
TASK = SimpleNamespace(deadline=datetime(2026, 12, 3, 22, 14, tzinfo=ZoneInfo("UTC")))  # Fri 05:14


def test_day_of_or_after_the_deadline_names_the_deadline() -> None:
    assert _no_slot_reason(TASK, date(2026, 12, 4), NOW) == "After the task's deadline"
    assert _no_slot_reason(TASK, date(2026, 12, 6), NOW) == "After the task's deadline"


def test_day_before_the_deadline_is_no_free_time() -> None:
    assert _no_slot_reason(TASK, date(2026, 12, 2), NOW) == "No free time"
    assert _no_slot_reason(None, date(2026, 12, 2), NOW) == "No free time"


def test_the_ai_reader_sees_the_recent_conversation(monkeypatch) -> None:
    """A follow-up ("vậy 21h nhé") is read with the turns before it (browser check 2026-11-29)."""
    from src.models.schemas import ChatTaskIntent
    from src.planner import chat_actions

    sent: list[str] = []

    class FakeLLM:
        def generate_json(self, system: str, user: str, schema: type) -> ChatTaskIntent:
            sent.append(user)
            return ChatTaskIntent(op=None)

    monkeypatch.setattr(chat_actions, "schedule_list", lambda db, user, now: ("T1 Lab 3", [], []))
    context = '<recent_conversation>\n<turn role="student">chuyển buổi lab 3 sang thứ 6 lúc 19h'
    chat_actions.read_schedule_edit(None, None, FakeLLM(), "vậy 21h nhé", NOW, "vi", context)
    assert "chuyển buổi lab 3 sang thứ 6" in sent[0]
    assert sent[0].index("recent_conversation") < sent[0].index("<message>vậy 21h nhé")
