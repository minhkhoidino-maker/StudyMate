"""Next-step buttons after a teacher answer (CHT-10, CHT-14): built by code, no AI call.

The chat does not remember earlier messages, so each button carries the topic in its own text
("Ví dụ thực tế về đệ quy"), taken from the student's question by removing question words.
"""

import re

MAX_TOPIC_WORDS = 8

_LEAD = re.compile(
    r"^\s*(bạn\s+|hãy\s+|làm ơn\s+|cho\s+(mình|tôi|em)\s+hỏi\s+)*"
    r"((giải\s+thích(\s+(giúp|cho|giùm)(\s+(mình|tôi|em))?)?|so\s+sánh|nói\s+về|tìm\s+hiểu(\s+về)?|"
    r"(mình|tôi|em)\s+muốn\s+(hỏi|biết|hiểu)(\s+về)?|"
    r"(can|could)\s+you\s+(please\s+)?explain|please\s+explain|explain|what\s+is|what\s+are|"
    r"what'?s|define|tell\s+me\s+about|compare|how\s+does|how\s+do)\s+)?(about\s+)?(an?\s+|the\s+)?",
    re.IGNORECASE,
)
_TAIL = re.compile(
    r"\s*(khác\s+nhau(\s+(như\s+thế\s+nào|ra\s+sao|chỗ\s+nào))?|là\s+gì|là\s+sao|"
    r"nghĩa\s+là\s+gì|như\s+thế\s+nào|thế\s+nào|hoạt\s+động\s+(ra\s+)?sao|"
    r"hoạt\s+động\s+như\s+thế\s+nào|work|works|mean|means)?\s*(vậy|nhỉ|nha|ạ)?\s*[?.!]*\s*$",
    re.IGNORECASE,
)


def topic_of(question: str) -> str:
    """'Giải thích đệ quy là gì?' -> 'đệ quy'; '' when no short topic is found."""
    text = " ".join(question.split())
    text = _LEAD.sub("", text, count=1)
    text = _TAIL.sub("", text, count=1).strip(" ,.:;?!\"'")
    words = text.split()
    if not words or len(words) > MAX_TOPIC_WORDS:
        return ""
    return text


def teacher_replies(question: str, lang: str) -> list[str]:
    """Three next steps for a teacher answer; empty when the topic is unclear."""
    topic = topic_of(question)
    if not topic:
        return []
    if lang == "vi":
        return [
            f"Ví dụ thực tế về {topic}",
            f"Giải thích {topic} dễ hơn",
            f"Học {topic} từng bước",
        ]
    return [
        f"Real-life example of {topic}",
        f"Explain {topic} more simply",
        f"Teach me {topic} step by step",
    ]
