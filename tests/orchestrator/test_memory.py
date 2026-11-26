"""Short conversation memory, the conversation's language and moods (CHT-01, CHT-14, IDEA-004)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai.llm import LLMClient
from src.ai.stub import StubClient
from src.db import SessionLocal
from src.models.schemas import Route, RouteDecision
from src.models.tables import ConversationRow, MessageRow, UserRow
from src.orchestrator.handlers import compose_answer
from src.orchestrator.memory import (
    RECENT_MESSAGES,
    conversation_language,
    fit_budget,
    history_block,
    recent_messages,
)
from src.orchestrator.next_steps import teacher_replies
from src.orchestrator.pipeline import route_request
from src.orchestrator.rules import HARD_TOPIC_REASON, SUPPORT_REASON
from src.safeguards.wellbeing import detect_mood, detect_situation

API = "/api/v1"
VI_HISTORY = [("user", "bài c++ pointer khó hiểu quá"), ("assistant", "Mình giảng lại nhé?")]


@pytest.mark.parametrize(
    "text,history,default,lang",
    [
        ("c++ pointer", VI_HISTORY, "en", "vi"),  # short: keeps the chat's language
        ("if n == 1: return 1", VI_HISTORY, "en", "vi"),  # code only
        ("c++ pointer", [], "vi", "vi"),  # no history: the interface language
        ("c++ pointer", [], "en", "en"),
        ("Can you explain how pointers work in C++?", VI_HISTORY, "vi", "en"),  # a real sentence
        ("con trỏ là gì", [], "en", "vi"),
    ],
)
def test_conversation_language(text: str, history: list, default: str, lang: str) -> None:
    assert conversation_language(text, history, default) == lang


@pytest.mark.parametrize(
    "text,mood,situation",
    [
        ("nay mình hơi buồn", "stressed", "unclear"),
        ("I feel so down today", "stressed", "unclear"),
        ("buồn ngủ quá, giải thích đệ quy", None, "unclear"),  # sleepy, not sad
        ("bài c++ pointer khó hiểu quá nên mình nản", "stressed", "hard_topic"),
        ("I'm confused about recursion and stressed", "stressed", "hard_topic"),
    ],
)
def test_moods_and_situations(text: str, mood: str | None, situation: str) -> None:
    assert detect_mood(text) == mood
    assert detect_situation(text) == situation


def test_hard_topic_goes_to_the_teacher_but_a_vague_one_to_the_supporter() -> None:
    llm = StubClient()
    hard = route_request("bài c++ pointer khó hiểu quá nên mình nản", None, llm)
    assert (hard.route.value, hard.reason) == ("explain", HARD_TOPIC_REASON)
    vague = route_request("mình không hiểu gì hết, nản quá", None, llm)  # no topic, no history
    assert (vague.route.value, vague.reason) == ("general", SUPPORT_REASON)
    followed = route_request("mình không hiểu gì hết, nản quá", None, llm, history=VI_HISTORY)
    assert followed.route.value == "explain"


def test_the_router_sees_the_recent_conversation() -> None:
    seen: list[str] = []

    def decide(system: str, user: str) -> RouteDecision:
        seen.append(user)
        return RouteDecision(route="explain", confidence=0.9, decided_by="llm", reason="follow-up")

    StubClient.register(RouteDecision, decide)
    route_request("bạn giảng cho mình đc chứ", None, StubClient(), history=VI_HISTORY)
    assert seen[0] == f"{history_block(VI_HISTORY)}\n<message>bạn giảng cho mình đc chứ</message>"
    route_request("giảng lại đệ quy", None, StubClient())
    assert seen[1] == "giảng lại đệ quy"  # no history: the plain message, as before


def test_follow_up_buttons_take_the_earlier_topic() -> None:
    history = [("user", "c++ pointer"), ("assistant", "A pointer stores an address.")]
    assert teacher_replies("bạn giảng cho mình đc chứ", "vi", history)[0] == (
        "Ví dụ thực tế về c++ pointer"
    )
    assert teacher_replies("bạn giảng cho mình đc chứ", "vi") == []


def test_the_answer_uses_the_conversation_and_its_language(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []

    def answer(self, system: str, user: str, json_mode: bool) -> str:
        sent.append(user)
        return "Con trỏ lưu địa chỉ của một biến khác. Bạn đoán *p bằng mấy?"

    monkeypatch.setattr(StubClient, "_raw_text", answer)
    StubClient.register(
        RouteDecision,
        lambda s, u: RouteDecision(route="explain", confidence=0.9, decided_by="llm", reason="x"),
    )
    first = signed_in.post(f"{API}/chat", json={"text": "con trỏ trong c++ là gì"}).json()
    second = signed_in.post(
        f"{API}/chat", json={"text": "c++ pointer", "conversation_id": first["conversation_id"]}
    ).json()
    assert '<turn role="student">con trỏ trong c++ là gì</turn>' in sent[-1]
    assert "Reply in language: vi" in sent[-1]  # "c++ pointer" alone would have been English
    assert "not from your files" not in second["text"]  # no English text in a Vietnamese chat


class Scripted(LLMClient):
    name = "scripted"

    def __init__(self, answers: list[str]) -> None:
        super().__init__()
        self.answers = answers
        self.users: list[str] = []

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        self.users.append(user)
        return self.answers.pop(0)


SAME = (
    "Con trỏ là biến lưu địa chỉ của biến khác. Ví dụ: int *p = &x; thì *p là giá trị của x. "
    "Dùng & để lấy địa chỉ và * để lấy giá trị.\n\nBạn đã hiểu cách dùng & và * chưa?"
)
OTHER = (
    "Mình giải thích theo cách khác nhé. Hãy tưởng tượng mỗi biến là một căn nhà, còn con trỏ là "
    "tờ giấy ghi số nhà. Ví dụ: tờ giấy ghi số 12, đi tới nhà số 12 là thấy đồ bên trong.\n\n"
    "Bạn thử nói xem tờ giấy và căn nhà ứng với & hay *?"
)


def test_the_same_explanation_again_is_rewritten() -> None:
    history = [("user", "con trỏ là gì"), ("assistant", SAME)]
    llm = Scripted([SAME, OTHER])
    text, checks = compose_answer(
        llm, "bạn giảng cho mình đc chứ", "beginner", "vi", [], history=history
    )
    assert text == OTHER and "protocol" in checks
    assert "you already explained this topic" in llm.users[0]  # told before the first try
    assert "no_repeat" in llm.users[1]


def test_a_new_topic_is_not_flagged_as_asking_again() -> None:
    history = [("user", "con trỏ là gì"), ("assistant", SAME)]
    llm = Scripted([OTHER])
    compose_answer(llm, "đệ quy là gì", "beginner", "vi", [], history=history)
    assert "you already explained this topic" not in llm.users[0]


def test_history_drops_the_not_from_files_label(signed_in: TestClient) -> None:
    from src.db import SessionLocal
    from src.models.tables import ConversationRow, MessageRow
    from src.orchestrator.memory import recent_messages
    from src.orchestrator.messages import msg

    with SessionLocal() as db:
        conv = ConversationRow(user_id=1, title="t")
        db.add(conv)
        db.flush()
        db.add(MessageRow(conversation_id=conv.id, role="user", text="con trỏ là gì"))
        db.add(
            MessageRow(
                conversation_id=conv.id,
                role="assistant",
                text=f"{msg('not_from_files', 'vi')}\n\nCon trỏ lưu địa chỉ.",
            )
        )
        db.flush()
        history = recent_messages(db, conv.id, "giảng lại đi", 4)
    assert history == [("user", "con trỏ là gì"), ("assistant", "Con trỏ lưu địa chỉ.")]


def test_fit_budget_keeps_the_newest_turns() -> None:
    """CHT-01: a long chat keeps its latest turns within the character budget."""
    history = [("user", f"q{i} " + "x" * 300) for i in range(20)]
    kept = fit_budget(history, max_chars=800, budget=1000)
    assert [t[:3] for _, t in kept] == ["q17", "q18", "q19"]  # 3 x 304 chars fit, 4 would not
    assert fit_budget([("user", "y" * 5000)], 800, 100) == [("user", "y" * 800)]  # newest kept


def test_memory_reaches_beyond_four_messages(signed_in: TestClient) -> None:
    """The fifth message back is still read (it was dropped when memory was 4 messages)."""
    with SessionLocal() as db:
        user_id = db.scalar(select(UserRow.id))
        conv = ConversationRow(user_id=user_id, title="t")
        db.add(conv)
        db.flush()
        texts = ["đệ quy là gì", "Đệ quy là hàm gọi lại chính nó.", "ví dụ", "giai thừa", "tiếp"]
        for i, text in enumerate(texts):
            db.add(
                MessageRow(
                    conversation_id=conv.id, role="assistant" if i % 2 else "user", text=text
                )
            )
        db.commit()
        history = recent_messages(db, conv.id, "giảng lại đi", RECENT_MESSAGES)
    assert history[0] == ("user", "đệ quy là gì")


def test_the_router_sees_only_the_last_turns() -> None:
    seen: list[str] = []

    def decide(system: str, user: str) -> RouteDecision:
        seen.append(user)
        return RouteDecision(route=Route.explain, confidence=0.9, decided_by="llm")

    StubClient.register(RouteDecision, decide)
    history = [("user", f"câu {i}") for i in range(10)]
    route_request("giảng tiếp đi bạn", None, StubClient(), history=history)
    assert "câu 5" not in seen[0] and "câu 9" in seen[0]


QUIZ = "Câu 1: int a[] = {2,4,6,8,10}; a[3] bằng bao nhiêu?\nA. 6\nB. 4\nC. 8\nD. 10"
GRADED = "Đúng rồi, C là đáp án đúng: chỉ số bắt đầu từ 0 nên a[3] = 8.\n\nCâu 2: ...\nA. 1\nB. 2"


def test_an_answer_to_the_quiz_is_graded_not_re_explained() -> None:
    """Hà's TEST_AI 05: 'c' gets one graded reply, no 'explain another way' and no rewrite."""
    history = [("user", "kiểm tra mình 5 câu trắc nghiệm C++"), ("assistant", QUIZ)]
    llm = Scripted([GRADED])  # a second call would fail: the table retry is skipped
    text, _ = compose_answer(llm, "c", "beginner", "vi", [], history=history, grading=True)
    assert text == GRADED and len(llm.users) == 1
    assert "is their answer to your latest multiple-choice question" in llm.users[0]
    assert "you already explained this topic" not in llm.users[0]


def test_a_long_chat_keeps_the_students_first_message(signed_in: TestClient) -> None:
    """Hà's TEST_AI_2 2.4: five facts said in message 1 were gone by message 15."""
    from src.db import SessionLocal
    from src.models.tables import ConversationRow, MessageRow
    from src.orchestrator.memory import PINNED_PREFIX, history_block, recent_messages

    facts = "Mình là Hà, học C++, điểm giữa kỳ 7.5, mục tiêu 9, yếu Pointer."
    with SessionLocal() as db:
        conv = ConversationRow(user_id=1, title="t")
        db.add(conv)
        db.flush()
        db.add(MessageRow(conversation_id=conv.id, role="user", text=facts))
        for i in range(14):
            db.add(MessageRow(conversation_id=conv.id, role="assistant", text=f"Trả lời {i}"))
            db.add(MessageRow(conversation_id=conv.id, role="user", text=f"Câu hỏi C++ số {i}"))
        db.flush()
        history = recent_messages(db, conv.id, "nhắc lại 5 thông tin của mình", 12)
    assert history[0] == ("user", PINNED_PREFIX + facts) and len(history) == 13
    block = history_block(history, budget=200)  # a tight budget still keeps it
    assert facts in block and "Câu hỏi C++ số 13" in block


def test_a_short_chat_has_no_pinned_copy(signed_in: TestClient) -> None:
    from src.db import SessionLocal
    from src.models.tables import ConversationRow, MessageRow
    from src.orchestrator.memory import PINNED_PREFIX, recent_messages

    with SessionLocal() as db:
        conv = ConversationRow(user_id=1, title="t")
        db.add(conv)
        db.flush()
        db.add(MessageRow(conversation_id=conv.id, role="user", text="con trỏ là gì"))
        db.add(MessageRow(conversation_id=conv.id, role="assistant", text="Con trỏ lưu địa chỉ."))
        db.flush()
        history = recent_messages(db, conv.id, "giảng lại đi", 12)
    assert not any(text.startswith(PINNED_PREFIX) for _, text in history)


FACTS = "Mình là Hà, học C++, điểm giữa kỳ 7.5, mục tiêu 9, yếu Pointer."


def test_the_first_message_is_kept_when_the_current_one_is_stored(signed_in: TestClient) -> None:
    """2026-11-26 review: when the message being answered is already stored (recent_messages drops
    it), the pinned first message was lost."""
    from src.orchestrator.memory import PINNED_PREFIX

    current = "nhắc lại 5 thông tin của mình"
    with SessionLocal() as db:
        conv = ConversationRow(user_id=1, title="t")
        db.add(conv)
        db.flush()
        db.add(MessageRow(conversation_id=conv.id, role="user", text=FACTS))
        for i in range(14):
            db.add(MessageRow(conversation_id=conv.id, role="assistant", text=f"Trả lời {i}"))
            db.add(MessageRow(conversation_id=conv.id, role="user", text=f"Câu hỏi C++ số {i}"))
        db.add(MessageRow(conversation_id=conv.id, role="user", text=current))
        db.flush()
        history = recent_messages(db, conv.id, current, 12)
    assert history[0] == ("user", PINNED_PREFIX + FACTS) and len(history) == 13


def test_a_full_window_that_holds_the_first_message_has_no_copy(signed_in: TestClient) -> None:
    from src.orchestrator.memory import PINNED_PREFIX

    current = "giảng lại đi"
    with SessionLocal() as db:
        conv = ConversationRow(user_id=1, title="t")
        db.add(conv)
        db.flush()
        for i in range(6):  # exactly 12 messages before the current one
            db.add(MessageRow(conversation_id=conv.id, role="user", text=f"Câu {i}"))
            db.add(MessageRow(conversation_id=conv.id, role="assistant", text=f"Đáp {i}"))
        db.add(MessageRow(conversation_id=conv.id, role="user", text=current))
        db.flush()
        history = recent_messages(db, conv.id, current, 12)
    assert len(history) == 12 and not any(t.startswith(PINNED_PREFIX) for _, t in history)


def test_the_first_message_reaches_the_prompt_of_a_long_chat(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End to end through POST /chat (the unit tests above call recent_messages directly): message
    1 is still in the answer prompt once the chat is longer than RECENT_MESSAGES."""
    prompts: list[str] = []

    def answer(self, system: str, user: str, json_mode: bool) -> str:
        prompts.append(user)
        return "Được."

    monkeypatch.setattr(StubClient, "_raw_text", answer)
    conv = signed_in.post(f"{API}/chat", json={"text": FACTS}).json()["conversation_id"]
    for i in range(RECENT_MESSAGES // 2 + 1):
        body = {"text": f"Giải thích vòng lặp số {i} là gì?", "conversation_id": conv}
        assert signed_in.post(f"{API}/chat", json=body).status_code == 200
    prompts.clear()
    body = {"text": "Giải thích lại giúp mình con trỏ là gì?", "conversation_id": conv}
    assert signed_in.post(f"{API}/chat", json=body).status_code == 200
    assert prompts and FACTS in prompts[-1]
