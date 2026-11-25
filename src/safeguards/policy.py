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
# "test" and "lab" alone are too wide ("failing tests in pytest", "lab safety questions"): they
# count only as "my/our test", "test 2", "midterm test", "lab 3", "lab report"
_GRADED = (
    r"(đề thi|bài thi|đề kiểm tra|bài kiểm tra|bài tập|đồ án|báo cáo|tiểu luận|homework|"
    r"assignments?|exams?|quiz(zes)?|(my|our)\s+(tests?|labs?)|(tests?|labs?)\s*\d+|"
    r"(midterm|final|class)\s+tests?|lab\s+(reports?|assignments?))"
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
