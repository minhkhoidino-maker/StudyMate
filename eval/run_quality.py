"""Chat answer quality against the chat protocol's pass table (CHT-10). Run from the project root:

    python -m eval.run_quality --label before --no-protocol   # old prompts, no check, no rewrite
    python -m eval.run_quality --label after                  # protocol appended + one rewrite

Each case is answered by the same code the chat uses (handlers.compose_answer), with the case's
passages as sources, then scored by src/safeguards/answer_quality.check_answer. Writes
eval/results/chat-quality-<date>-<label>.json. Needs a real AI provider (the stub only echoes).
Never edit result files by hand.
"""

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from src.ai.llm import LLMError, get_llm
from src.core.config import get_settings
from src.models.schemas import SearchHit
from src.orchestrator.handlers import compose_answer
from src.safeguards.answer_quality import check_answer, word_count

CASES = Path(__file__).parent / "cases" / "chat_quality.jsonl"
RESULTS = Path(__file__).parent / "results"


def _hits(case: dict) -> list[SearchHit]:
    return [
        SearchHit(
            chunk_id=i + 1,
            file_id=1,
            file_name=s["file"],
            page=s["page"],
            snippet=s["text"],
            score=0.9,
        )
        for i, s in enumerate(case["sources"])
    ]


def evaluate(protocol: bool) -> dict:
    """Answer every case and score it; returns the summary and one row per case."""
    cases = [json.loads(x) for x in CASES.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = []
    for case in cases:
        llm = get_llm()
        hits = _hits(case)
        try:
            text, _ = compose_answer(
                llm, case["question"], case["level"], case["lang"], hits, protocol=protocol
            )
            failed = check_answer(text, case["level"], case["lang"], bool(hits))
            error = ""
        except LLMError as exc:
            text, failed, error = "", ["llm_error"], str(exc)[:200]
        rows.append(
            {
                "id": case["id"],
                "level": case["level"],
                "lang": case["lang"],
                "passed": not failed,
                "failed": failed,
                "words": word_count(text),
                "llm_calls": llm.calls,
                "error": error,
                "answer": text,
            }
        )
    by_level: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        by_level[row["level"]].append(row["passed"])
    return {
        "provider": get_settings().LLM_PROVIDER,
        "protocol": protocol,
        "pass_rate": round(sum(r["passed"] for r in rows) / len(rows), 3),
        "by_level": {k: round(sum(v) / len(v), 3) for k, v in by_level.items()},
        "rule_failures": dict(Counter(rule for r in rows for rule in r["failed"])),
        "llm_calls": sum(r["llm_calls"] for r in rows),
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run")
    parser.add_argument("--no-protocol", action="store_true")
    args = parser.parse_args()
    result = evaluate(protocol=not args.no_protocol)
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"chat-quality-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"provider={result['provider']} protocol={result['protocol']} "
        f"pass_rate={result['pass_rate']} llm_calls={result['llm_calls']}"
    )
    print(f"by_level={result['by_level']}")
    print(f"rule_failures={result['rule_failures']}")
    for row in result["rows"]:
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"  {mark} {row['id']} {row['level']:<10} {row['words']:>4} words {row['failed']}")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
