"""Two small before/after checks for prompt changes (CHT-14, EXM-24). Run from the project root:

    python -m eval.run_cards general --label after-followups
    python -m eval.run_cards essay --label after-followups

general: four study questions with no files go through handlers.compose_answer (the
general_question card) and are scored by safeguards.answer_quality.check_answer at the normal level
(structure, check question, length, language, math not code).
essay: three answers go through exams.service.grade_essay (the exam_grade_essay card alone) and
count as passed when the AI graded them (not the key-word fallback) and the check accepted it.
Writes eval/results/general-<date>-<label>.json or essay-grade-<date>-<label>.json. Needs a real
AI provider. Never edit result files by hand.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

from eval import configure_console
from src.ai.llm import LLMError, get_llm
from src.core.config import get_settings
from src.models.schemas import GradedBy, Question, RubricCriterion
from src.orchestrator.handlers import compose_answer
from src.safeguards.answer_quality import check_answer

RESULTS = Path(__file__).parent / "results"

GENERAL = [
    ("G-01", "vi", "Con trỏ là gì?"),
    ("G-02", "vi", "Đạo hàm là gì?"),
    ("G-03", "en", "What is a derivative?"),
    ("G-04", "en", "What is a hash collision?"),
]
ESSAY = [
    (
        "E-01",
        "en",
        "Explain recursion and why it needs a base case.",
        "A function calls itself on a smaller input and stops at a base case.",
        "Recursion is when a function calls itself. It needs a base case or it loops forever.",
    ),
    (
        "E-02",
        "en",
        "Explain why binary search needs a sorted array.",
        "Binary search halves the range by comparing the middle element, which only works when "
        "the order tells which half can hold the target.",
        "It checks the middle and throws away half. If the array is not sorted you could throw "
        "away the half that holds the value.",
    ),
    (
        "E-03",
        "vi",
        "Giải thích cách bảng băm xử lý va chạm.",
        "Va chạm xảy ra khi hai khóa cùng chỉ số; xử lý bằng chaining hoặc open addressing.",
        "Mình không nhớ.",
    ),
]


def run_general() -> dict:
    rows = []
    for rid, lang, question in GENERAL:
        llm = get_llm()
        try:
            text, _ = compose_answer(llm, question, "normal", lang, [])
            failed, error = check_answer(text, "normal", lang, False), ""
        except LLMError as exc:
            text, failed, error = "", ["llm_error"], str(exc)[:200]
        rows.append(
            {
                "id": rid,
                "passed": not failed,
                "failed": failed,
                "calls": llm.calls,
                "error": error,
                "text": text,
            }
        )
    return {"prompt": "general_question (compose_answer, hits=[])", "rows": rows}


def run_essay() -> dict:
    from src.exams.service import grade_essay

    rows = []
    for rid, _lang, text, model, answer in ESSAY:
        question = Question(
            id=1,
            exam_id=1,
            position=0,
            type="essay",
            text=text,
            correct_answer=model,
            explanation="",
            topic="",
            source_chunk_id=0,
            rubric=[RubricCriterion(name="Correct and complete", weight=100)],
        )
        try:
            graded = grade_essay(question, answer)
            ok = graded.graded_by == GradedBy.ai
            failed = [] if ok else ["not_graded_by_ai"]
            detail = graded.model_dump(mode="json", exclude={"answer"})
        except Exception as exc:  # noqa: BLE001 - a quota error is a result, not a crash
            failed, detail = ["llm_error"], {"error": str(exc)[:200]}
        rows.append(
            {
                "id": rid,
                "passed": not failed,
                "failed": failed,
                "grade": detail,
            }
        )
    return {"prompt": "exam_grade_essay (card only)", "use_card": True, "rows": rows}


def main() -> None:
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["general", "essay"])
    parser.add_argument("--label", default="run")
    args = parser.parse_args()
    result = run_general() if args.what == "general" else run_essay()
    rows = result["rows"]
    result = {
        "provider": get_settings().LLM_PROVIDER,
        **result,
        "pass_rate": round(sum(r["passed"] for r in rows) / len(rows), 3),
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    prefix = "general" if args.what == "general" else "essay-grade"
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{prefix}-{datetime.now():%Y%m%d}-{args.label}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"provider={result['provider']} pass_rate={result['pass_rate']}")
    for row in rows:
        print(f"  {'PASS' if row['passed'] else 'FAIL'} {row['id']} {row['failed']}")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
