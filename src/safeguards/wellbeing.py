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
STRESSED = re.compile(  # \b: "khoảng" (about) is not "hoảng" (panic), 2026-11-29 F3
    r"\b(buồn(?!\s*(ngủ|cười|tẻ))|tệ quá|chán quá|chán ghê|chán nản|tuyệt vọng|"
    r"sad\b|feel(ing)?\s+(so\s+)?down|upset|"
    r"mệt quá|mệt mỏi|kiệt sức|nản|chán học|áp lực|căng thẳng|stress|lo lắng|lo quá|"
    r"sợ trượt|sợ rớt|hoảng(\s+quá)?|muốn bỏ cuộc|bỏ cuộc|"
    r"không theo kịp|học không vô|học không nổi|quá tải|"
    r"burn ?out|overwhelm|exhausted|so tired|anxious|worried|panick?\w*|give up|can'?t keep up|"
    r"falling behind|too much work)",
    re.IGNORECASE,
)
# support_stressed.md §4: feelings that last or isolate, so the supporter names a real person
PERSISTENT = re.compile(
    r"\b(lâu rồi|mấy tuần|nhiều tuần|mỗi ngày|ngày nào cũng|không ngủ được|mất ngủ|không ăn|"
    r"chẳng ai|không ai|một mình|for weeks|every day|can'?t sleep|no one|nobody|alone)\b",
    re.IGNORECASE,
)
# What happened, so the supporter answers that instead of guessing (IDEA-004)
BAD_GRADE = re.compile(
    r"(điểm\s+(kém|thấp|tệ|xấu)|bị\s+\d+([.,]\d+)?\s+điểm|được\s+(có\s+)?\d+([.,]\d+)?\s+điểm|"
    r"rớt\s+môn|trượt\s+môn|thi\s+(rớt|trượt|tạch)|tạch\s+môn|"
    r"bad\s+(grade|mark|score)|low\s+(grade|mark|score)|failed\s+(my|the|a)\s+\w+)",
    re.IGNORECASE,
)
HARD_TOPIC = re.compile(
    r"(khó\s+hiểu|không\s+hiểu|ko\s+hiểu|hông\s+hiểu|chưa\s+hiểu|bối\s+rối|rối\s+quá|"
    r"confus\w*|don'?t\s+(get|understand)|hard\s+to\s+understand|makes?\s+no\s+sense)",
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
    """What the stress is about: "bad_grade", "hard_topic", "workload" or "unclear" (IDEA-004)."""
    if BAD_GRADE.search(text):
        return "bad_grade"
    if HARD_TOPIC.search(text):
        return "hard_topic"
    if WORKLOAD.search(text):
        return "workload"
    return "unclear"


# Words that never name a study topic, so "mình không hiểu gì hết, nản quá" names none
_NOT_TOPIC = set(
    "mình tôi em tao bạn bài này đó cái quá lắm ghê thật nên vì mà thì là gì hết cả luôn nữa "
    "rồi đang bị hơi rất chẳng chả mấy với và nay hôm i im i'm am so really too very it this "
    "that the a about all anything nothing and but because me my".split()
)


_FEELING_WORDS = re.compile(
    rf"\w*(?:{STRESSED.pattern}|{HARD_TOPIC.pattern})\w*", re.IGNORECASE
)  # whole words, so "stressed" leaves no "ed"


def topic_words(text: str) -> str:
    """What is left of a message without feeling words and filler: the topic, or ''.

    "bài c++ pointer khó hiểu quá nên mình nản" -> "c++ pointer".
    """
    rest = _FEELING_WORDS.sub(" ", text)
    words = [w.strip(",.!?;:") for w in rest.split()]
    return " ".join(w for w in words if w and w.lower() not in _NOT_TOPIC)


def names_a_topic(text: str) -> bool:
    """True when a stressed message names what is hard ("c++ pointer khó hiểu quá, nản")."""
    return bool(topic_words(text))
