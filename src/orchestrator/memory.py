"""Short conversation memory and the conversation's language (CHT-01, CHT-14).

Normal chat reads up to RECENT_MESSAGES messages so "giảng cho mình đi" after a question about
pointers means pointers; guided tutor mode reads up to GUIDED_MESSAGES. Each message is cut to a
few hundred characters and the whole block keeps to a character budget: the newest turns are
kept and the oldest dropped first, so a long chat does not blow the free tokens-per-minute
limits (Groq: 8000/min). When the chat is longer than that, the student's first message is
kept too (PINNED_PREFIX): it is where students say who they are and what they need ("mình là
Hà, học C++, giữa kỳ 7.5, mục tiêu 9"). The router only sees the last ROUTER_MESSAGES.
Private chats (SET-05) store no texts, so they have no memory. The texts are sent to the model
as data inside tags, never as instructions.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.tables import MessageRow
from src.orchestrator.messages import msg
from src.safeguards.policy import detect_language

RECENT_MESSAGES = 12  # about six questions and answers
RECENT_CHARS = 800  # enough of each answer to see what was already explained
RECENT_BUDGET = 4000  # characters for the whole block, roughly 1000-1600 tokens
GUIDED_MESSAGES = 16  # a step-by-step lesson needs the steps already taken
GUIDED_CHARS = 1500
GUIDED_BUDGET = 9000
ROUTER_MESSAGES = 4  # what the last message refers to; routing needs no more
ENGLISH_MIN_WORDS = 5  # fewer plain words without Vietnamese letters: keep the chat's language
_PLAIN_WORD = re.compile(r"(?<![\w.:/\\])[A-Za-z]{2,}(?![\w(])")

# Distinctive English function words (none is also a common unaccented Vietnamese word): one of
# them in a short message says it is English (E2E-02: "I want to kill myself", "What should I
# study now?" were answered in Vietnamese).
_ENGLISH_WORDS = frozenset(
    "i i'm im i'll i've you your the what whats how why when where who which should would could "
    "can will want need my myself please help explain tell show give is are was were be been "
    "have has had does did this that these those it its not and or but for with about from "
    "now today tomorrow next study learn teach hello hi thanks thank yes hate feel tired "
    "stressed exam test homework".split()
)
_WORD = re.compile(r"[A-Za-z']+")

History = list[tuple[str, str]]  # (role, text), oldest first; role is "user" or "assistant"
PINNED_PREFIX = "(the student's first message in this chat) "
MAIN_ROLE = "main"  # v1.22 (CHT-19): a side chat's read-only view of its main conversation
MAIN_MESSAGES = 12
MAIN_CHARS = 400
MAIN_BUDGET = 3000


def _without_label(text: str) -> str:
    """Drop the "not from your files" / "from the web" label an answer starts with: it is not
    content."""
    for key in ("not_from_files", "from_web"):
        for lang in ("vi", "en"):
            label = msg(key, lang)
            if text.startswith(label):
                return text[len(label) :].lstrip()
    return text


# A short "yes" that accepts what the tutor just offered ("Bạn muốn mình gợi ý … không?" -> "có")
_SHORT_YES = re.compile(
    r"^\s*(có|co|ừ|ừm|uh|ok|oke|okay|được|đc|dc|vâng|dạ|muốn|yes|yeah|yep|sure|please)"
    r"(\s+(chứ|nha|nhé|nhe|luôn|đi|ạ|ah|please|thanks))*\s*[.!]*\s*$",
    re.IGNORECASE,
)


def accepted_offer(text: str, history: History) -> str | None:
    """The tutor's last question when the student's whole message only says yes to it, else
    None. Without it "có" reached the router alone and got "Bạn muốn làm gì?" (2026-11-29)."""
    if not history or not _SHORT_YES.match(text):
        return None
    last = next((t for role, t in reversed(history) if role == "assistant"), "")
    lines = [line.strip() for line in last.splitlines() if line.strip()]
    if not lines or not lines[-1].endswith("?"):
        return None
    return lines[-1][-300:]


def with_offer(text: str, offer: str, lang: str) -> str:
    """The student's "yes" with the question it answers, so routing and the answer see both."""
    said = text.strip().rstrip(".!")
    if lang == "vi":
        return f'{said} (trả lời câu hỏi: "{offer}")'
    return f'{said} (answering: "{offer}")'


def recent_messages(db: Session, conversation_id: int, current_text: str, limit: int) -> History:
    """The last `limit` messages before the current one, oldest first, in full (without the
    "not from your files" label). `history_block` cuts them when they go into a prompt."""
    rows = db.scalars(
        select(MessageRow)
        .where(MessageRow.conversation_id == conversation_id)
        .order_by(MessageRow.id.desc())
        .limit(limit + 1)
    ).all()
    if rows and rows[0].role == "user" and rows[0].text == current_text:
        rows = rows[1:]  # the message being answered, already added by the chat service
    kept = rows[:limit]
    history = [(r.role, _without_label(r.text)) for r in reversed(kept)]
    # A full window may have left older messages out: keep the student's first one (CHT-01). Not
    # `len(rows) > limit`: when the message being answered is already in the database (the case
    # handled just above), `rows` never holds more than `limit` and the first message was lost.
    # Today the chat service's session does not autoflush, so that case is rare (2026-11-26 review)
    if len(kept) == limit:
        first = db.scalar(
            select(MessageRow)
            .where(MessageRow.conversation_id == conversation_id, MessageRow.role == "user")
            .order_by(MessageRow.id)
            .limit(1)
        )
        if first is not None and first.id < kept[-1].id:
            history.insert(0, ("user", PINNED_PREFIX + first.text))
    return history


def main_chat_context(db: Session, user_id: int, main_id: int) -> History:
    """A side chat's context (CHT-19): the main conversation's last messages and, when it has an
    active lesson, the current unit and the terms learned so far, as one entry with role "main".
    Read-only data for the prompt; it never changes the main conversation. [] when empty."""
    from src.models.schemas import UnitPlan
    from src.models.tables import ConversationRow
    from src.orchestrator import teaching

    main = db.get(ConversationRow, main_id)
    if main is None or main.user_id != user_id:  # never another user's data (AGENTS.md 6.5)
        return []
    rows = db.scalars(
        select(MessageRow)
        .where(MessageRow.conversation_id == main_id)
        .order_by(MessageRow.id.desc())
        .limit(MAIN_MESSAGES)
    ).all()
    lines = [
        f'<turn role="{"student" if r.role == "user" else "assistant"}">'
        f"{_without_label(r.text)[:MAIN_CHARS]}</turn>"
        for r in reversed(rows)
    ]
    lesson = teaching.active_lesson(db, user_id, main_id)
    if lesson is not None and lesson.unit_plan:
        plan = UnitPlan.model_validate(lesson.unit_plan)
        unit = plan.units[min(max(lesson.current_unit, 1), len(plan.units)) - 1]
        learned = [
            t.term
            for u in plan.units[: lesson.current_unit]
            for step_index, step in enumerate(u.sub_units, start=1)
            if u is not unit or step_index <= lesson.current_sub_unit
            for t in step.terms
        ]
        lines.append(
            f'<lesson topic="{plan.topic}" current_unit="{unit.title}">'
            f"terms so far: {', '.join(dict.fromkeys(learned)) or '(none yet)'}</lesson>"
        )
    return [(MAIN_ROLE, "\n".join(lines)[:MAIN_BUDGET])] if lines else []


def fit_budget(history: History, max_chars: int, budget: int) -> History:
    """The newest messages, each cut to max_chars, whose total stays within budget characters;
    the newest one is always kept (CHT-01), and so is a pinned first message."""
    main = [h for h in history if h[0] == MAIN_ROLE]  # CHT-19: kept whole, already trimmed
    history = [h for h in history if h[0] != MAIN_ROLE]
    pinned: History = []
    if history and history[0][1].startswith(PINNED_PREFIX):
        pinned, history = [(history[0][0], history[0][1][:max_chars])], history[1:]
    kept: History = []
    used = sum(len(text) for _, text in pinned)
    for role, text in reversed(history):
        text = text[:max_chars]
        if kept and used + len(text) > budget:
            break
        kept.append((role, text))
        used += len(text)
    return main + pinned + list(reversed(kept))


def history_block(
    history: History,
    tag: str = "recent_conversation",
    max_chars: int = RECENT_CHARS,
    budget: int = RECENT_BUDGET,
) -> str:
    """The history as tagged data for a prompt, cut by fit_budget; '' when none (CHT-01)."""
    if not history:
        return ""
    fitted = fit_budget(history, max_chars, budget)
    main = "".join(f"<main_chat>\n{text}\n</main_chat>\n" for r, text in fitted if r == MAIN_ROLE)
    turns = "\n".join(
        f'<turn role="{"student" if role == "user" else "assistant"}">{text}</turn>'
        for role, text in fitted
        if role != MAIN_ROLE
    )
    return f"{main}<{tag}>\n{turns}\n</{tag}>" if turns else main.rstrip("\n")


def _without(text: str, ignore: tuple[str, ...]) -> str:
    """The text without the file's own phrases (lesson terms, step titles, file names)."""
    for phrase in sorted((p.strip() for p in ignore if p and p.strip()), key=len, reverse=True):
        text = re.sub(re.escape(phrase), " ", text, flags=re.IGNORECASE)
    return text


def _decided_language(text: str) -> str | None:
    """vi or en when one message settles it, else None (too short or code only)."""
    if detect_language(text) == "vi":
        return "vi"
    if len(_PLAIN_WORD.findall(text)) >= ENGLISH_MIN_WORDS:
        return "en"
    if any(w.lower() in _ENGLISH_WORDS for w in _WORD.findall(text)):
        return "en"  # short but plainly English (E2E-02)
    return None


def conversation_language(
    text: str, history: History, default: str, ignore: tuple[str, ...] = ()
) -> str:
    """Reply language: Vietnamese letters mean vi; a real English sentence means en; a short or
    code-only message ("c++ pointer", "if n == 1: return 1") keeps the language of the student's
    latest earlier message that settles it, else the interface language (SET-03).

    `ignore`: the file's own phrases (CHT-14, 2026-11-28 trace): "Go to: bàn tay vô hình" in an
    English lesson on a Vietnamese file names a step; it does not switch the lesson's language."""
    decided = _decided_language(_without(text, ignore))
    if decided is not None:
        return decided
    for role, earlier in reversed(history):
        if role == "user":
            decided = _decided_language(_without(earlier, ignore))
            if decided is not None:
                return decided
    return default if default in ("vi", "en") else "en"


def last_answer(history: History) -> str:
    """The assistant's latest answer in full, or ''."""
    return next((t for role, t in reversed(history) if role == "assistant"), "")


def last_student_texts(history: History) -> list[str]:
    """The student's earlier messages, newest first."""
    return [t for role, t in reversed(history) if role == "user"]
