"""Short answers graded like a person (EXM-09).

    python -m eval.run_grading --label after
    python -m eval.run_grading --label before --rules-first

`eval/cases/short_answer.jsonl` holds the 23 answers of the Evaluation Pack (appendix A) with the
credit Khoa gave each one by hand. The answers were written by an AI, on purpose with reversed and
reworded ones. The reference answers were written later for this script, so its results are not
the same run as the numbers in the Evaluation Pack.

`--rules-first` repeats the grading used until 2026-12-26 (key words decide the clear cases), to
compare both on the same day. A serious error = the app and the person are a whole point apart.
Needs a real AI provider: a run where the AI did not answer is reported as such, never as a result.
Writes eval/results/grading-<date>-<label>.json. Never edit results.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

from eval import configure_console
from src.core.config import get_settings
from src.exams import grading
from src.exams.service import grade_short_answer
from src.models.schemas import GradedBy, Question, QuestionType

CASES = Path(__file__).parent / "cases" / "short_answer.jsonl"
RESULTS = Path(__file__).parent / "results"


def grade(case: dict, rules_first: bool) -> dict:
    """One case graded by the app's own function."""
    by, credit = None, None
    if rules_first:
        credit, _ = grading.rule_grade(case["reference"], case["answer"])
        by = GradedBy.rules
    if credit is None:
        question = Question(
            id=1,
            exam_id=1,
            position=0,
            type=QuestionType.short_answer,
            text=case["question"],
            correct_answer=case["reference"],
            explanation="",
            source_chunk_id=None,
        )
        graded = grade_short_answer(question, case["answer"])
        credit, by = graded.credit, graded.graded_by
    return {"id": case["id"], "human": case["human"], "app": credit, "graded_by": by.value}


def summary(rows: list[dict]) -> dict:
    """Agreement, serious errors and who graded."""
    same = sum(r["app"] == r["human"] for r in rows)
    return {
        "cases": len(rows),
        "same": same,
        "agreement": round(same / len(rows), 3),
        "serious_errors": sum(abs(r["app"] - r["human"]) >= 1 for r in rows),
        "ai_answers": sum(r["graded_by"] == GradedBy.ai.value for r in rows),
        "ai_failures": sum(r["graded_by"] == GradedBy.fallback.value for r in rows),
    }


def main() -> None:
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--label", required=True)
    parser.add_argument("--rules-first", action="store_true")
    args = parser.parse_args()
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line]
    rows = [grade(case, args.rules_first) for case in cases]
    result = summary(rows)
    for row in rows:
        mark = " " if row["app"] == row["human"] else "x"
        print(f"{mark} {row['id']} person {row['human']} app {row['app']} ({row['graded_by']})")
    print(result)
    if result["ai_failures"]:
        print("The AI did not answer every case: not a valid measurement, nothing was saved.")
        raise SystemExit(1)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    path = RESULTS / f"grading-{stamp}-{args.label}.json"
    provider = get_settings().LLM_PROVIDER
    report = {"provider": provider, "rules_first": args.rules_first, **result, "rows": rows}
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
