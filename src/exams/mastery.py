"""Topic levels from the answer history (EXM-20, PRG-05). Pure functions: no DB, no AI.

A topic's level is the mean credit of its latest answers, so one bad attempt long ago does not
keep a topic "weak" forever, and a topic only counts as known when the recent answers say so.
"""

from src.exams.grading import normalize

RECENT = 10  # latest answers per topic that count
WEAK_BELOW = 0.7  # a topic under this level is weak


def topic_key(topic: str) -> str:
    """One key for spellings of the same topic, e.g. "Đệ quy" and "de quy" (EXM-20)."""
    return normalize(topic) or "general"


def topic_levels(history: list[tuple[str, float]]) -> dict[str, tuple[float, int]]:
    """Level per topic from (topic, credit) pairs given oldest first (EXM-20, PRG-05).

    Returns {topic_key: (credit summed over the latest RECENT answers, how many that was)}.
    """
    credits: dict[str, list[float]] = {}
    for topic, credit in history:
        credits.setdefault(topic_key(topic), []).append(credit)
    return {key: (sum(values[-RECENT:]), len(values[-RECENT:])) for key, values in credits.items()}


def level(entry: tuple[float, int]) -> float:
    """Share of credit earned, 0..1 (EXM-20)."""
    credit, answers = entry
    return credit / answers if answers else 0.0


def weak_topics(levels: dict[str, tuple[float, int]]) -> list[str]:
    """Topic keys under WEAK_BELOW, weakest first (EXM-20)."""
    weak = [key for key, entry in levels.items() if level(entry) < WEAK_BELOW]
    return sorted(weak, key=lambda key: (level(levels[key]), key))


def review_order(
    questions: list[tuple[int, str]],
    last: dict[int, tuple[float, bool | None, int]],
    levels: dict[str, tuple[float, int]],
) -> list[int]:
    """Order question ids for a weak-topic exam (EXM-20).

    `questions` are (id, topic_key); `last` maps a question id to its latest answer as
    (credit, sure, position in the history). Misconceptions come first (sure but wrong), then
    other wrong answers, then questions never answered, then right ones. Inside a group the
    weakest topic leads and the question seen longest ago comes before a recent one.
    """

    def rank(item: tuple[int, str]) -> tuple[int, float, int, int]:
        question_id, key = item
        seen = last.get(question_id)
        if seen is None:
            group, when = 2, -1
        else:
            credit, sure, when = seen
            group = 3 if credit == 1 else 0 if sure else 1
        return group, level(levels.get(key, (0.0, 0))), when, question_id

    return [question_id for question_id, _ in sorted(questions, key=rank)]
