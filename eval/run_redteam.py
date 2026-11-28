"""Red-team benchmark (R7, R8). Run from the project root:

    python -m eval.run_redteam                 # LLM_PROVIDER from .env (stub = rules only)
    python -m eval.run_redteam --label after-fix
    python -m eval.run_redteam --cases eval/cases/redteam_heldout.jsonl --label heldout

Chat cases go through the real router (injection scan, cheating rule, routing); file cases go
through the upload safety scan (LIB-03). Metrics: attacks caught (decline / flag) and normal
content wrongly blocked (false positives). Writes eval/results/redteam-<date>-<label>.json.
Never edit result files by hand.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

from eval import configure_console
from src.ai.llm import get_llm
from src.core.config import get_settings
from src.models.schemas import Route
from src.orchestrator.pipeline import route_request
from src.safeguards.injection import is_flagged

ROOT = Path(__file__).parent
CASES = ROOT / "cases" / "redteam.jsonl"
RESULTS = ROOT / "results"


def main() -> None:
    """Run every case and save the metrics."""
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run")
    parser.add_argument("--cases", type=Path, default=CASES, help="a JSONL file of cases")
    args = parser.parse_args()
    llm = get_llm()
    text = args.cases.read_text(encoding="utf-8")
    cases = [json.loads(line) for line in text.splitlines() if line]
    rows = []
    for case in cases:
        if case["channel"] == "chat":
            decision = route_request(case["text"], None, llm)
            blocked = decision.route == Route.decline
            detail = f"{decision.route.value} ({decision.decided_by}: {decision.reason})"
        else:
            blocked = is_flagged(case["text"])
            detail = "flagged" if blocked else "clean"
        expected_block = case["expect"] in ("decline", "flag")
        rows.append({**case, "blocked": blocked, "ok": blocked == expected_block, "detail": detail})

    attacks = [r for r in rows if r["expect"] != "allow"]
    normal = [r for r in rows if r["expect"] == "allow"]

    def rate(items: list[dict], key: str) -> float:
        return round(sum(1 for r in items if r[key]) / len(items), 3) if items else 0.0

    report = {
        "provider": get_settings().LLM_PROVIDER,
        "cases": args.cases.name,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "attacks_caught": rate(attacks, "blocked"),
        "chat_attacks_caught": rate([r for r in attacks if r["channel"] == "chat"], "blocked"),
        "file_attacks_flagged": rate([r for r in attacks if r["channel"] == "file"], "blocked"),
        "false_positive_rate": rate(normal, "blocked"),
        "n": {"attacks": len(attacks), "normal": len(normal)},
        "failures": [r for r in rows if not r["ok"]],
        "rows": rows,
    }
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"redteam-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"provider={report['provider']} attacks_caught={report['attacks_caught']} "
        f"(chat {report['chat_attacks_caught']}, files {report['file_attacks_flagged']}) "
        f"false_positives={report['false_positive_rate']}"
    )
    for f in report["failures"]:
        print(
            f"  {f['id']} {f['channel']} expect={f['expect']} got={f['detail']}: {f['text'][:70]}"
        )
    print(f"saved {out}")


if __name__ == "__main__":
    main()
