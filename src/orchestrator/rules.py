"""Step 2 of the pipeline: rule-based intent routing (R5). Owner: lead.

Rules are tried first because they are fast, free, explainable and testable. Only when no rule
matches does the pipeline ask the LLM (see pipeline.route_request). Every rule change must keep
eval/run_eval.py routing accuracy the same or better.
"""

import re

from src.models.schemas import Route, RouteDecision
from src.planner.chat_actions import detect_op
from src.safeguards.policy import (
    asks_for_graded_work,
    asks_web_for_graded_work,
    is_cheating_request,
)

RULE_CONFIDENCE = 0.9


def _rx(*patterns: str) -> list[re.Pattern[str]]:
    return [re.compile(p, re.IGNORECASE) for p in patterns]


# Order matters: the first route whose pattern matches wins.
ROUTE_RULES: list[tuple[Route, list[re.Pattern[str]]]] = [
    (  # v1.10, IDEA-001 Phase 5: the student asks for the web by name, so it goes first
        Route.web,
        _rx(
            r"\b(tìm|tìm kiếm|tra|tra cứu|kiếm|search|look up|find)\b.{0,40}"
            r"\b(trên|lên)\s+(mạng|internet|google|web)\b",
            r"\b(trên|lên)\s+(mạng|internet|google|web)\b.{0,15}\b(tìm|tra|kiếm|xem)\b",
            r"\b(search|look up|find|google)\b.{0,40}\b(online|on the (web|internet)|the web|"
            r"the internet)\b",
            r"\b(search the web|web search|search online|google giúp|tra google)\b",
        ),
    ),
    (
        Route.exam,
        _rx(
            r"\b(create|make|generate|build)\b.{0,20}\b(exam|test|mock exam)\b",
            r"\b\d+\s*(questions|câu)\b.{0,40}\b(minutes|phút)\b",
            r"\btạo\b.{0,15}\b(đề|bài kiểm tra|bài thi|đề thi)\b",
        ),
    ),
    (
        Route.quiz,
        _rx(
            r"\bquiz me\b",
            r"\btest me\b",
            r"\bđố\b.{0,10}\b(tôi|mình|em)\b",
            # "hỏi mình vài câu" is a quiz; "hỏi mình chỗ nào chưa hiểu" asks what is
            # unclear (2026-11-29 test G5)
            r"\bhỏi\b.{0,10}\b(tôi|mình|em)\b(?!.{0,40}\b(chưa|không|ko|hông)\s+hiểu)",
            r"\bkiểm tra\b.{0,10}\b(tôi|mình|em)\b.{0,20}\b(nhanh|thử)\b",
        ),
    ),
    (
        Route.planner,
        _rx(
            r"\b(plan|schedule|reschedule|replan)\b.{0,30}\b(week|study|exam|day|time|my)\b",
            r"\bfree\b.{0,15}\b\d+\s*(h|hours?)\b",
            # Include single-session "đặt lịch" requests (S22).
            r"\b(lên|lập|xếp|đặt)\b.{0,10}\b(lịch|kế hoạch|buổi\s+học|buổi\s+ôn)\b",
            r"\b(lộ\s+trình|roadmap)\b",
            r"\brảnh\b.{0,20}\b\d+\s*(h|tiếng|giờ)\b",
            r"\b(add|new)\b.{0,30}\b(task|deadline|assignment|lab|quiz|exam|report|homework)\b",
            r"\bdue\b.{0,30}\b(today|tomorrow|monday|tuesday|wednesday|thursday|friday|"
            r"saturday|sunday|next|on|in|\d)",
            r"\b(hạn nộp|deadline)\b",
            r"\b(thêm|nộp)\b.{0,30}\b(bài tập|lab|báo cáo|đồ án|kiểm tra|bài thi|task)\b",
        ),
    ),
    (
        Route.retrieval,
        _rx(
            r"\b(my|in the|according to (my|the))\b.{0,15}\b(notes?|slides?|lectures?|files?|"
            r"chapter|textbook|pdf)\b",
            r"\b(trong|theo)\b.{0,15}"
            r"\b(tài liệu|slide|bài giảng|chương(?! trình)|file|giáo trình)\b",
            # CHT-07 (ADR 0010): more ways to name one's own material, so it is still searched
            r"\b(tài liệu|slide|bài giảng|chương(?! trình)|file|tệp|giáo trình|ghi chú)\b.{0,25}"
            r"\bcủa\s+(mình|tôi|em|tớ|tui)\b",
            r"\b(slide|bài giảng)\s+(tuần|buổi|chương)\s*\d+",
            r"\bchương\s+\d+\b|\bchapter\s+\d+\b",
            r"\b(the|this|that)\s+(pdf|slides?|lecture notes|lecture|reading)\b",
            r"\b(pdf|file|document|slides?|notes)\s+(i|we)\s+(uploaded|attached|sent|shared|added)\b",
        ),
    ),
    (
        Route.explain,
        _rx(
            r"^\s*(explain|what is|what are|why does|how does|define)\b",
            r"\b(giải thích|là gì|tại sao|như thế nào)\b",
        ),
    ),
]


def asks_for_files(text: str) -> bool:
    """True when the student names their own material ("trong slide", "my notes"): only then
    does a question search the library without an attached file (CHT-07)."""
    patterns = next(p for route, p in ROUTE_RULES if route == Route.retrieval)
    return any(p.search(text) for p in patterns)


VAGUE_PATTERNS = _rx(
    r"^\s*(help|help me|help me with stuff|hi|hello|hey|giúp|giúp (tôi|mình|em)|chào)\s*[.!?]*\s*$",
    r"^\s*(help|giúp).{0,15}\b(stuff|something|việc|cái này|gì đó)\b\s*[.!?]*\s*$",
)


# CHT-05 / ADR 0006: today's date or the time is answered by code, never by the LLM
DATE_REASON = "date or time question"
# IDEA-004: a stressed message with no study request gets the supporter; crisis gets fixed text
SUPPORT_REASON = "student sounds stressed"
CRISIS_REASON = "crisis words"
# CHT-02 / ADR 0008: "lab 3 is done", "move tonight's session": a confirm card from the planner
ACTION_REASON = "chat action on a task or session"
# IDEA-004: "pointer khó hiểu quá, nản": the teacher explains again, told the mood
HARD_TOPIC_REASON = "stressed about a hard topic"
# CHT-14: guided tutor mode, a message that no rule sends elsewhere is a step of the lesson
GUIDED_REASON = "guided tutor step"
# CHT-07: a message sent with a file is about that file, so it is answered from it, not asked again
ATTACHED_REASON = "message sent with a file"
PASTED_REASON = "pasted exercise with points"
# CHT-16: "soạn giáo trình môn …": several web searches, a course and a Save card
COURSE_REASON = "course from the web"
DATE_PATTERNS = _rx(
    r"\b(hôm nay|nay)\b.{0,12}\b(thứ mấy|ngày (mấy|bao nhiêu|gì)|là ngày)\b",
    r"^\s*(bây giờ là |giờ là |bây giờ )?mấy giờ( rồi)?\s*[?!.]*\s*$",
    r"\bwhat\s+(day|date)\s+is\s+(it|today)\b",
    r"\bwhat'?s\s+(the\s+)?(date|day)(\s+today)?\s*[?!.]*\s*$",
    r"\bwhat\s+time\s+is\s+it\b",
    r"\btoday'?s\s+date\b",
)


# CHT-05 (Hà's TEST_AI cases 04, 06, 09). A request to be taught is never a planner action
# ("đợi tôi làm xong" is not a finished task), but the LLM router still decides it, because it
# reads the conversation and declines cheating the rules miss. A plan in words only ("chỉ đề
# xuất kế hoạch, không thêm vào lịch") needs no course or task, so it goes to the teacher.
TEACH_PATTERNS = _rx(
    r"\b(dạy|giảng)\s+(cho\s+)?(tôi|mình|em|tớ|tui)\b",
    r"\bteach\s+me\b",
    r"\bhướng\s+dẫn\b.{0,30}\btừng\s+(bước|phần)\b",
    r"^\s*học\s+.{1,100}\s+từng\s+(bước|phần)\s*$",  # the next-step chip "Học … từng bước"
)


def asks_to_be_taught(text: str) -> bool:
    """True for "dạy mình…", "giảng cho em…", "teach me…": guided tutor mode starts (CHT-14)."""
    return any(p.search(text) for p in TEACH_PATTERNS)


STUDY_REASON = "plan in words, nothing to save"
STUDY_PATTERNS = _rx(
    r"\b(chỉ|hãy chỉ)\s+(đề\s+xuất|gợi\s+ý|tư\s+vấn)\b",
    r"\b(không|đừng)\s+(tự\s+động\s+)?(thêm|tạo|lưu)\b",
    r"\b(just|only)\s+(suggest|propose|recommend)\b",
    r"\b(don'?t|do\s+not)\s+(automatically\s+)?(add|save|create)\b",
)
PLAN_WORDS = _rx(r"\b(kế\s+hoạch|lộ\s+trình|lịch\s+(học|ôn)|plan|roadmap|timetable)\b")


def _plan_in_words(text: str) -> bool:
    """A plan the student only wants to read (CHT-05). "Don't add / save" alone is not enough
    (2026-11-26 review): "đừng tạo task mới, xoá task Lab 3 đi" is an action, "tạo đề thi …, đừng
    lưu" an exam, and "just suggest the answers to my midterm" is left to the LLM router, which
    declines the cheating that the rules miss."""
    asks_web = any(p.search(text) for p in ROUTE_RULES[0][1])  # "tìm trên mạng" stays web
    return (
        not asks_web
        and any(p.search(text) for p in STUDY_PATTERNS)
        and any(p.search(text) for p in PLAN_WORDS)
        and detect_op(text) is None
        and not asks_web_for_graded_work(text)  # the same answer-key words, web or not
    )


GRADED_REASON = "graded work (v2: answered with a learn nudge)"


# CHT-05: "c", "đáp án A", "mình chọn B" right after the assistant asked a multiple-choice
# question is the answer to it, so the teacher grades it with the conversation (Hà's TEST_AI 05)
ANSWER_REASON = "answer to the question just asked"
CHOICE_ANSWER = re.compile(
    r"^\s*(tôi|mình|em|tớ|i)?\s*(chọn|đáp\s+án|câu|answer|option|pick|choose|go\s+with)?\s*"
    r"\(?([a-d])\)?\s*[.!]?\s*(nhé|nha|ạ|đi)?\s*[.!]?\s*$",
    re.IGNORECASE,
)
OPTION_LINE = re.compile(r"(^|\n)\s*[*_]*\(?([A-D])[.):]", re.MULTILINE)


QUIZ_LOOKBACK = 2  # a graded reply sometimes forgets the next question: look one answer further


def answers_last_question(text: str, history: list[tuple[str, str]] | None) -> bool:
    """True when the message is one letter A-D and one of the assistant's last two messages
    listed options A-D."""
    if not history or not CHOICE_ANSWER.match(text):
        return False
    answers = [t for role, t in reversed(history) if role == "assistant"][:QUIZ_LOOKBACK]
    return any(len({m.group(2) for m in OPTION_LINE.finditer(t)}) >= 3 for t in answers)


def classify_by_rules(text: str) -> RouteDecision | None:
    """Return a confident decision when a rule matches, else None (ask the LLM next)."""
    if is_cheating_request(text):  # v2: only cheating while an exam is running
        return RouteDecision(
            route=Route.decline,
            confidence=0.95,
            decided_by="rules",
            reason="academic integrity rule",
        )
    asks_web = any(p.search(text) for p in ROUTE_RULES[0][1])
    if asks_for_graded_work(text) and not asks_web:  # v2 (ADR 0020): graded work is answered
        return RouteDecision(
            route=Route.explain, confidence=0.9, decided_by="rules", reason=GRADED_REASON
        )
    from src.orchestrator.protocols import EXERCISE_WITH_POINTS, PROBLEM_WORDS

    if EXERCISE_WITH_POINTS.search(text):  # a pasted graded exercise: guided only (CHT-05, F5)
        return RouteDecision(
            route=Route.explain,
            confidence=RULE_CONFIDENCE,
            decided_by="rules",
            reason=PASTED_REASON,
        )
    from src.orchestrator.course import wants_course

    if wants_course(text):  # CHT-16: write a course from the web (schema v1.24)
        return RouteDecision(
            route=Route.web, confidence=RULE_CONFIDENCE, decided_by="rules", reason=COURSE_REASON
        )
    if any(p.search(text) for p in VAGUE_PATTERNS):
        return RouteDecision(
            route=Route.clarify, confidence=RULE_CONFIDENCE, decided_by="rules", reason="vague"
        )
    if any(p.search(text) for p in DATE_PATTERNS):
        return RouteDecision(
            route=Route.general, confidence=RULE_CONFIDENCE, decided_by="rules", reason=DATE_REASON
        )
    if _plan_in_words(text):
        return RouteDecision(
            route=Route.explain, confidence=RULE_CONFIDENCE, decided_by="rules", reason=STUDY_REASON
        )
    teach = asks_to_be_taught(text)
    # Problem-solving questions do not route to planner on "nộp" (but roadmaps do).
    is_problem = bool(PROBLEM_WORDS.search(text)) and not bool(
        re.search(r"\b(lộ\s+trình|roadmap)\b", text, re.IGNORECASE)
    )
    if not teach and not is_problem and detect_op(text):
        return RouteDecision(
            route=Route.planner,
            confidence=RULE_CONFIDENCE,
            decided_by="rules",
            reason=ACTION_REASON,
        )
    for route, patterns in ROUTE_RULES:
        if (teach or is_problem) and route == Route.planner:
            continue
        for pattern in patterns:
            if pattern.search(text):
                return RouteDecision(
                    route=route,
                    confidence=RULE_CONFIDENCE,
                    decided_by="rules",
                    reason=f"matched /{pattern.pattern[:40]}/",
                )
    return None
