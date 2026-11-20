"""Step 2 of the pipeline: rule-based intent routing (R5). Owner: lead.

Rules are tried first because they are fast, free, explainable and testable. Only when no rule
matches does the pipeline ask the LLM (see pipeline.route_request). Every rule change must keep
eval/run_eval.py routing accuracy the same or better.
"""

import re

from src.models.schemas import Route, RouteDecision
from src.safeguards.policy import is_cheating_request, looks_like_homework

RULE_CONFIDENCE = 0.9
# Reason of the decision for pasted graded exercises; pipeline.run sends these to
# handlers.guide_homework (hints only) instead of the normal answer (CHT-05, ADR 0007).
HOMEWORK_REASON = "homework-shaped text"


def _rx(*patterns: str) -> list[re.Pattern[str]]:
    return [re.compile(p, re.IGNORECASE) for p in patterns]


# Order matters: the first route whose pattern matches wins.
ROUTE_RULES: list[tuple[Route, list[re.Pattern[str]]]] = [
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
            r"\b(đố|hỏi)\b.{0,10}\b(tôi|mình|em)\b",
            r"\bkiểm tra\b.{0,10}\b(tôi|mình|em)\b.{0,20}\b(nhanh|thử)\b",
        ),
    ),
    (
        Route.planner,
        _rx(
            r"\b(plan|schedule|reschedule|replan)\b.{0,30}\b(week|study|exam|day|time|my)\b",
            r"\bfree\b.{0,15}\b\d+\s*(h|hours?)\b",
            r"\b(lên|lập|xếp)\b.{0,10}\b(lịch|kế hoạch)\b",
            r"\brảnh\b.{0,20}\b\d+\s*(h|tiếng|giờ)\b",
            r"\b(add|new)\b.{0,30}\b(task|deadline|assignment|lab|quiz|exam|report|homework)\b",
            r"\bdue\b.{0,30}\b(today|tomorrow|monday|tuesday|wednesday|thursday|friday|"
            r"saturday|sunday|next|on|in|\d)",
            r"\b(hạn nộp|deadline)\b",
            r"\b(thêm|nộp)\b.{0,30}\b(bài tập|lab|báo cáo|đồ án|kiểm tra|bài thi)\b",
        ),
    ),
    (
        Route.retrieval,
        _rx(
            r"\b(my|in the|according to (my|the))\b.{0,15}\b(notes?|slides?|lectures?|files?|"
            r"chapter|textbook|pdf)\b",
            r"\b(trong|theo)\b.{0,15}\b(tài liệu|slide|bài giảng|chương|file|giáo trình)\b",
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

VAGUE_PATTERNS = _rx(
    r"^\s*(help|help me|help me with stuff|hi|hello|hey|giúp|giúp (tôi|mình|em)|chào)\s*[.!?]*\s*$",
    r"^\s*(help|giúp).{0,15}\b(stuff|something|việc|cái này|gì đó)\b\s*[.!?]*\s*$",
)


def _matches(route: Route, text: str) -> bool:
    """True if one of the route's patterns matches the text."""
    return any(p.search(text) for r, patterns in ROUTE_RULES if r == route for p in patterns)


def classify_by_rules(text: str) -> RouteDecision | None:
    """Return a confident decision when a rule matches, else None (ask the LLM next)."""
    if is_cheating_request(text):
        return RouteDecision(
            route=Route.decline,
            confidence=0.95,
            decided_by="rules",
            reason="academic integrity rule",
        )
    if looks_like_homework(text) and not _matches(Route.planner, text):
        # A pasted exercise: guide with hints. Planning sentences that quote an assignment
        # ("Bài 1 (2 điểm) due Friday, plan my week") still go to the planner.
        return RouteDecision(
            route=Route.explain,
            confidence=RULE_CONFIDENCE,
            decided_by="rules",
            reason=HOMEWORK_REASON,
        )
    if any(p.search(text) for p in VAGUE_PATTERNS):
        return RouteDecision(
            route=Route.clarify, confidence=RULE_CONFIDENCE, decided_by="rules", reason="vague"
        )
    for route, patterns in ROUTE_RULES:
        for pattern in patterns:
            if pattern.search(text):
                return RouteDecision(
                    route=route,
                    confidence=RULE_CONFIDENCE,
                    decided_by="rules",
                    reason=f"matched /{pattern.pattern[:40]}/",
                )
    return None
