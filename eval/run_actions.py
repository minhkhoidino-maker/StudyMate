"""Chat actions (CHT-02, ADR 0008): does the chat read which change a message asks for?

    python -m eval.run_actions --label rules --no-ai   # rules only, no AI call
    python -m eval.run_actions --label ai              # rules, then the AI for unclear messages

Each case is read by the same code the chat uses (planner.chat_actions): rules first, the LLM
only when the message has action words but no rule is sure. Scores the op (task_done,
task_deadline, ..., or null for "not an action").
Writes eval/results/chat-actions-<date>-<label>.json.
Never edit result files by hand.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

from eval import configure_console
from src.ai.llm import get_llm
from src.core.config import get_settings
from src.planner.chat_actions import detect_intent, intent_with_llm, looks_like_action
from src.planner.service import local_now

CASES = Path(__file__).parent / "cases" / "chat_actions.jsonl"
RESULTS = Path(__file__).parent / "results"


def evaluate(use_ai: bool) -> dict:
    """Read every case; returns the summary and one row per case."""
    cases = [json.loads(x) for x in CASES.read_text(encoding="utf-8").splitlines() if x.strip()]
    now = local_now()
    rows = []
    for case in cases:
        llm = get_llm()
        intent = detect_intent(case["text"], now)
        decided_by = "rules" if intent else "none"
        if intent is None and use_ai and looks_like_action(case["text"]):
            intent = intent_with_llm(llm, case["text"], now, case["lang"])
            decided_by = "ai"
        got = intent.op.value if intent and intent.op else None
        rows.append(
            {
                "id": case["id"],
                "text": case["text"],
                "expected": case["op"],
                "got": got,
                "passed": got == case["op"],
                "decided_by": decided_by,
                "llm_calls": llm.calls,
            }
        )
    negatives = [r for r in rows if r["expected"] is None]
    return {
        "provider": get_settings().LLM_PROVIDER if use_ai else "none",
        "use_ai": use_ai,
        "accuracy": round(sum(r["passed"] for r in rows) / len(rows), 3),
        "false_actions": sum(r["got"] is not None for r in negatives),
        "llm_calls": sum(r["llm_calls"] for r in rows),
        "rows": rows,
    }


def main() -> None:
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run")
    parser.add_argument("--no-ai", action="store_true")
    args = parser.parse_args()
    result = evaluate(use_ai=not args.no_ai)
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"chat-actions-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"provider={result['provider']} accuracy={result['accuracy']} "
        f"false_actions={result['false_actions']} llm_calls={result['llm_calls']}"
    )
    for row in result["rows"]:
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"  {mark} {row['id']} {row['decided_by']:<5} {row['expected']} -> {row['got']}")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
