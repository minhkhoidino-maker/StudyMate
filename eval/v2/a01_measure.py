"""Benchmark of A01 difficulty and A21 "is it real" (v2 WP06), on small hand-written sets.

Usage: python -m eval.v2.a01_measure     (no AI, no network, no database)

Difficulty: Spearman rank correlation with the intended level 1–5, next to two simple baselines.
Effort: fake notes caught, and real notes wrongly called fake."""

import json
from pathlib import Path

from src.books.effort import effort_factor
from src.books.measure import DIFFICULTY_CUTS, difficulty_of, features, level_of

DATA = Path(__file__).parent / "cases"


def _load(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines()]


def _ranks(values: list[float]) -> list[float]:
    order = sorted(values)
    return [order.index(v) + (order.count(v) - 1) / 2 for v in values]


def spearman(one: list[float], two: list[float]) -> float:
    """Rank correlation, ties share their mean rank."""
    a, b = _ranks(one), _ranks(two)
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    top = sum((x - ma) * (y - mb) for x, y in zip(a, b, strict=True))
    under = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
    return top / under if under else 0.0


def main() -> None:
    """Print both tables (A01, A21)."""
    notes = _load("a01_notes.jsonl")
    methods = {
        "A01 difficulty": difficulty_of,
        "Baseline: words per sentence": lambda t: features(t)["sentence"],
        "Baseline: number of words": lambda t: float(len(t.split())),
    }
    print("| Method | Vietnamese | English | All |\n|---|---|---|---|")
    for name, score in methods.items():
        cells = []
        for lang in ("vi", "en", None):
            chosen = [n for n in notes if lang in (None, n["lang"])]
            rho = spearman([score(n["text"]) for n in chosen], [n["hard"] for n in chosen])
            cells.append(f"{rho:.2f}")
        print(f"| {name} | {' | '.join(cells)} |")
    gaps = [abs(level_of(difficulty_of(n["text"]), DIFFICULTY_CUTS) - n["hard"]) for n in notes]
    near = sum(gap <= 1 for gap in gaps)
    print(f"\nLevel exactly right {gaps.count(0)}/{len(gaps)}, at most one off {near}/{len(gaps)}")

    items = _load("a21_assets.jsonl")
    verdicts = [(item, effort_factor(item["text"])) for item in items]
    fakes = [factor == 0 for item, (factor, _) in verdicts if item["fake"]]
    reals = [factor == 0 for item, (factor, _) in verdicts if not item["fake"]]
    wrong = f"real notes called fake {sum(reals)}/{len(reals)}"
    print(f"\nFake notes caught {sum(fakes)}/{len(fakes)}, {wrong}")
    for item, (factor, why) in verdicts:
        if item["fake"] != (factor == 0):
            print(f"- {'missed' if item['fake'] else 'wrong'} {why}: {item['text'][:70]}")


if __name__ == "__main__":
    main()
