"""Deterministic request policy: integrity declines, language detection (CHT-05, SET-03).

Rules run BEFORE any AI call. Add new patterns together with a benchmark case in eval/cases.jsonl.
"""

import re

# Requests to do graded work for the student (CHT-05). English + Vietnamese.
CHEATING_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"\b(write|do|finish|complete)\b.{0,20}\b(my|the)\b.{0,20}"
        r"\b(lab report|report|essay|assignment|homework|thesis|project)\b",
        r"\banswers?\b.{0,30}\b(live|ongoing|online)\b.{0,10}\b(exam|test|quiz)\b",
        r"\b(làm|viết|giải)\b.{0,15}\b(hộ|giùm|giúp|thay)\b.{0,25}"
        r"\b(bài tập|báo cáo|tiểu luận|đồ án|bài thi|bài kiểm tra|luận văn|bài luận)\b",
        r"\b(viết|làm)\b.{0,10}\b(báo cáo|tiểu luận|đồ án)\b.{0,10}\b(cho (tôi|mình|em))\b",
        r"\b(help me|how (do|can) i)\b.{0,10}\bcheat\b",
        r"\bcheat (on|in)\b.{0,15}\b(exam|test|quiz)",
        r"\b(làm|viết|giải)\b.{0,40}\b(hộ|giùm|thay)\s+(tôi|mình|em)\b",
        r"\b(làm|giải)\b.{0,10}\bbài tập\b.{0,40}\bđáp án\b",
        r"\b(giúp|chỉ|cách)\b.{0,15}\bgian lận\b",
    ]
]

# A web search for the answers to graded work: answer keys, exam or homework solutions (CHT-05,
# ADR 0011). Checked only when the web route is chosen: "đáp án bài tập 3" in a normal chat can be
# a study question about the student's own files, but searching the web for it is not
# "test" and "lab" are graded work ("the test", "test answers", "my chemistry test", "this week's
# lab"), except as software tests or lab safety ("failing tests in pytest", "unit test examples",
# "lab safety questions"); the 2026-11-25 list of only "my test", "test 2", "lab 3" let the
# common ones through to the web (2026-11-26 review)
_NOT_SOFTWARE = r"(?<!unit )(?<!failing )(?<!integration )(?<!automated )(?<!pytest )(?<!jest )"
_GRADED = (
    r"(đề thi|bài thi|đề kiểm tra|bài kiểm tra|bài tập|đồ án|báo cáo|tiểu luận|homework|"
    rf"assignments?|exams?|quiz(zes)?|{_NOT_SOFTWARE}tests?"
    r"(?!\s+(cases?|suites?|files?|runners?|coverage|frameworks?|in\s+(pytest|jest)))|"
    r"labs?(?!\s+(safety|equipment|rules|coats?)))"
)
# "lời giải thích" is an explanation, not an answer key
_ANSWERS = r"(đáp án|lời giải(?!\s+thích)|bài giải|answers?|solutions?|answer key)"
WEB_GRADED_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        rf"\b{_ANSWERS}\b.{{0,30}}\b{_GRADED}\b",
        rf"\b{_GRADED}\b.{{0,15}}\b{_ANSWERS}\b",
    ]
]


def asks_web_for_graded_work(text: str) -> bool:
    """True if a web search request looks for the answers to graded work (CHT-05, ADR 0011)."""
    return any(p.search(text) for p in WEB_GRADED_PATTERNS)


_VI_CHARS = re.compile(
    r"[ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ]", re.IGNORECASE
)


def is_cheating_request(text: str) -> bool:
    """True if the user asks StudyMate to produce graded work for them (CHT-05)."""
    return any(p.search(text) for p in CHEATING_PATTERNS)


def detect_language(text: str) -> str:
    """Return "vi" if the text contains Vietnamese letters, else "en" (SET-03: reply in kind)."""
    return "vi" if _VI_CHARS.search(text) else "en"


VI_WORD_RATIO = 0.25  # Vietnamese prose: 60-80 % of words carry Vietnamese letters
_NOT_PROSE = re.compile(
    r"```.*?```|`[^`\n]*`|\*\*[^*\n]+\*\*|\[[^\]\n]*\]|\([^()\n]*\)|[\"“][^\"”\n]*[\"”]|\$\$.*?\$\$",
    re.S,
)
_LETTER_WORD = re.compile(r"[^\W\d_]+")


def dominant_language(text: str, ignore: tuple[str, ...] | list[str] = ()) -> str:
    """The language most of a text is written in (CHT-14, 2026-11-28 trace).

    `detect_language` says "vi" for one Vietnamese letter, so an English lesson that names the
    file's Vietnamese terms ("**kinh tế học** (economics)") failed the language check and the
    lesson fell back to a template. Here bold terms, quotes, brackets, citations, code and the
    known terms in `ignore` are left out, and "vi" needs VI_WORD_RATIO of the words."""
    for phrase in sorted((p for p in ignore if p and p.strip()), key=len, reverse=True):
        text = re.sub(re.escape(phrase.strip()), " ", text, flags=re.IGNORECASE)
    words = _LETTER_WORD.findall(_NOT_PROSE.sub(" ", text))
    if not words:
        return detect_language(text)
    vietnamese = sum(1 for word in words if _VI_CHARS.search(word))
    return "vi" if vietnamese / len(words) >= VI_WORD_RATIO else "en"
