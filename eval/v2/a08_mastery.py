"""Benchmark of A08 weak-point detection and A21 luck checks (v2 WP07) on simulated learners.

Usage: python -m eval.v2.a08_mastery     (no AI, no network, no database)

The simulated student is none of the three models below: a skill on a scale that grows with practice
and fades with days, questions of different difficulty, guessing, slips, rushed answers, and an
often wrong idea of how sure they are. Before every answer each model predicts it; then, after the
last answer, each says whether the topic is weak. Real answer logs do not exist yet."""

import random
from datetime import UTC, datetime, timedelta
from math import exp, log

from src.models.schemas import AnswerFlag, Certainty, QuestionType
from src.practice import mastery
from src.practice.luck import CHANCE, judge

SEED, LEARNERS, TOPICS, ANSWERS, ITEMS = 2026, 300, 4, 20, 40
TYPES = [QuestionType.multiple_choice, QuestionType.true_false, QuestionType.short_answer]
START = datetime(2026, 12, 1, tzinfo=UTC)


def _chance(skill: float, hard: float, guess: float) -> float:
    return guess + (0.95 - guess) / (1 + exp(1.3 * (hard - skill)))


def _auc(pairs: list[tuple[float, bool]]) -> float:
    """Chance that a right answer was given a higher prediction than a wrong one."""
    ranked = sorted(pairs, key=lambda p: p[0])
    rank, total, i = 1, 0.0, 0
    while i < len(ranked):
        j = i
        while j < len(ranked) and ranked[j][0] == ranked[i][0]:
            j += 1
        total += sum(right for _, right in ranked[i:j]) * (rank + (j - i - 1) / 2)
        rank, i = rank + j - i, j
    good = sum(right for _, right in pairs)
    return (total - good * (good + 1) / 2) / (good * (len(pairs) - good))


def simulate(shared_items: bool) -> tuple[dict, dict, dict]:
    """(predictions per model, weak verdicts per model, follow-ups after a right answer)."""
    rng = random.Random(SEED)
    predicted: dict[str, list] = {"mean of 10": [], "Elo": [], "BKT": [], "BKT without A21": []}
    verdicts: dict[str, list] = {"mean of 10": [], "BKT": [], "BKT without A21": []}
    follow: dict[str, list] = {"maybe luck": [], "no flag": []}
    items = [[rng.gauss(0, 1) for _ in range(ITEMS)] for _ in range(TOPICS)]
    learned = [[0.0] * ITEMS for _ in range(TOPICS)]
    for _ in range(LEARNERS):
        for topic in range(TOPICS):
            skill, now, seen = rng.gauss(-0.3, 1.2), START, None
            credits: list[float] = []
            ability, known, plain, n, kept = 0.0, mastery.PRIOR, mastery.PRIOR, 0, None
            for _ in range(ANSWERS):
                days = rng.choice([0, 0, 0, 1, 2, 7])
                now += timedelta(days=days)
                skill -= 0.03 * days
                number, qtype = rng.randrange(ITEMS), rng.choice(TYPES)
                guess = CHANCE.get(qtype, 0.02)
                hard = items[topic][number] if shared_items else rng.gauss(0, 1)
                believed = learned[topic][number] if shared_items else 0.0
                truth = _chance(skill, hard, guess)
                rushed = rng.random() < 0.06
                right = rng.random() < (max(guess, 0.02) if rushed else truth)
                feels = truth + rng.gauss(0, 0.25)
                sure = Certainty.sure if feels > 0.6 else Certainty.not_sure
                expected = mastery.expected_success(ability, believed)
                if not rushed:
                    floor = max(guess, mastery.GUESS_TYPED)
                    today = mastery.current(known, seen, now)
                    for name, p in (
                        ("mean of 10", (sum(credits[-10:]) + 1) / (len(credits[-10:]) + 2)),
                        ("Elo", expected),
                        ("BKT", today * 0.9 + (1 - today) * floor),
                        ("BKT without A21", plain * 0.9 + (1 - plain) * floor),
                    ):
                        predicted[name].append((p, right))
                    if kept is not None:
                        follow[kept].append(right)
                flags, weight = judge(
                    float(right),
                    sure,
                    qtype,
                    time_ms=1500 if rushed else 20_000,
                    usual_s=20,
                    expected=expected if n >= mastery.MIN_ANSWERS else None,
                )
                credits.append(float(right))
                plain = mastery.bkt_update(plain, float(right), qtype)
                kept = None
                if weight:
                    if right:
                        kept = "maybe luck" if AnswerFlag.maybe_luck in flags else "no flag"
                    ability, moved = mastery.elo_update(
                        ability, believed, float(right), n, weight, sure
                    )
                    known = mastery.bkt_update(known, float(right), qtype, weight, sure)
                    if shared_items:
                        learned[topic][number] = moved
                    n, seen = n + 1, now
                skill += 0.08
            is_weak = _chance(skill, 0, 0) < 0.6  # cannot do 6 of 10 average questions, no guessing
            verdicts["mean of 10"].append((sum(credits[-10:]) / 10 < 0.7, is_weak))
            verdicts["BKT"].append((mastery.is_weak(known, n), is_weak))
            verdicts["BKT without A21"].append((plain < mastery.WEAK_BELOW, is_weak))
    return predicted, verdicts, follow


def main() -> None:
    """Print the tables of the report."""
    for shared in (True, False):
        predicted, verdicts, follow = simulate(shared)
        print(f"\n### Questions {'shared by all students' if shared else 'seen once'}\n")
        print("| Model | Log-loss | AUC |\n|---|---|---|")
        for name, pairs in predicted.items():
            loss = -sum(log(p if right else 1 - p) for p, right in pairs) / len(pairs)
            print(f"| {name} | {loss:.3f} | {_auc(pairs):.3f} |")
        base = sum(right for _, right in predicted["Elo"]) / len(predicted["Elo"])
        loss = -(base * log(base) + (1 - base) * log(1 - base))
        print(f"| always the average ({base:.0%}) | {loss:.3f} | 0.500 |")
        print("\n| Model | Weak topics found | Called weak and really weak | All right |")
        print("|---|---|---|---|")
        for name, pairs in verdicts.items():
            hit = sum(said and true for said, true in pairs)
            said, true = sum(s for s, _ in pairs), sum(t for _, t in pairs)
            same = sum(s == t for s, t in pairs) / len(pairs)
            print(f"| {name} | {hit / true:.0%} | {hit / said:.0%} | {same:.0%} |")
        rates = [f"{name} {sum(v) / len(v):.0%} (n={len(v)})" for name, v in follow.items()]
        print(f"\nNext answer right after a right answer: {', '.join(rates)}")


if __name__ == "__main__":
    main()
