"""Benchmark of A15 star rules and A04 milestones (v2 WP09) with simulated students.

Usage: python -m eval.v2.a15_personas [--seed 1]     (no AI, no network, no database)

Each persona studies 30 days (200 students each) and goes through the real rules of
`src/progress/star_rules.py`. It checks the order of the personas, that farming does not pay, and
prints the levels for `milestones.BASE_DAY` / `BASE_WEEK`."""

import argparse
import random
from statistics import mean

from src.models.schemas import AnswerFlag, Certainty, QuestionType, StarAction, StarLabel
from src.practice import luck
from src.progress import milestones as a04
from src.progress import star_rules as a15

DAYS, STUDENTS = 30, 200
HONEST = ("light", "normal", "focused", "cramming")
# study = chance to study on a day, the other numbers are ranges per study day. All invented.
PERSONAS = {
    "light": {
        "study": 0.35, "missions": (0, 1), "answers": (0, 10), "notes": (0, 1),
        "minutes": (0.5, 2), "skill": 0.6, "exam": 0.1,
    },
    "normal": {
        "study": 0.7, "missions": (1, 2), "answers": (5, 15), "notes": (0, 1),
        "minutes": (1, 4), "skill": 0.65, "exam": 0.2,
    },
    "focused": {
        "study": 0.9, "missions": (2, 3), "answers": (10, 30), "notes": (0, 2),
        "minutes": (2, 6), "skill": 0.75, "exam": 0.3,
    },
    "cramming": {
        "study": 0.1, "missions": (0, 1), "answers": (0, 10), "notes": (0, 1),
        "minutes": (0.5, 2), "skill": 0.55, "exam": 0.1,
    },
}  # fmt: skip
CRAM_FROM = 25  # the last five days
CRAM = PERSONAS["focused"] | {"study": 1.0, "answers": (30, 70), "skill": 0.6, "exam": 0.8}


def _answer(rng: random.Random, skill: float) -> float:
    """Stars of one honest answer, before the cap."""
    level = rng.choice((2, 3, 3, 4))
    if rng.random() > skill:
        return 0.0
    certainty = Certainty.sure if rng.random() < 0.8 else Certainty.not_sure
    _, weight = luck.judge(1, certainty, QuestionType.multiple_choice, time_ms=20_000, usual_s=20)
    return a15.answer_stars(level, 1, weight)


def honest_day(rng: random.Random, habit: dict) -> float:
    """One day of a student who really studies."""
    if rng.random() > habit["study"]:
        return 0.0
    today: dict[StarAction, float] = {}

    def give(action: StarAction, amount: float) -> None:
        today[action] = today.get(action, 0) + a15.capped(action, amount, today)

    for _ in range(rng.randint(*habit["missions"])):
        give(StarAction.mission_done, a15.SESSION_BASE)
    for _ in range(rng.randint(*habit["notes"])):
        minutes = rng.uniform(*habit["minutes"])
        worth = a15.growth_stars(minutes, int(minutes * 150), 0, 0, 1, 0)
        give(StarAction.asset_created, worth)
    for _ in range(rng.randint(*habit["answers"])):
        give(StarAction.answer_correct, _answer(rng, habit["skill"]))
    if rng.random() < habit["exam"]:
        score = 100 * mean(rng.random() < habit["skill"] for _ in range(10))
        give(StarAction.exam_finished, a15.exam_stars(9, score, 10))
        for _ in range(int(score / 10)):
            give(StarAction.answer_correct, a15.answer_stars(3, 1, 1))
    return sum(today.values())


def farming_day(rng: random.Random) -> float:
    """One day of farming: 20 pasted or copied notes, 200 answers clicked in a second, the same
    exam ten times, and every planned mission ticked without studying."""
    today: dict[StarAction, float] = {}

    def give(action: StarAction, amount: float) -> None:
        today[action] = today.get(action, 0) + a15.capped(action, amount, today)

    for n in range(20):
        effort = 0.3 if n % 2 else 0.0  # pasted / a copy of the last one (A21 part 1)
        give(StarAction.asset_created, a15.growth_stars(4, 600, 0, 0, effort, 0))
    for _ in range(200):
        right = rng.random() < 0.25
        flags, weight = luck.judge(
            float(right), Certainty.sure, QuestionType.multiple_choice, time_ms=800, usual_s=20
        )
        if right and AnswerFlag.rapid_guess not in flags:
            give(StarAction.answer_correct, a15.answer_stars(3, 1, weight))
    give(StarAction.exam_finished, a15.exam_stars(9, 25, 0))  # no real answer in it
    for _ in range(3):
        give(StarAction.mission_done, a15.SESSION_BASE)
    return sum(today.values())


def simulate(seed: int) -> dict[str, list[list[float]]]:
    """Persona -> one list of daily stars per student."""
    rng = random.Random(seed)
    found: dict[str, list[list[float]]] = {"farming": []}
    for name, habit in PERSONAS.items():
        found[name] = [
            [
                honest_day(rng, CRAM if name == "cramming" and day >= CRAM_FROM else habit)
                for day in range(DAYS)
            ]
            for _ in range(STUDENTS)
        ]
    found["farming"] = [[farming_day(rng) for _ in range(DAYS)] for _ in range(STUDENTS)]
    return found


def _weeks(days: list[float]) -> list[float]:
    return [sum(days[n : n + 7]) for n in range(0, 28, 7)]


def base_levels(found: dict[str, list[list[float]]]) -> tuple[list[float], list[float]]:
    """The percentiles of the honest personas' active days and weeks (A04 cold start)."""
    days = [x for name in HONEST for one in found[name] for x in one if x]
    weeks = [x for name in HONEST for one in found[name] for x in _weeks(one) if x]
    return (
        [a04.percentile(days, cut) for cut in a04.CUTS],
        [a04.percentile(weeks, cut) for cut in a04.CUTS],
    )


def main() -> None:
    """Print stars per persona, the labels they get, and the general levels."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    found = simulate(parser.parse_args().seed)
    names = [label.value for label in StarLabel]
    print(f"| Persona | Stars in {DAYS} days | Median study day | {' | '.join(names)} |")
    print("|---|---|---|" + "---|" * len(names))
    for name, students in found.items():
        active = [x for one in students for x in one if x]
        labels = [a04.label(x, a04.BASE_DAY).value for x in active]
        shares = " | ".join(f"{labels.count(one) / len(labels):.0%}" for one in names)
        total = mean(sum(one) for one in students)
        print(f"| {name} | {total:.0f} | {a04.percentile(active, 0.5):.1f} | {shares} |")
    day, week = base_levels(found)
    print("\nday levels ", [round(x, 1) for x in day], "in use", a04.BASE_DAY)
    print("week levels", [round(x, 1) for x in week], "in use", a04.BASE_WEEK)


if __name__ == "__main__":
    main()
