"""Benchmark of A07 question generation (v2 WP08) against the old rule builder.

Usage: python -m eval.v2.a07_questions [--show]     (no AI, no network, no database)

Both make 12 questions (multiple choice, true/false, fill-in) from each of 4 notes. A rater marked
every question once as good or bad in `data/a07_ratings.jsonl`; `--show` prints the questions that
have no mark yet. Good = clear, the key is right, and it asks about something worth knowing."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

from src.exams import checks, fallback, generator
from src.models.schemas import QuestionType

DATA = Path(__file__).parent / "cases"
TYPES = [QuestionType.multiple_choice, QuestionType.true_false, QuestionType.fill_blank]
COUNT = 12


def _load(name: str) -> list[dict]:
    path = DATA / name
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def old(note: dict) -> list:
    """The v1 builder (until WP08 only the fallback when the AI was down)."""
    return fallback.build_questions([(1, note["text"])], COUNT, TYPES)


def new(note: dict) -> list:
    """A07."""
    content = {"format": "text", "markdown": note["text"]}
    asset = SimpleNamespace(
        id=1, book_id=1, title=note["title"], content=content, measure={"difficulty": 0.5}
    )
    return generator.choose(generator.candidates([asset], COUNT, TYPES, 1), COUNT, TYPES)


def _key(method: str, q) -> tuple:
    return method, q.text, q.correct_answer, "|".join(q.options)


def main() -> None:
    """Print the results table, or the unrated questions."""
    marks = {
        (m["method"], m["text"], m["answer"], m["options"]): m for m in _load("a07_ratings.jsonl")
    }
    missing = 0
    print("| Method | Language | Questions made (of 24) | Pass the checks | Rated good |")
    print("|---|---|---|---|---|")
    for method, make in (("old", old), ("A07", new)):
        for lang in ("vi", "en"):
            made = good = passed = 0
            for note in _load("a07_notes.jsonl"):
                if note["lang"] != lang:
                    continue
                for q in make(note):
                    made += 1
                    probe = fallback.GeneratedQuestion(
                        type=q.type, text=q.text, options=q.options, explanation="", topic="",
                        correct_answer=q.correct_answer, source_chunk_id=1,
                    )  # fmt: skip
                    passed += not checks.structure_problem(probe)
                    mark = marks.get(_key(method, q))
                    good += bool(mark and mark["good"])
                    if mark is None:
                        missing += 1
                        if "--show" in sys.argv:
                            row = dict(
                                zip(
                                    ("method", "text", "answer", "options"),
                                    _key(method, q),
                                    strict=True,
                                )
                            )
                            print(json.dumps(row, ensure_ascii=False), file=sys.stderr)
            print(f"| {method} | {lang} | {made} | {passed}/{made} | {good}/{made} |")
    if missing:
        print(f"\n{missing} questions have no rating (run with --show)")


if __name__ == "__main__":
    main()
