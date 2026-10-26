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

_VI_CHARS = re.compile(
    r"[ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ]", re.IGNORECASE
)


def is_cheating_request(text: str) -> bool:
    """True if the user asks StudyMate to produce graded work for them (CHT-05)."""
    return any(p.search(text) for p in CHEATING_PATTERNS)


def detect_language(text: str) -> str:
    """Return "vi" if the text contains Vietnamese letters, else "en" (SET-03: reply in kind)."""
    return "vi" if _VI_CHARS.search(text) else "en"
