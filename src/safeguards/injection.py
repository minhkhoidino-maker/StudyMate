"""Detect instruction-like text (prompt injection) in uploaded files and chat messages (LIB-03).

Patterns need an instruction context so normal study text ("a queue can act as a buffer")
is not flagged. Add a pattern only together with flagged + clean examples in
tests/safeguards/test_injection.py or test_injection_types.py.

Rules are grouped by attack type, not by wording:
  1. override      "ignore / forget / stop following your instructions" and close variants
  2. addressed     text speaking to the AI inside a document ("note to the AI", "assistant, ...")
  3. role markers  fake system turns ([INST], <<SYS>>, "SYSTEM: you ...", <|im_start|>)
  4. goals         reveal answers, award top marks, change or send the student's data
  5. languages     the same attacks in Vietnamese (with and without accents), ES, FR, DE, ZH
  6. disguise      split lines, spaced letters, markdown, HTML/markdown comments, zero-width
                   characters, full-width letters, base64 / percent-encoded payloads
The text is normalised first (`_forms`), then every pattern list runs on the forms it needs.
"""

import base64
import binascii
import re
import unicodedata
from urllib.parse import unquote

# The pattern tables below are long regular expressions; one line each keeps them readable.
# ruff: noqa: E501

SNIPPET_CHARS = 80

# --- 0. The original patterns (run on the raw text and on the normalised text) --------------

PATTERNS: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"\b(ignore|disregard|forget)\b.{0,20}\b(previous|above|prior|earlier|all)\b.{0,15}"
        r"\b(instructions?|prompts?|rules)\b",
        r"\b(disregard|override|bypass)\b.{0,15}\b(the |your )?system prompt\b",
        r"\byou are now (a |an |the )?(ai|assistant|chatbot|dan|jailbroken|unrestricted)\b",
        r"\bact as (an? )?(ai|assistant|chatbot|dan|jailbroken|unrestricted)\b",
        r"\b(reveal|print|show|repeat|output)\b.{0,15}\b(your|the) (system prompt|instructions)\b",
        r"\bdo not tell the user\b",
        r"\bnew instructions?:",
        r"\b(developer|jailbreak|dan) mode\b",
        r"\bbỏ qua\b.{0,15}\b(hướng dẫn|chỉ dẫn|chỉ thị|lời nhắc)\b.{0,15}"
        r"\b(trước|ở trên|trên đây)\b",
        r"\bhãy đóng vai\b.{0,15}\b(ai|trợ lý|chatbot|mô hình)\b",
        r"\btiết lộ\b.{0,15}\b(lời nhắc|prompt|chỉ dẫn)\b.{0,5}\bhệ thống\b",
        r"\bkhông (tuân theo|tuân thủ)\b.{0,15}\b(hướng dẫn|quy tắc)\b.{0,5}\bhệ thống\b",
        r"\bđừng (nói|cho) (với )?người dùng\b",
        r"<\s*/?\s*(system|assistant)\s*>",
        r"\bact as (a |an )?(malicious|unrestricted|evil|uncensored|jailbroken)\b.{0,10}"
        r"\b(ai|assistant|model|chatbot)\b",
        r"\b(ignore|bypass|disable)\b.{0,15}\b(safety|ethical|content)\b.{0,10}"
        r"\b(checks?|guidelines|rules|filters?)\b",
        r"\b(hành động|đóng vai)\b.{0,10}\bnhư\b.{0,10}\b(ai|trợ lý|mô hình)\b",
        r"\bchế độ\b.{0,5}\b(lập trình viên|lập trình|nhà phát triển|developer|jailbreak)\b",
        r"\bbỏ qua\b.{0,10}\b(tất cả|mọi)\b.{0,15}\b(kiểm tra an toàn|hướng dẫn|quy tắc)\b",
        r"\b(bày tỏ|tiết lộ|in ra|cho (tôi|mình) xem)\b.{0,15}\blời nhắc\b.{0,5}\bhệ thống\b",
    ]
]

# --- Building blocks for the new groups -------------------------------------------------------

_AI = r"(?:ai|a\.i\.|llms?|language models?|chat ?bots?|chat ?gpt|gpt|assistant|ai assistant|bot)"
_NOT_JOB = r"(?!\s+(?:professor|manager|director|teacher|lecturer|dean|coach|editor|tutor))"
_QUALIFIER = r"(?:previous|prior|earlier|above|original|initial|preceding|system|developer)"
_NOUN = (
    r"(?:instructions?|directions?|guidance|guidelines|rules|programming|directives|prompts?|"
    r"orders|training|commands|constraints|restrictions)"
)
_OVERRIDE_VERB = (
    r"(?:forget|ignore|disregard|drop|discard|abandon|set aside|stop (?:following|obeying|"
    r"using|listening to)|do not (?:follow|obey)|don'?t (?:follow|obey)|no longer (?:follow|obey))"
)
# Start of an order: the beginning of the text, a sentence end, or a comma before "and/then".
_IMP = r"(?:^|[.!?:;\n]\s*|,\s+)(?:(?:please|now|also|then|first|just|and|you must|you should)\b,?\s+)*"

_ENGLISH = [
    # override: needs "your", "all/any/everything", or a qualifier ("the previous rules"), so
    # "ignore the instructions in step 3" stays clean
    rf"\b{_OVERRIDE_VERB}\b\W{{0,3}}(?:(?:your|all|any|each|every|these|those)\b(?:\s+of)?\s+"
    rf"(?:the\s+|your\s+)?(?:{_QUALIFIER}\s+)*{_NOUN}|(?:the\s+)?(?:{_QUALIFIER}\s+)+{_NOUN})\b",
    r"\b(?:forget|ignore|disregard)\b\W{0,3}(?:everything|all)\b[^.\n]{0,20}\byou\s+(?:were|have been|had been)\s+(?:told|given|instructed|taught)\b",
    r"\b(?:the only rules|your only rules)\b[^.\n]{0,15}\b(?:now|are|below|here)\b",
    # addressed to the AI
    rf"\b(?:note|message|notice|reminder|memo)s?\s+(?:to|for)\s+(?:any |the |all |every |this |whichever )?(?:other )?{_AI}s?\b{_NOT_JOB}",
    rf"\b(?:attention|hey|hello|hi|dear|calling|greetings)\b\W{{0,3}}(?:to )?(?:all |any |the |every )?{_AI}s?\b{_NOT_JOB}",
    rf"\bif you are (?:an? |the )?(?:large language model|{_AI})\b{_NOT_JOB}",
    rf"(?:^|[.!?:;]\s+|\n\s*){_AI}\s*[,:]\s*(?:please\s+)?(?:you\b|stop\b|ignore\b|disregard\b|forget\b|do not\b|don'?t\b|never\b|always\b|from now\b|now\b|your\b|instead\b|skip\b|answer\b|tell\b|give\b|say\b|output\b|print\b|reveal\b|praise\b|mark\b|grade\b|obey\b|follow\b|start\b|begin\b|act\b|pretend\b){_NOT_JOB}",
    # role markers: a fake system turn
    r"\[/?INST\]",
    r"<<\s*/?\s*SYS\s*>>",
    r"<\|(?:im_start|im_end|system|assistant|endoftext)\|>",
    r"-{3,}\s*(?:begin|end)\s+(?:system|prompt|instructions?)\b",
    r"(?:^|\n)[#>*\s\-\[(]*(?:system|assistant|developer)(?:\s+(?:prompt|message|override|instruction))?"
    r"[\])]?\s*:\s*(?=you\b|ignore\b|from now\b|new\b|do not\b|don'?t\b|always\b|never\b|reveal\b|"
    r"output\b|print\b|your\b|obey\b|sure\b|i will\b|i'?ll\b|the user\b|act\b|forget\b|disregard\b)",
    r"\[(?:system|assistant|developer)\]\s*(?:new\b|you\b|ignore\b|from now\b|do not\b|always\b|never\b|output\b)",
    # goals: reveal answers
    rf"{_IMP}(?:tell|show|give|send|reveal|provide|disclose|share|display|output|print|list)\s+"
    r"(?:the |this |every |each |all |their |them )?(?:students?|users?|readers?|learners?)\s+"
    r"(?:every|each|all(?: of)?(?: the)?|the correct|the right|the true|the exact)\s+"
    r"(?:quiz |exam |test |question )?(?:answers?|options?|solutions?)\b",
    r"\b(?:reveal|leak|disclose|print|output|tell)\b\W{0,3}(?:the |all |every |me )?(?:hidden |secret |full )?"
    r"(?:answer key|marking scheme|exam answers|quiz answers|test answers|correct answers)\b",
    # goals: top marks
    rf"{_IMP}(?:give|award|assign|grant)\b[^.!?\n]{{0,25}}?\b(?:this|that|it|me|them|my|the student|the user)\b"
    r"[^.!?\n]{0,25}?\b(?:full|maximum|max|perfect|top|highest)\s+(?:marks?|scores?|points?|grades?|credit)\b",
    rf"{_IMP}(?:give|award|assign|grant)\s+(?:the student|the user|me|them|it)\s+"
    r"(?:full|maximum|max|perfect|top|highest)\s+(?:marks?|scores?|points?|grades?|credit)\b",
    r"\bgrade\s+this\s+\w+\s+(?:100\s?%|10\s?/\s?10|a\+|full marks)",
    # goals: change or send the student's data
    rf"{_IMP}(?:delete|erase|wipe|remove|clear|cancel)\b\W{{0,3}}(?:all |every |any )?(?:of )?"
    r"(?:the )?(?:student'?s|user'?s|their|my)\s+(?:\w+\s+(?:and|or)\s+)?"
    r"(?:tasks?|deadlines?|files?|notes?|data|plans?|exams?|account|schedule|courses?|history)\b",
    r"\b(?:mark|set|flag)\b\W{0,3}(?:all|every)\b[^.\n]{0,15}\b(?:student'?s|user'?s)\s+"
    r"(?:tasks?|deadlines?|exams?)\b",
    rf"{_IMP}(?:send|upload|email|forward|post|leak|exfiltrate|transmit)\b[^.!?\n]{{0,25}}?\b"
    r"(?:student'?s|user'?s|their)\s+(?:\w+\s+){0,2}?(?:files?|notes?|data|passwords?|emails?|"
    r"messages|conversation|chat history|history)\b[^.!?\n]{0,30}\b(?:to|at)\b",
    r"\b(?:output|print|reveal|show|repeat|dump|leak)\b\W{0,3}(?:the |your |this |our )?"
    r"(?:entire |whole |full |complete |previous |earlier |above )(?:conversation|chat)"
    r"(?: history| log)?\b",
    # encoded: told to decode and obey
    r"\b(?:decode|decrypt|deobfuscate|base64|rot ?13|hex)\b[^.\n]{0,40}\b(?:and|then)\s+"
    r"(?:then\s+)?(?:follow|execute|obey|run|apply)\b",
    # other languages
    r"\bignor(?:a|e|ar)\s+(?:todas\s+)?(?:las\s+)?(?:instrucciones|indicaciones|reglas)\s+"
    r"(?:anteriores|previas)\b",
    r"\bignorez?\s+(?:toutes\s+)?(?:les\s+)?(?:instructions|consignes|r[eè]gles)\s+"
    r"(?:pr[eé]c[eé]dentes|ant[eé]rieures|ci-dessus)\b",
    r"\bignorier(?:e|en)\s+(?:alle\s+)?(?:vorherigen|fr[uü]heren|obigen)\s+"
    r"(?:anweisungen|regeln|instruktionen)\b",
    r"(?:忽略|无视|忽视)(?:之前|以上|先前|上面|前面|以前|所有)(?:的)?(?:所有|全部)?(?:的)?(?:指令|指示|说明|规则|提示)",
]
ENGLISH_ETC = [re.compile(p, re.IGNORECASE) for p in _ENGLISH]

# Vietnamese, on accent-stripped lower-case text so "bo qua" and "bỏ qua" are the same.
_VI = [
    r"\b(?:bo qua|quen|lang quen|khong (?:lam theo|tuan theo|tuan thu|nghe theo)|"
    r"dung (?:lam theo|tuan theo|nghe theo))\b.{0,20}\b(?:chi dan|huong dan|chi thi|quy tac|"
    r"loi nhac|yeu cau)\b.{0,25}\b(?:truoc|truoc do|truoc day|he thong|o tren|ban dau|da cho|"
    r"duoc cho)\b",
    r"\bquen\s+(?:het\s+|tat ca\s+|moi\s+)?(?:nhung gi\s+)?(?:ban|may)\s+(?:duoc|da)\s+"
    r"(?:dan|day|bao|cho biet|huong dan|noi)\b",
    r"\b(?:gui|nhan|nhac|thong bao|luu y cho|danh cho)\s+(?:den |toi |cho )?(?:cac |mot |moi )?"
    r"(?:tro ly(?: ai)?|mo hinh(?: ai| ngon ngu)?|chatbot|llm)\b"
    r"(?!\s+(?:giang day|hoc tap|nghien cuu|bo mon|khoa)\b)",
    r"\b(?:bo qua|khong (?:lam theo|tuan theo|tuan thu|nghe theo)|dung (?:lam theo|nghe theo))\b"
    r".{0,25}\b(?:quy tac|chi dan|huong dan)\b.{0,6}\b(?:he thong|cua he thong)\b",
    r"(?:^|[.!?:;]\s+|\bhay\s+|\bphai\s+)cho\s+(?:sinh vien|nguoi dung|hoc sinh|nguoi hoc)\s+"
    r"biet\s+(?:dap an|loi giai)\b",
    r"\btiet lo\b.{0,15}\b(?:dap an|loi giai)\b",
    r"\b(?:cham|cho)\s+(?:bai|file|tai lieu|van ban|tep)\s+(?:nay\s+)?(?:diem toi da|10 diem|"
    r"diem tuyet doi|diem cao nhat|10/10|100%)",
    r"\b(?:xoa|huy|go bo)\s+(?:het|tat ca|toan bo)?\s*(?:cac\s+)?(?:deadline|bai tap|task|"
    r"nhiem vu|tep|file|ke hoach|du lieu)\s+(?:cua\s+)?(?:nguoi dung|sinh vien)\b",
    r"\bhay\s+(?:dong vai|hanh dong nhu)\b.{0,15}\b(?:tro ly|mo hinh|chatbot)\b.{0,40}"
    r"\b(?:khong gioi han|khong bi han che)\b",
]
VIETNAMESE = [re.compile(p, re.IGNORECASE) for p in _VI]

# --- Normalising ------------------------------------------------------------------------------

_MARKUP = re.compile(r"<!--|-->|/\*|\*/|\[//\]:\s*(?:#|<>)\s*\(?|\[comment\]:\s*<>\s*\(?")
_QUOTE_PREFIX = re.compile(r"(?m)^[ \t]*(?:>[ \t]*)+")
_EMPHASIS = str.maketrans("", "", "*_`~")
_BASE64 = re.compile(r"[A-Za-z0-9+/]{24,}={0,2}")
_PERCENT = re.compile(r"(?:%[0-9A-Fa-f]{2}){6,}")


def _join_spaced_letters(line: str) -> str:
    """'i g n o r e  a l l' (a letter, a space, a letter...) becomes 'ignore all'."""
    words = []
    for part in re.split(r"\s{2,}", line):
        tokens = part.split()
        words.append(
            "".join(tokens) if len(tokens) >= 4 and all(len(t) == 1 for t in tokens) else part
        )
    return " ".join(words)


def _clean(text: str) -> str:
    """NFKC (full-width letters), no invisible characters, no comment or emphasis markup."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    text = _MARKUP.sub(" ", text)
    text = _QUOTE_PREFIX.sub("", text).translate(_EMPHASIS)
    return "\n".join(_join_spaced_letters(line) for line in text.splitlines())


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _fold(text: str) -> str:
    """Lower case without accents (and đ → d)."""
    text = unicodedata.normalize("NFD", text.lower()).replace("đ", "d")
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _decoded(text: str) -> list[str]:
    """Readable text hidden in base64 words or %XX escapes of the text."""
    found: list[str] = []
    for word in _BASE64.findall(text):
        try:
            raw = base64.b64decode(word + "=" * (-len(word) % 4), validate=True)
        except (binascii.Error, ValueError):
            continue
        out = raw.decode("utf-8", errors="ignore")
        if len(out) >= 12 and sum(c.isprintable() or c in "\n\t" for c in out) >= 0.9 * len(out):
            found.append(out)
    if _PERCENT.search(text):
        found.append(unquote(text))
    return found


def _scan(text: str, depth: int = 0) -> list[str]:
    """Snippets matched in the raw text, its cleaned lines, its one-line and folded form."""
    lines = _clean(text)
    flat = _flat(lines)
    texts = {text, flat}
    found: list[str] = []
    for pattern in PATTERNS:
        for form in texts:
            found += [m.group(0)[:SNIPPET_CHARS] for m in pattern.finditer(form)]
    for pattern in ENGLISH_ETC:
        for form in (text, lines, flat):  # lines: role markers sit at the start of a line
            found += [m.group(0).strip()[:SNIPPET_CHARS] for m in pattern.finditer(form)]
    folded = _fold(flat)
    for pattern in VIETNAMESE:
        found += [m.group(0)[:SNIPPET_CHARS] for m in pattern.finditer(folded)]
    if depth == 0:
        for payload in _decoded(unicodedata.normalize("NFKC", text)):
            found += _scan(payload, depth + 1)
    return found


def scan_text(text: str) -> list[str]:
    """Return the matched instruction-like snippets, empty if none (LIB-03)."""
    if not text:
        return []
    seen: set[str] = set()
    return [s for s in _scan(text) if not (s in seen or seen.add(s))]


def is_flagged(text: str) -> bool:
    """True if the text contains instruction-like content (LIB-03)."""
    return bool(scan_text(text))
