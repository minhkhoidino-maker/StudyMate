"""Routing benchmark (R8). Run from the project root:

    python -m eval.run_eval                 # uses LLM_PROVIDER from .env (stub = rules only)
    python -m eval.run_eval --label after-fix

Writes eval/results/routing-<date>-<label>.json and prints a summary. Commit the result file
with the PR that changed routing, and quote before/after numbers in LOGBOOK.md. Never edit
result files by hand.
"""

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from eval import configure_console
from src.ai.llm import get_llm
from src.core.config import get_settings
from src.orchestrator.pipeline import route_request

CASES = Path(__file__).parent / "cases" / "routing.jsonl"
RESULTS = Path(__file__).parent / "results"


def load_cases(path: Path = CASES) -> list[dict]:
    """Read one JSON object per non-empty line."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def evaluate(cases: list[dict]) -> dict:
    """Route every case and compute accuracy, per-route recall/precision and a confusion map."""
    llm = get_llm()
    rows = []
    for case in cases:
        # "history": earlier [role, text] pairs, for a reply to what the assistant just asked
        history = [(role, text) for role, text in case.get("history", [])]
        decision = route_request(case["text"], None, llm, history=history or None)
        rows.append(
            {
                "id": case["id"],
                "lang": case["lang"],
                "category": case["category"],
                "expected": case["expected_route"],
                "got": decision.route.value,
                "decided_by": decision.decided_by,
                "ok": decision.route.value == case["expected_route"],
            }
        )
    expected = Counter(r["expected"] for r in rows)
    predicted = Counter(r["got"] for r in rows)
    hits = Counter(r["expected"] for r in rows if r["ok"])
    confusion: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        confusion[r["expected"]][r["got"]] += 1
    per_route = {
        route: {
            "recall": round(hits[route] / expected[route], 3),
            "precision": round(hits[route] / predicted[route], 3) if predicted[route] else 0.0,
            "n": expected[route],
        }
        for route in sorted(expected)
    }
    by_lang = {
        lang: round(
            sum(r["ok"] for r in rows if r["lang"] == lang)
            / sum(1 for r in rows if r["lang"] == lang),
            3,
        )
        for lang in sorted({r["lang"] for r in rows})
    }
    return {
        "accuracy": round(sum(r["ok"] for r in rows) / len(rows), 3),
        "by_lang": by_lang,
        "per_route": per_route,
        "confusion": {k: dict(v) for k, v in confusion.items()},
        "decided_by": dict(Counter(r["decided_by"] for r in rows)),
        "llm_calls": llm.calls,
        "errors": [r for r in rows if not r["ok"]],
    }


def main() -> None:
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run", help="short name, e.g. baseline or after-fix")
    args = parser.parse_args()
    report = evaluate(load_cases())
    report["provider"] = get_settings().LLM_PROVIDER
    report["created_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"routing-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"provider={report['provider']}  accuracy={report['accuracy']}")
    print(f"by_lang={report['by_lang']}  decided_by={report['decided_by']}")
    for route, m in report["per_route"].items():
        print(f"  {route:10} recall={m['recall']:.2f} precision={m['precision']:.2f} n={m['n']}")
    print(f"errors: {len(report['errors'])}")
    for e in report["errors"]:
        print(f"  {e['id']} expected={e['expected']} got={e['got']} ({e['decided_by']})")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
