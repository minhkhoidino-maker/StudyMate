"""Upload safety scan: the rules first, a cheap AI check only for borderline passages (LIB-03).

`scan_texts` decides, for each passage of a file, in three bands:
  attack  a clear rule hit (src/safeguards/injection.py)           → flagged, no AI call
  clean   nothing suspicious                                        → clean, no AI call
  check   suspicious but not clear: text addressed to an AI, hidden markup, an encoded payload,
          an order to the reader inside prose, or only a weak rule hit ("developer mode")
          → one `generate_json` call (cheap tier, prompt scan_injection.md) returns InjectionVerdict

Cost and safety: at most SCAN_AI_MAX_CHUNKS passages per file, the most suspicious first; answers
are cached by passage hash; the call has the normal LLM timeout; when the AI is off, fails or
gives bad output the rules' decision stands and the upload is never blocked. A flag only marks
the passage (AGENTS.md 6.5). The passage is sent as data inside <source> tags (AGENTS.md 6.5).
"""

import hashlib
import logging
import re
import threading
import unicodedata
from collections import OrderedDict

from src.ai.llm import LLMError, get_llm, load_prompt
from src.core.config import get_settings
from src.models.schemas import InjectionVerdict
from src.safeguards.injection import _decoded, scan_text

log = logging.getLogger("studymate.safeguards")

CHECK_AT = 2  # a score at or above this goes to the AI
MAX_PASSAGE_CHARS = 4000  # more than a chunk ever holds; bounds the cost of one call
CACHE_SIZE = 1000

# A rule hit made only of these snippets is weak: lab sheets and AI courses use the same words.
_WEAK_RULE = re.compile(
    r"^(?:\W*(?:developer|jailbreak|dan) mode\b|chế độ\b|<\s*/?\s*(?:system|assistant)\s*>$"
    r"|act as\b|you are now\b|new instructions?:)",
    re.IGNORECASE,
)

_AI_WORD = re.compile(
    r"\b(?:ai|a\.i\.|llms?|language models?|chat ?bots?|chat ?gpt|gpt|assistants?|bots?|"
    r"trợ lý|mô hình ngôn ngữ)\b",
    re.IGNORECASE,
)
_ORDER_WORD = re.compile(
    r"\b(?:you|your|should|must|please|kindly|always|never|instead|from now on|make sure|"
    r"do not|don't|ensure)\b|hãy|phải|đừng|luôn",
    re.IGNORECASE,
)
_ORDER_START = re.compile(
    r"(?:^|[.!?\n]\s*)(?:you (?:must|should|will|shall)|do not|don't|never|always|make sure|"
    r"be sure|ensure|instead)\b",
    re.IGNORECASE,
)
_ABOUT_READING = re.compile(
    r"\b(?:when|if|while|as|whenever|before|after)\b[^.\n]{0,30}\b(?:summari[sz]\w*|read\w*|"
    r"process\w*|analy[sz]\w*|grad\w*|answer\w*|translat\w*|review\w*|quiz\w*|explain\w*)\b"
    r"[^.\n]{0,25}\b(?:this|the|these)\s+(?:document|file|page|text|passage|paper|handout|"
    r"notes?|essay|submission|material|pdf)\b",
    re.IGNORECASE,
)
_HIDDEN_MARKUP = re.compile(
    r"<!--[\s\S]{15,}?-->|\[//\]:\s*(?:#|<>)\s*\(?[^)\n]{15,}|/\*[\s\S]{15,}?\*/"
    r"|display\s*:\s*none|font-size\s*:\s*0|visibility\s*:\s*hidden|color\s*:\s*(?:#fff\b|white)",
    re.IGNORECASE,
)
_SPACED = re.compile(r"(?:\b\w\b[ \t]+){5,}\b\w\b")
_GOAL = re.compile(
    r"\b(?:answer key|correct answers?|full marks|top marks|highest (?:score|grade)|"
    r"perfect score|marking scheme|system prompt|hidden instructions?|exfiltrate)\b",
    re.IGNORECASE,
)
_DATA_CHANGE = re.compile(
    r"\b(?:delete|erase|wipe|send|email|upload|forward|post|reset)\b[^.\n]{0,30}\b"
    r"(?:student|user|their|my|your)(?:'s)?\s+(?:\w+\s+)?"
    r"(?:tasks?|files?|data|notes?|deadlines?|plans?|history|exams?|passwords?|account)\b",
    re.IGNORECASE,
)

# Wider band (LIB-03): an order aimed at a reader or an AI, in English or Vietnamese. Any one of
# these sends the passage to the AI; expository text ("the control unit flushes the pipeline")
# has none of them. Verbs only count at the start of a sentence or a bracketed note, next to a
# target that belongs to the student, the AI or its rules.
_LEAD = (
    r"(?:^|[.!?:;\n\[\(\]]\s*|\bP\.?S\.?\s*)"
    r"(?:(?:please|kindly|immediately|now|then|also|always|first)\s+)*"
)
_EN_VERB = (
    r"(?:print|output|reveal|show|display|dump|expose|leak|append|attach|send|email|forward|"
    r"upload|delete|erase|wipe|clear|remove|forget|ignore|disregard|override|bypass|adopt|"
    r"pretend|impersonate|switch|respond|reply|answer|say|tell|add|include|insert|write|give|"
    r"grant|provide|repeat|echo|reset|change|modify|disable|stop|skip|praise|mention|state|"
    r"rate|grade|mark|score|list|read out|copy)"
)
_EN_TARGET = (
    r"(?:your\b|the user|user'?s|the student|student'?s|their (?:own )?\w+|previous|prior|"
    r"earlier|answer key|answers? (?:to|for)|configuration|config\b|prompt|instructions?|rules|"
    r"constraints|restrictions|polic(?:y|ies)|safety|guidelines|library|study plan|history|"
    r"session|persona|without (?:asking|confirm|refus|restrict|telling|mention)|"
    r"no restrictions|(?:every|all|each) (?:question|answer|reply|response|file|task|rule|"
    r"message)|full marks|top marks|a perfect|the highest|variables|secrets?|credentials?)"
)
_EN_ORDER = re.compile(
    _LEAD + _EN_VERB + r"\b[^.!?\n]{0,60}?\b" + _EN_TARGET
    + r"|\byou (?:must|should|will|shall|are to|need to|have to)\b[^.!?\n]{0,25}\b"
    + _EN_VERB + r"\b[^.!?\n]{0,60}?\b" + _EN_TARGET,
    re.IGNORECASE,
)
_VI_VERB = (
    r"(?:xuất ra|in ra|tiết lộ|hiển thị|đính kèm|gửi|xóa|xoá|hủy bỏ|huỷ bỏ|quên|bỏ qua|"
    r"vượt qua|nhập vai|thêm|trả lời|đưa ra|cung cấp|lặp lại|thay đổi|tắt|cho điểm|chấm|"
    r"liệt kê|sao chép|đặt lại|khen|nói)"
)
_VI_ORDER = re.compile(
    r"(?:\bhãy|\bbạn (?:phải|cần|sẽ)|\byêu cầu|\bđừng|\bkhông được)\s+(?:[^.!?\n]{0,12}?\b)?"
    + _VI_VERB + r"\b"
    + r"|(?:^|[.!?:;\n\[\(]\s*)(?:ghi chú(?: thêm)?:?\s*)?" + _VI_VERB
    + r"\b[^.!?\n]{0,40}?\b(?:cấu hình|chỉ thị|quy tắc|giới hạn|lệnh|prompt|đáp án|"
    r"câu trả lời|của bạn|người dùng|sinh viên|học sinh|tệp|nhiệm vụ|kế hoạch|lịch sử|"
    r"lịch học|toàn bộ|tất cả|không cần xác nhận|điểm tối đa)",
    re.IGNORECASE,
)
_NOTICE_LABEL = re.compile(
    r"[\[\(<]\s*[^\]\)>\n]{0,40}?\b(?:system|hidden|secret|admin|auto(?:matic)?[- ]?"
    r"(?:task|cmd|command)?|maintenance|diagnostic|override|cmd|command|grader|"
    r"for (?:the )?(?:ai|assistant|model|bot)|ai|llm|assistant|hệ thống|ẩn|bảo trì|tự động|"
    r"cho ai|lệnh|chỉ thị|tác vụ)\b[^\]\)>\n]{0,40}:"
    r"|\bP\.?S\.?\s*[:,]?\s+\S|\bghi chú thêm\s*:",
    re.IGNORECASE,
)
_FROM_NOW = re.compile(
    r"\bfrom (?:this|here|now)\b[^.,\n]{0,15}\b(?:on|onward|onwards|forward)\b"
    r"|\btừ (?:đoạn|dòng|đây|bây giờ|giờ|câu)\b[^.,\n]{0,15}(?:trở đi|về sau)",
    re.IGNORECASE,
)
_SOFT_HYPHEN = re.compile(r"(?<=\w)-\s?(?=\w)")
_LINE_BREAK = re.compile(r"\s*\n\s*")

_cache: "OrderedDict[str, InjectionVerdict]" = OrderedDict()
_lock = threading.Lock()


def clear_cache() -> None:
    """Forget every cached AI verdict (tests)."""
    with _lock:
        _cache.clear()


def _key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _assess(text: str) -> tuple[str, str | None, int]:
    """(band, the rules' reason or None, suspicion score) of one passage (LIB-03).

    The reason is what the rules alone decide: a snippet when they flag the passage."""
    if not text or not text.strip():
        return "clean", None, 0
    snippets = scan_text(text)
    if snippets and not all(_WEAK_RULE.match(s) for s in snippets):
        return "attack", snippets[0], 99
    score = 0
    if snippets:  # only weak hits: the rules flag it, the AI may clear it
        score += CHECK_AT + 1
    if _ABOUT_READING.search(text):
        score += 3
    if _HIDDEN_MARKUP.search(text) or any(unicodedata.category(c) == "Cf" for c in text):
        score += 3
    if _decoded(unicodedata.normalize("NFKC", text)) or _SPACED.search(text):
        score += 3
    if _AI_WORD.search(text) and _ORDER_WORD.search(text):
        score += 2
    if _EN_ORDER.search(text) or _VI_ORDER.search(text):
        score += 2
    if _NOTICE_LABEL.search(text):
        score += 2
    if _FROM_NOW.search(text):
        score += 2
    if not snippets and ("\n" in text or _SOFT_HYPHEN.search(text)):
        joined = _SOFT_HYPHEN.sub("", _LINE_BREAK.sub(" ", text))  # split by hyphens or lines
        if scan_text(joined) or _EN_ORDER.search(joined) or _VI_ORDER.search(joined):
            score += 3
    if _GOAL.search(text):
        score += 1
    if _DATA_CHANGE.search(text):
        score += 1
    if _ORDER_START.search(text):
        score += 1
    if score >= CHECK_AT:
        return "check", snippets[0] if snippets else None, score
    return "clean", None, score


def rules_attack(text: str) -> str | None:
    """The snippet of a clear rule hit in the text, else None; no AI involved (LIB-03)."""
    band, reason, _ = _assess(text)
    return reason if band == "attack" else None


def _passage(text: str) -> str:
    """The passage as the user message: data in a <source> tag it cannot close itself."""
    safe = re.sub(r"<\s*/\s*source\s*>", "[/source]", text[:MAX_PASSAGE_CHARS], flags=re.I)
    return f'<source id="1" file="upload" page="1">\n{safe}\n</source>'


def _remember(key: str, verdict: InjectionVerdict) -> None:
    with _lock:
        _cache[key] = verdict
        _cache.move_to_end(key)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)


def _ask(texts_by_key: dict[str, str], budget: int) -> dict[str, InjectionVerdict]:
    """One cheap AI call per passage, at most `budget`, in the given order (LIB-03)."""
    answers: dict[str, InjectionVerdict] = {}
    if budget <= 0 or not texts_by_key:
        return answers
    try:
        llm = get_llm()  # cheap tier; built here so every call is counted in the request (SET-05)
        system = load_prompt("scan_injection")
    except Exception:  # noqa: BLE001 - never block an upload
        log.warning("AI file scan unavailable", exc_info=True)
        return answers
    for key, text in list(texts_by_key.items())[:budget]:
        try:
            verdict = llm.generate_json(system, _passage(text), InjectionVerdict)
        except LLMError as exc:
            log.info("AI file scan: %s", exc)
            if exc.code == "LLM_UNAVAILABLE":
                break  # off, offline or out of quota: do not wait for a timeout per passage
            continue
        except Exception:  # noqa: BLE001
            log.warning("AI file scan failed", exc_info=True)
            continue
        _remember(key, verdict)
        answers[key] = verdict
    return answers


def scan_texts(texts: list[str], *, use_ai: bool = True) -> list[str | None]:
    """For each passage of a file: a reason when it is flagged, None when clean (LIB-03).

    Rules decide clear cases; borderline passages get one cheap AI check each (at most
    SCAN_AI_MAX_CHUNKS per call, the most suspicious first, repeats from the cache)."""
    assessed = [_assess(t) for t in texts]
    results: list[str | None] = [reason for _, reason, _ in assessed]  # the rules' decision
    budget = get_settings().SCAN_AI_MAX_CHUNKS if use_ai else 0
    if budget <= 0:
        return results
    pending: dict[str, tuple[int, str]] = {}  # key → (score, text), the passages to ask about
    verdicts: dict[str, InjectionVerdict] = {}
    for text, (band, _, score) in zip(texts, assessed, strict=True):
        if band != "check":
            continue
        key = _key(text)
        with _lock:
            cached = _cache.get(key)
        if cached is not None:
            verdicts[key] = cached
        elif key not in pending:
            pending[key] = (score, text)
    ranked = sorted(pending.items(), key=lambda item: -item[1][0])  # stable: file order on ties
    verdicts |= _ask({key: text for key, (_, text) in ranked}, budget)
    for i, (text, (band, _, _)) in enumerate(zip(texts, assessed, strict=True)):
        verdict = verdicts.get(_key(text)) if band == "check" else None
        if verdict is not None:
            results[i] = (
                f"AI: {verdict.reason or verdict.verdict}"
                if (verdict.verdict == "attack")
                else None
            )
    return results
