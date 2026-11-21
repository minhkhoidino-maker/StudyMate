"""Notice when a student is stressed, or in crisis, from the words they use (IDEA-004, CHT-14).

Pure keyword rules, no AI: fast, testable and never sent anywhere. "crisis" always wins and is
answered by fixed text (messages.support_crisis); "stressed" makes the chat answer as a
supporter as well as a teacher. This is not a diagnosis and StudyMate is not a counsellor.
"""

import re

CRISIS = re.compile(
    r"(tự tử|tự sát|muốn chết|không muốn sống|chẳng muốn sống|tự làm hại|tự làm đau|"
    r"kết thúc cuộc đời|kill myself|suicid|end my life|want to die|self[- ]?harm|hurt myself)",
    re.IGNORECASE,
)
STRESSED = re.compile(
    r"(mệt quá|mệt mỏi|kiệt sức|nản|chán học|áp lực|căng thẳng|stress|lo lắng|lo quá|"
    r"sợ trượt|sợ rớt|muốn bỏ cuộc|bỏ cuộc|không theo kịp|học không vô|học không nổi|quá tải|"
    r"burn ?out|overwhelm|exhausted|so tired|anxious|worried|give up|can'?t keep up|"
    r"falling behind|too much work)",
    re.IGNORECASE,
)
# What happened, so the supporter answers that instead of guessing (IDEA-004)
BAD_GRADE = re.compile(
    r"(điểm\s+(kém|thấp|tệ|xấu)|bị\s+\d+([.,]\d+)?\s+điểm|được\s+(có\s+)?\d+([.,]\d+)?\s+điểm|"
    r"rớt\s+môn|trượt\s+môn|thi\s+(rớt|trượt|tạch)|tạch\s+môn|"
    r"bad\s+(grade|mark|score)|low\s+(grade|mark|score)|failed\s+(my|the|a)\s+\w+)",
    re.IGNORECASE,
)
WORKLOAD = re.compile(
    r"(nhiều\s+deadline|deadline\s+dồn|nhiều\s+bài|quá\s+tải|không\s+theo\s+kịp|"
    r"too\s+much\s+work|so\s+many\s+deadlines|can'?t\s+keep\s+up|falling\s+behind)",
    re.IGNORECASE,
)


def detect_mood(text: str) -> str | None:
    """Return "crisis", "stressed" or None (IDEA-004). A bad grade counts as stressed."""
    if CRISIS.search(text):
        return "crisis"
    if STRESSED.search(text) or BAD_GRADE.search(text):
        return "stressed"
    return None


def detect_situation(text: str) -> str:
    """What the stress is about: "bad_grade", "workload" or "unclear" (IDEA-004)."""
    if BAD_GRADE.search(text):
        return "bad_grade"
    if WORKLOAD.search(text):
        return "workload"
    return "unclear"
