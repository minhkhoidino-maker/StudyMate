"""Short conversation memory and the conversation's language (CHT-01, CHT-14).

Normal chat reads the last RECENT_MESSAGES messages (cut to RECENT_CHARS each) so "giảng cho
mình đi" after a question about pointers means pointers. Guided tutor mode reads more
(GUIDED_MESSAGES). Private chats (SET-05) store no texts, so they have no memory. The texts are
sent to the model as data inside tags, never as instructions.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.tables import MessageRow
from src.orchestrator.messages import msg
from src.safeguards.policy import detect_language

RECENT_MESSAGES = 4
RECENT_CHARS = 600  # enough of the last answer to see what was already explained
GUIDED_MESSAGES = 6
GUIDED_CHARS = 1500
ENGLISH_MIN_WORDS = 5  # fewer plain words without Vietnamese letters: keep the chat's language
_PLAIN_WORD = re.compile(r"(?<![\w.:/\\])[A-Za-z]{2,}(?![\w(])")

History = list[tuple[str, str]]  # (role, text), oldest first; role is "user" or "assistant"


def _without_label(text: str) -> str:
    """Drop the "not from your files" label an answer starts with: it is not content."""
    for lang in ("vi", "en"):
        label = msg("not_from_files", lang)
        if text.startswith(label):
            return text[len(label) :].lstrip()
    return text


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
    return [(r.role, _without_label(r.text)) for r in reversed(rows[:limit])]


def history_block(
    history: History, tag: str = "recent_conversation", max_chars: int = RECENT_CHARS
) -> str:
    """The history as tagged data for a prompt, each message cut to max_chars; '' when none."""
    if not history:
        return ""
    turns = "\n".join(
        f'<turn role="{"student" if role == "user" else "assistant"}">{text[:max_chars]}</turn>'
        for role, text in history
    )
    return f"<{tag}>\n{turns}\n</{tag}>"


def conversation_language(text: str, history: History, default: str) -> str:
    """Reply language: Vietnamese letters mean vi; a real English sentence means en; a short or
    code-only message ("c++ pointer", "if n == 1: return 1") keeps the language of the student's
    earlier messages, else the interface language (SET-03)."""
    if detect_language(text) == "vi":
        return "vi"
    if len(_PLAIN_WORD.findall(text)) >= ENGLISH_MIN_WORDS:
        return "en"
    earlier = " ".join(t for role, t in history if role == "user")
    if earlier.strip():
        return detect_language(earlier)
    return default if default in ("vi", "en") else "en"


def last_answer(history: History) -> str:
    """The assistant's latest answer in full, or ''."""
    return next((t for role, t in reversed(history) if role == "assistant"), "")


def last_student_texts(history: History) -> list[str]:
    """The student's earlier messages, newest first."""
    return [t for role, t in reversed(history) if role == "user"]
