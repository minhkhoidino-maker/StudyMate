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


def detect_mood(text: str) -> str | None:
    """Return "crisis", "stressed" or None (IDEA-004)."""
    if CRISIS.search(text):
        return "crisis"
    if STRESSED.search(text):
        return "stressed"
    return None
