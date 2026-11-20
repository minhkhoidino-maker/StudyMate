"""Deterministic request policy: integrity declines, pasted homework, language (CHT-05, SET-03).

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

# Pasted graded exercises (CHT-05, ADR 0007). A pasted question has no "do it for me" wording, so
# the cheating patterns miss it; its shape gives it away instead: marks, numbered exercise headers
# and task verbs. A match is answered with an explanation and a first hint, never a full solution,
# so a false positive costs little. Add a pattern only with flagged + clean examples in
# tests/safeguards/test_policy.py.
# "(2 điểm)", "(1.5đ)", "(10 points)"; at most 3 digits, so a price like "(50.000đ)" is not marks.
_MARKS = re.compile(
    r"\(\s*\d{1,3}(?:[.,]\d{1,2})?\s*(?:điểm|đ|points?|pts?|marks?)\s*\)", re.IGNORECASE
)
_EXERCISE_HEADER = re.compile(  # "Bài 1:", "Câu 2.", "Question 3)", "Exercise 4.2:" at a line start
    r"(?:^|\n)\s*(?:bài|câu|question|exercise|problem|task|q)\s*\d{1,3}[a-z]?\s*[.:)(\-]",
    re.IGNORECASE,
)
_SUB_PARTS = re.compile(r"(?:^|\n)\s*(?:[a-h]|[1-9]|i{1,3}|iv)\s*[.)]\s+\S", re.IGNORECASE)
_TASK_VERBS = re.compile(
    r"\b(?:viết\s+(?:chương trình|hàm|thuật toán|code|đoạn code)|chứng minh|cài đặt|lập trình|"
    r"giải\b(?!\s*thích)|tính\s+(?:giá trị|tổng|tích|đạo hàm|tích phân|độ phức tạp)|"
    r"write\s+(?:a |an |the )?(?:program|function|method|code|algorithm|class|query)|implement|"
    r"prove|show that|calculate|compute|solve|derive|"
    r"find\s+(?:the\s+)?(?:value|sum|output|complexity|derivative|integral))\b",
    re.IGNORECASE,
)


def looks_like_homework(text: str) -> bool:
    """True if the text looks like a pasted graded exercise (CHT-05, ADR 0007)."""
    if _MARKS.search(text):
        return True
    if not _TASK_VERBS.search(text):
        return False
    return bool(_EXERCISE_HEADER.search(text)) or len(_SUB_PARTS.findall(text)) >= 2


_VI_CHARS = re.compile(
    r"[ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ]", re.IGNORECASE
)


def is_cheating_request(text: str) -> bool:
    """True if the user asks StudyMate to produce graded work for them (CHT-05)."""
    return any(p.search(text) for p in CHEATING_PATTERNS)


def detect_language(text: str) -> str:
    """Return "vi" if the text contains Vietnamese letters, else "en" (SET-03: reply in kind)."""
    return "vi" if _VI_CHARS.search(text) else "en"
