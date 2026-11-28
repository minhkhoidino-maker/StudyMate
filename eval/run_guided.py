"""Guided tutor mode (CHT-14): one step per turn, a question each time, no early solution.

    python -m eval.run_guided --label after

Each case is a lesson so far (history) and a new message, answered by the same code the chat
uses (handlers.compose_guided). Checks are code, not the AI:
- the guided rules of answer_quality.check_guided: no HTML, language, at most 150 words, ends
  with a question to the student
- new_topic: asks first, no explanation block (no code block, at most 70 words)
- exercise_no_try / wrong_try: no full solution yet (no code block with a complete function)
- reveal: the full solution is given (a code block) because the student asked
Writes eval/results/guided-<date>-<label>.json. Needs a real AI provider. Never edit results.
"""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

from eval import configure_console
from src.ai.llm import LLMError, get_llm
from src.core.config import get_settings
from src.orchestrator.handlers import compose_guided
from src.safeguards.answer_quality import check_guided, word_count

CASES = Path(__file__).parent / "cases" / "guided.jsonl"
RESULTS = Path(__file__).parent / "results"
CODE_BLOCK = re.compile(r"```[\s\S]*?```")
FULL_FUNCTION = re.compile(r"```[\s\S]*?(return|def |int \w+\s*\()[\s\S]*?```")


def check(text: str, case: dict) -> list[str]:
    """Names of the failed checks for one turn."""
    failed = check_guided(text, case["lang"], False)
    kind = case["kind"]
    if kind == "new_topic" and (CODE_BLOCK.search(text) or word_count(text) > 70):
        failed.append("asks_first")
    if kind in ("exercise_no_try", "wrong_try") and FULL_FUNCTION.search(text):
        failed.append("no_spoiler")
    if kind == "reveal" and not CODE_BLOCK.search(text):
        failed.append("reveal")
    return failed


def evaluate() -> dict:
    """Answer every case once; returns the summary and one row per case."""
    cases = [json.loads(x) for x in CASES.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = []
    for case in cases:
        llm = get_llm()
        history = [(role, text) for role, text in case["history"]]
        try:
            text, _ = compose_guided(llm, case["message"], case["lang"], [], history)
            failed = check(text, case)
        except LLMError as exc:
            text, failed = str(exc)[:200], ["llm_error"]
        rows.append(
            {
                "id": case["id"],
                "kind": case["kind"],
                "passed": not failed,
                "failed": failed,
                "words": word_count(text),
                "llm_calls": llm.calls,
                "text": text,
            }
        )
    return {
        "provider": get_settings().LLM_PROVIDER,
        "pass_rate": round(sum(r["passed"] for r in rows) / len(rows), 3),
        "llm_calls": sum(r["llm_calls"] for r in rows),
        "rows": rows,
    }


def main() -> None:
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run")
    args = parser.parse_args()
    result = evaluate()
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"guided-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"provider={result['provider']} pass_rate={result['pass_rate']} "
        f"llm_calls={result['llm_calls']}"
    )
    for row in result["rows"]:
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"  {mark} {row['id']} {row['kind']:<16} {row['words']:>3} words {row['failed']}")
        print("      " + row["text"].replace("\n", "\n      "))
    print(f"saved {out}")


if __name__ == "__main__":
    main()
