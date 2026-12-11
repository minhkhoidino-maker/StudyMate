"""A08 weak-point detection (v2 WP07), pure functions. A topic is the asset a question comes from.

Two numbers per topic (docs/v2/04 Algorithms/A08 Weak-point detection.md and the build plan):
- `p_mastered` (BKT): how likely the student knows the topic. It decides weak and strong.
- `ability` (Elo), next to each question's difficulty: how likely the next answer is right. It is
  used to spot lucky answers and to choose questions of the right difficulty.
`src/exams/mastery.py` (mean of the last 10 answers) stays for topics that are only a name, and is
the baseline in the benchmark.
"""

from datetime import datetime
from math import exp

from src.models.schemas import Certainty, QuestionType
from src.practice.luck import CHANCE

PRIOR = 0.3  # BKT: known before the first answer
LEARN = 0.1  # learned from one answer and its feedback
SLIP, SLIP_SURE = 0.1, 0.03  # wrong although known; a sure mistake is rarely a slip
GUESS_TYPED = 0.05
K, K_SHRINK, K_ITEM = 0.4, 0.05, 0.2
K_SURE_WRONG = 1.5
HALF_LIFE = 21  # days
WEAK_BELOW, STRONG_ABOVE = 0.7, 0.9
MIN_ANSWERS = 3


def expected_success(ability: float, difficulty: float) -> float:
    """Chance of a right answer (Rasch / Elo)."""
    return 1 / (1 + exp(difficulty - ability))


def elo_update(
    ability: float,
    difficulty: float,
    credit: float,
    answers: int,
    weight: float = 1.0,
    certainty: Certainty | None = None,
) -> tuple[float, float]:
    """(ability, question difficulty) after one answer; both learn from the surprise."""
    surprise = (credit - expected_success(ability, difficulty)) * weight
    step = K / (1 + K_SHRINK * answers)
    if certainty == Certainty.sure and credit < 0.5:
        step *= K_SURE_WRONG
    return ability + step * surprise, difficulty - K_ITEM * surprise


def bkt_update(
    known: float,
    credit: float,
    qtype: QuestionType,
    weight: float = 1.0,
    certainty: Certainty | None = None,
) -> float:
    """Chance that the topic is known after one answer. Partial credit lies between the right and
    the wrong case; `weight` (A21) is how much the answer counts, 0 = not at all."""
    guess = CHANCE.get(qtype, GUESS_TYPED)
    slip = SLIP_SURE if certainty == Certainty.sure else SLIP
    right = known * (1 - slip) / (known * (1 - slip) + (1 - known) * guess)
    wrong = known * slip / (known * slip + (1 - known) * (1 - guess))
    after = credit * right + (1 - credit) * wrong
    after += (1 - after) * LEARN
    return known + weight * (after - known)


def current(known: float, last_seen: datetime | None, now: datetime) -> float:
    """Mastery today: what is not practised fades back toward the prior."""
    days = max(0.0, (now - last_seen).total_seconds() / 86400) if last_seen else 0.0
    return known if known <= PRIOR else PRIOR + (known - PRIOR) * 0.5 ** (days / HALF_LIFE)


def is_weak(known: float, answers: int) -> bool:
    """Weak from the answers themselves. Time alone never makes a topic weak: bringing old
    knowledge back is the job of spaced repetition (A14)."""
    return answers >= MIN_ANSWERS and known < WEAK_BELOW


def is_strong(known: float, answers: int) -> bool:
    """Known for sure, for now."""
    return answers >= MIN_ANSWERS and known > STRONG_ABOVE


def review_first(topic: int, weak: set[int], needs: dict[int, list[int]]) -> int | None:
    """The weak topic to review before `topic`: follow the prerequisite arrows (`needs`) down to
    the deepest weak one. None when nothing it builds on is weak."""
    found, seen, todo = None, {topic}, [topic]
    while todo:
        layer = [n for t in todo for n in sorted(needs.get(t, [])) if n in weak and n not in seen]
        seen.update(layer)
        found, todo = (layer[0] if layer else found), layer
    return found


def confidence(answers: int) -> float:
    """More answers on the topic, more sure."""
    return answers / (answers + 5)
