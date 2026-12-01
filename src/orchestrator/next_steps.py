"""Next-step buttons after a teacher answer (CHT-10, CHT-14): built by code, no AI call.

Each button carries the topic in its own text ("Ví dụ thực tế về đệ quy"), taken from the
student's question by removing question words. A follow-up with no topic of its own ("giảng cho
mình đc chứ") takes the topic of the student's earlier message.
"""

import re

from src.orchestrator.memory import History, last_student_texts
from src.safeguards.wellbeing import detect_mood, detect_situation, topic_words

MAX_TOPIC_WORDS = 8
# Words of a request with no subject: "giảng cho mình đc chứ", "explain it again please"
FILLER = set(
    "bạn mình tôi em giảng giải thích lại cho giúp giùm đi đc được dc chứ không ko hông nha nhé "
    "kỹ hơn nữa tiếp đó này cái vậy thử please again more it this that me explain teach "
    "can you could "
    # how to explain or what to do with the file, not a subject (2026-11-29 test G3: chips
    # "Ví dụ thực tế về dễ hơn", "… về Đọc file giúp")
    "dễ đơn giản rõ chậm ngắn gọn kĩ chi tiết hiểu đọc xem coi tóm tắt file tài liệu slide "
    "hỏi chỗ nào simpler easier slowly read summarize summarise file slides".split()
)
# A request tacked on after the subject: "class và object, cho ví dụ code C++"
_REQUEST_TAIL = re.compile(r"[,?.]\s*(và\s+)?(cho|kèm|có|lấy|viết|give|with|and)\b.*$", re.I)

# Words of a statement or an answer, not of a subject: "Chưa học gì", "mình không biết" (E2E-09)
NOT_A_TOPIC = set(
    "chưa không chẳng chả gì mình tôi em ừ ừm vâng dạ ok okay rồi i i'm im we you "
    "my me haven't havent don't dont didn't nothing yes no yeah sure thanks thank hello hi "
    "not never".split()
)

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
    """'Giải thích đệ quy là gì?' -> 'đệ quy'; '' when no short topic is found.

    A message with feelings in it ("bài c++ pointer khó hiểu quá nên mình nản", "nay mình hơi
    buồn") keeps only its topic words, so it gives "c++ pointer" or nothing.
    """
    text = " ".join(question.split())
    if detect_mood(text) or detect_situation(text) == "hard_topic":
        text = topic_words(text)
    text = _REQUEST_TAIL.sub("", text)
    text = _LEAD.sub("", text, count=1)
    text = _TAIL.sub("", text, count=1).strip(" ,.:;?!\"'")
    words = text.split()
    if not words or len(words) > MAX_TOPIC_WORDS:
        return ""
    folded = [w.lower().strip(",.?!") for w in words]
    if all(w in FILLER for w in folded) or any(w in NOT_A_TOPIC for w in folded):
        return ""
    return text


def own_words(text: str, pressed_chip: bool) -> str:
    """The student's own words to take a topic from: '' after a pressed chip, whose label
    ("Cần đáp án ngay") is not a topic, so the earlier message's topic is used (CHT-18,
    2026-11-29 Claude test, F8: "Ví dụ thực tế về Cần đáp án ngay")."""
    return "" if pressed_chip else text


def topic_with_history(question: str, history: History | None = None) -> str:
    """The question's topic, or the topic of the student's latest earlier message that has one."""
    return topic_of(question) or next(
        (t for t in map(topic_of, last_student_texts(history or [])) if t), ""
    )


def teacher_replies(question: str, lang: str, history: History | None = None) -> list[str]:
    """Three next steps for a teacher answer; empty when no topic is found."""
    topic = topic_with_history(question, history)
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
