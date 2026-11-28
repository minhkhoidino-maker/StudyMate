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


# Math must be LaTeX between $$ … $$, never code (2026-11-28, the lead's first real test: math
# answers came back as code boxes; docs/agents/agent1/math-and-markdown.md on Agent 1's branch)
_CODE_BLOCK = re.compile(r"```([^\n`]*)\n?(.*?)```", re.S)
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_DOLLAR_MATH = re.compile(r"\$\$.*?\$\$|\\\(.*?\\\)|\\\[.*?\\\]", re.S)
MATH_LANGS = {"math", "latex", "tex", "katex"}
PROGRAM_LANGS = {
    "python", "py", "javascript", "js", "typescript", "ts", "jsx", "tsx", "java", "c", "cpp",
    "c++", "cs", "csharp", "go", "rust", "rs", "kotlin", "php", "ruby", "rb", "sql", "bash",
    "sh", "shell", "powershell", "html", "css", "json", "xml", "yaml", "text", "txt", "console",
}  # fmt: skip
_PROGRAM = re.compile(
    r"(\bdef\s+\w|\breturn\b|\bprint\s*\(|\bprintf\s*\(|\bcout\b|\bfor\s*\(|\bwhile\s*\(|"
    r"\bfor\s+\w+\s+in\b|\bif\s*\(|\belse\b|\belif\b|\bimport\s+\w|#include|\bclass\s+\w|"
    r"\bfunction\b|\bconst\s+\w|\blet\s+\w|\bvar\s+\w|\bpublic\b|\bstatic\b|\bvoid\b|"
    r"\bint\s+\w+\s*[=;(\[]|\bself\b|\bnew\s+\w+\s*\(|\bconsole\.|\bSELECT\b|=>|::|;\s*$|"
    r"[{}])",
    re.I | re.M,
)
_FORMULA = re.compile(
    r"(\\(frac|sqrt|sum|int|lim|cdot|times|div|leq?|geq?|neq|pi|alpha|beta|theta|lambda|sigma|"
    r"infty|log|ln|sin|cos|tan)\b|[√∫Σ∑≤≥≠×÷π∞]|\w\s*\^\s*[\w({]|"
    r"[\w)]\s*(=|\+|-|\*|/)\s*[\w(\\]+\s*(=|\+|-|\*|/|\^))"
)


def is_program_code(lang: str, body: str) -> bool:
    """True for a code block of a programming language: by its language tag, else by code
    signals (def, return, braces, semicolons...). A ```math / ```latex block is not code."""
    tag = lang.strip().lower()
    if tag in MATH_LANGS:
        return False
    if tag in PROGRAM_LANGS:
        return True
    return bool(_PROGRAM.search(body))


def _without_program_code(text: str) -> str:
    """The text with program code blocks removed; math or plain text in fences stays."""
    return _CODE_BLOCK.sub(lambda m: " " if is_program_code(m[1], m[2]) else f" {m[2]} ", text)


def has_program_code(text: str) -> bool:
    """True when the answer holds at least one code block of real program code."""
    return any(is_program_code(m[1], m[2]) for m in _CODE_BLOCK.finditer(text))


_INLINE_MATH = re.compile(r"\$[^$\n]+\$")  # $x^3$
_BARE_EXPONENT = re.compile(r"[A-Za-z0-9)\]]\^[\w({\-−]")  # x^3, 2^8, (a+b)^2: no spaces around ^


def _without_blocks(text: str) -> str:
    return _CODE_BLOCK.sub(" ", text)


def math_in_code(text: str) -> bool:
    """True when a formula sits in a code block or in backticks instead of $$ … $$.

    A fenced block counts when it is not program code and holds a formula (or is tagged
    math / latex / tex). Backticks count only when the answer has no program code at all, so
    `x = 5` in a Python answer is not flagged."""
    for m in _CODE_BLOCK.finditer(text):
        tag = m[1].strip().lower()
        body = m[2]
        formula = _FORMULA.search(body) or _EQUATION.search(body)
        if tag in MATH_LANGS or (not is_program_code(m[1], body) and formula and _mathy(body)):
            return True
    bare = _DOLLAR_MATH.sub(" ", _without_blocks(text))
    bare = _INLINE_MATH.sub(" ", _INLINE_CODE.sub(" ", bare))
    if _BARE_EXPONENT.search(bare):
        return True  # `x^3` as plain text: math must be $x^3$ or $$x^3$$ (E2E quality note)
    if has_program_code(text):
        return False
    prose = _DOLLAR_MATH.sub(" ", _CODE_BLOCK.sub(" ", text))
    return any(
        _FORMULA.search(span)
        and not _PROGRAM.search(span)
        and not _DATE_LIKE.match(span)
        and _mathy(span)
        for span in _INLINE_CODE.findall(prose)
    )


_DATE_LIKE = re.compile(r"^[\d\s./:-]+$")  # `2026-11-28`, `10:30` are not formulas
# Inside a fence that is not program code, one equation is enough ("2x = 4"); in backticks it
# is not (`n = 5` is a common way to name a value in prose)
_EQUATION = re.compile(r"[\w)]\s*(=|<|>|≤|≥)\s*-?[\w(]")
# ≤ ≥ ≠ are left out: pseudo-code uses them too (`low ≤ high`)
_STRONG_MATH = re.compile(r"\\[a-zA-Z]+|[√∫Σ∑×÷π∞]|\^")
_CODE_OPERATOR = re.compile(r"//|==|!=|&&|\|\||\+=|-=|\*\*|\[\w*\]|\.\w")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
MATH_WORDS = {"log", "ln", "lg", "sin", "cos", "tan", "cot", "lim", "max", "min", "exp", "mod",
              "gcd", "lcm", "sqrt", "det", "deg", "arg"}  # fmt: skip


def _mathy(span: str) -> bool:
    """A formula, not program code: code operators (`//`, `==`, `a.b`, `a[i]`) or long variable
    names (`mid = low + (high - low) // 2`) mean code, unless strong math signs are present
    (`n! = n × (n-1)!`, `x^2`, `\\frac`). Math names its values with one or two letters."""
    if _STRONG_MATH.search(span):
        return True
    if _CODE_OPERATOR.search(span):
        return False
    names = [n for n in _IDENTIFIER.findall(span) if n.lower() not in MATH_WORDS]
    return all(len(n) <= 2 for n in names)


def word_count(text: str) -> int:
    """Words in the prose. Program code blocks do not count towards length; a block that only
    holds math or plain text does (2026-11-28), so fencing an answer cannot dodge the limit."""
    return len(_without_program_code(text).split())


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
    """At least two paragraphs, or a list, or a table, or a program code block (a fenced
    formula is not structure, 2026-11-28)."""
    prose = text.strip()
    paragraphs = [p for p in re.split(r"\n\s*\n", prose) if p.strip()]
    has_block = bool(_LIST.search(prose) or _TABLE.search(prose)) or has_program_code(prose)
    return len(paragraphs) >= 2 or has_block


def check_answer(text: str, level: str, lang: str, has_sources: bool) -> list[str]:
    """Names of the protocol rules this answer fails; [] means Pass (CHT-10).

    Always required: not_empty, no_html, language, length, math_not_code; citation when sources
    were given. Per level, see REQUIRED.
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
    if math_in_code(text):
        failed.append("math_not_code")
    checks = {
        "example": lambda: bool(_EXAMPLE.search(text)) or has_program_code(text),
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
    given, check_question: the turn ends by asking the student something, and math_not_code.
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
    if math_in_code(text):
        failed.append("math_not_code")
    return failed
