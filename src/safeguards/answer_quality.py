"""Output check for chat answers against the chat protocol's pass table (CHT-01, CHT-10).

Pure code, no AI: every rule here is something a reviewer can count or see. The same table is
written for people (and appended to the prompts) in src/ai/prompts/chat_protocol.md; keep the
two in step. An answer passes when it meets every required rule of its explanation level.
"""

import re

from src.safeguards.policy import detect_language

# Words outside code blocks; Vietnamese counts each syllable, so limits are generous
LIMITS = {"beginner": (40, 260), "normal": (60, 380), "exam_ready": (30, 260)}

REQUIRED: dict[str, tuple[str, ...]] = {
    "beginner": ("example", "check_question"),
    "normal": ("structure", "check_question"),  # 2026-11-21: check understanding at normal too
    "exam_ready": ("key_points", "exam_tip"),
}

_CODE = re.compile(r"```.*?```", re.S)
_HTML = re.compile(r"</?(br|div|span|p|table|tr|td|th|b|i|ul|li|script|style)\b[^>]*>", re.I)
_CITATION = re.compile(r"\[[^\]\n]+,\s*(p|tr|trang)\.?\s*\d+\]", re.I)
_TRAILING_CITATIONS = re.compile(r"(\s*\[[^\]\n]+,\s*(p|tr|trang)\.?\s*\d+\])+\s*$", re.I)
_EXAMPLE = re.compile(r"(ví dụ|chẳng hạn|giả sử|for example|for instance|e\.g\.|imagine)", re.I)
_LIST = re.compile(r"^\s*([-*+]|\d+[.)])\s+\S", re.M)
_TABLE = re.compile(r"^\s*\|.+\|\s*$", re.M)
_EXAM_TIP = re.compile(
    r"(mẹo thi|mẹo làm bài|lưu ý khi thi|lỗi hay gặp|dễ nhầm|exam tip|common mistake|"
    r"watch out|remember for the exam)",
    re.I,
)


def word_count(text: str) -> int:
    """Words in the prose (code blocks do not count towards length)."""
    return len(_CODE.sub(" ", text).split())


REPEAT_LIMIT = 0.5  # an answer sharing more of its words with the last one is "the same again"


def word_overlap(a: str, b: str) -> float:
    """Shared distinct words / distinct words of the smaller text: 0 = nothing shared, 1 = same."""
    wa, wb = set(re.findall(r"\w+", a.lower())), set(re.findall(r"\w+", b.lower()))
    return len(wa & wb) / max(1, min(len(wa), len(wb)))


def _has_check_question(text: str) -> bool:
    """A question to the student near the end: one of the last three non-empty lines ends in '?'.

    A citation after the question ("... chưa? [notes.md, p. 1]") does not hide it.
    """
    prose = _CODE.sub(" ", text)
    lines = [
        _TRAILING_CITATIONS.sub("", line.strip()).rstrip("*_ ")
        for line in prose.splitlines()
        if line.strip()
    ]
    return any(line.endswith("?") for line in lines[-3:])


def _has_structure(text: str) -> bool:
    """At least two paragraphs, or a list, or a table, or a code block."""
    prose = text.strip()
    paragraphs = [p for p in re.split(r"\n\s*\n", prose) if p.strip()]
    has_block = bool(_LIST.search(prose) or _TABLE.search(prose)) or "```" in prose
    return len(paragraphs) >= 2 or has_block


def check_answer(text: str, level: str, lang: str, has_sources: bool) -> list[str]:
    """Names of the protocol rules this answer fails; [] means Pass (CHT-10).

    Always required: not_empty, no_html, language, length; citation when sources were given.
    Per level, see REQUIRED.
    """
    failed: list[str] = []
    if not text.strip():
        return ["not_empty"]
    if _HTML.search(_CODE.sub(" ", text)):
        failed.append("no_html")
    if detect_language(_CODE.sub(" ", text)) != lang:
        failed.append("language")
    low, high = LIMITS.get(level, LIMITS["normal"])
    if not low <= word_count(text) <= high:
        failed.append("length")
    if has_sources and not _CITATION.search(text):
        failed.append("citation")
    checks = {
        "example": lambda: bool(_EXAMPLE.search(text)) or "```" in text,
        "check_question": lambda: _has_check_question(text),
        "structure": lambda: _has_structure(text),
        "key_points": lambda: bool(_LIST.search(text) or _TABLE.search(text)),
        "exam_tip": lambda: bool(_EXAM_TIP.search(text)),
    }
    failed += [rule for rule in REQUIRED.get(level, ()) if not checks[rule]()]
    return failed


GUIDED_MAX_WORDS = 150  # CHT-14: one small step per turn


def check_guided(text: str, lang: str, has_sources: bool) -> list[str]:
    """Rules for a guided tutor turn (CHT-14, prompts/guided_tutor.md); [] means Pass.

    not_empty, no_html, language, length (at most GUIDED_MAX_WORDS), citation when sources were
    given, and check_question: the turn ends by asking the student something.
    """
    if not text.strip():
        return ["not_empty"]
    failed: list[str] = []
    if _HTML.search(_CODE.sub(" ", text)):
        failed.append("no_html")
    if detect_language(_CODE.sub(" ", text)) != lang:
        failed.append("language")
    if word_count(text) > GUIDED_MAX_WORDS:
        failed.append("length")
    if has_sources and not _CITATION.search(text):
        failed.append("citation")
    if not _has_check_question(text):
        failed.append("check_question")
    return failed
