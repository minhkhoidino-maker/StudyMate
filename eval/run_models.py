"""Which model is smarter? The chat-quality cases, one model at a time (IDEA-005). From the root:

    python -m eval.run_models --label team groq:openai/gpt-oss-120b gemini:gemini-3.5-flash-lite
    python -m eval.run_models --label mine --key-env MY_KEY openrouter:anthropic/claude-sonnet-5-5

Each model answers the 12 cases of eval/cases/chat_quality.jsonl through the same code the chat
uses (handlers.compose_answer, protocol on, one rewrite) and is scored by
safeguards.answer_quality.check_answer. The table also shows the name-based score of
ai.model_rank, to see whether that estimate matches real answers. Keys come from the team's .env
(GROQ_API_KEY, GEMINI_API_KEY, MISTRAL_API_KEY, OPENROUTER_API_KEY, OPENAI_API_KEY) or, with
--key-env, from another
environment variable; keys are never written to the results. Writes
eval/results/models-<date>-<label>.json. Never edit result files by hand.
"""

import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

from eval import configure_console
from eval.run_quality import CASES, _hits
from src.ai.llm import LLMError
from src.ai.model_rank import rank_model
from src.ai.openai_compat import USER_KEY_URLS, UserKeyClient
from src.core.config import get_settings
from src.orchestrator.handlers import compose_answer
from src.safeguards.answer_quality import check_answer

RESULTS = Path(__file__).parent / "results"
TEAM_KEYS = {
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "mistral": "MISTRAL_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


def _key(provider: str, key_env: str | None) -> str:
    if key_env:
        return os.environ.get(key_env, "")
    return getattr(get_settings(), TEAM_KEYS.get(provider, "OPENAI_API_KEY"), "")


def evaluate(spec: str, key_env: str | None) -> dict:
    """Answer every case with one model ("provider:model") and score it."""
    provider, model = spec.split(":", 1)
    if provider not in USER_KEY_URLS:
        raise SystemExit(f"unknown provider '{provider}'; use one of {', '.join(USER_KEY_URLS)}")
    api_key = _key(provider, key_env)
    cases = [json.loads(x) for x in CASES.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = []
    for case in cases:
        llm = UserKeyClient(provider, api_key, model)
        start = time.monotonic()
        try:
            hits = _hits(case)
            text, _ = compose_answer(llm, case["question"], case["level"], case["lang"], hits)
            failed = check_answer(text, case["level"], case["lang"], bool(hits))
            error = ""
        except LLMError as exc:
            failed, error = ["llm_error"], str(exc)[:200]
        rows.append(
            {
                "id": case["id"],
                "passed": not failed,
                "failed": failed,
                "seconds": round(time.monotonic() - start, 1),
                "llm_calls": llm.calls,
                "error": error,
            }
        )
    answered = [r for r in rows if "llm_error" not in r["failed"]]
    return {
        "model": spec,
        "name_score": rank_model(model),
        "pass_rate": round(sum(r["passed"] for r in rows) / len(rows), 3),
        "errors": len(rows) - len(answered),
        "avg_seconds": round(sum(r["seconds"] for r in answered) / max(1, len(answered)), 1),
        "llm_calls": sum(r["llm_calls"] for r in rows),
        "rows": rows,
    }


def main() -> None:
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("models", nargs="+", help='"provider:model", e.g. groq:openai/gpt-oss-120b')
    parser.add_argument("--label", default="run")
    parser.add_argument("--key-env", help="environment variable holding the key for all models")
    args = parser.parse_args()
    results = [evaluate(spec, args.key_env) for spec in args.models]
    results.sort(key=lambda r: (-r["pass_rate"], r["errors"], r["avg_seconds"]))
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"models-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{'model':<45} {'pass':>6} {'errors':>6} {'avg s':>6} {'calls':>5} {'name':>5}")
    for r in results:
        print(
            f"{r['model']:<45} {r['pass_rate']:>6} {r['errors']:>6} {r['avg_seconds']:>6} "
            f"{r['llm_calls']:>5} {r['name_score'] or '-':>5}"
        )
    print(f"saved {out}")


if __name__ == "__main__":
    main()
