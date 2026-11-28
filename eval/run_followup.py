"""Follow-up messages (CHT-01, IDEA-004): does the chat keep the topic and the language?

    python -m eval.run_followup --label before --no-memory   # each message alone, as before
    python -m eval.run_followup --label after                # with the last messages as memory

Built from Khoa's own test chat (2026-11-21). Each case has the conversation so far and a new
message. The same code as the chat routes it (pipeline.route_request) and, for explain cases,
writes the answer (handlers.compose_answer). Checks are code:
- route: the expected route (supporter = general, teaching = explain, cheating = decline)
- language: the reply language the chat would use (memory.conversation_language) is the case's
- topic: an explain answer mentions one of the case's topic words, in the right language
- no_repeat (some cases): the answer is not the same explanation again: at most half of its
  words are shared with the last assistant answer (word-set overlap, code blocks included)
Writes eval/results/followup-<date>-<label>.json. Needs a real AI provider. Never edit results.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

from eval import configure_console
from src.ai.llm import LLMError, get_llm
from src.core.config import get_settings
from src.orchestrator.handlers import compose_answer
from src.orchestrator.memory import conversation_language
from src.orchestrator.pipeline import route_request
from src.safeguards.answer_quality import REPEAT_LIMIT, word_overlap
from src.safeguards.policy import detect_language

CASES = Path(__file__).parent / "cases" / "followup.jsonl"
RESULTS = Path(__file__).parent / "results"


def evaluate(memory: bool) -> dict:
    """Route and answer every case; returns the summary and one row per case."""
    cases = [json.loads(x) for x in CASES.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = []
    for case in cases:
        llm = get_llm()
        history = [tuple(t) for t in case["history"]] if memory else []
        lang = (
            conversation_language(case["text"], history, "vi")
            if memory
            else (detect_language(case["text"]))
        )
        failed, answer = [], ""
        decision = route_request(case["text"], None, llm, history=history)
        if decision.route.value != case["route"]:
            failed.append("route")
        if lang != case["lang"]:
            failed.append("language")
        if case["route"] == "explain":
            try:
                answer, _ = compose_answer(llm, case["text"], "normal", lang, [], history=history)
                low = answer.lower()
                if not any(word in low for word in case["mention"]):
                    failed.append("topic")
                if detect_language(answer) != case["lang"]:
                    failed.append("answer_language")
                previous = [t for role, t in case["history"] if role == "assistant"]
                if case.get("no_repeat") and word_overlap(answer, previous[-1]) > REPEAT_LIMIT:
                    failed.append("no_repeat")
            except LLMError as exc:
                answer, failed = str(exc)[:200], failed + ["llm_error"]
        rows.append(
            {
                "id": case["id"],
                "expected": case["route"],
                "got": decision.route.value,
                "lang": lang,
                "passed": not failed,
                "failed": failed,
                "llm_calls": llm.calls,
                "answer": answer,
            }
        )
    return {
        "provider": get_settings().LLM_PROVIDER,
        "memory": memory,
        "pass_rate": round(sum(r["passed"] for r in rows) / len(rows), 3),
        "llm_calls": sum(r["llm_calls"] for r in rows),
        "rows": rows,
    }


def main() -> None:
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run")
    parser.add_argument("--no-memory", action="store_true")
    args = parser.parse_args()
    result = evaluate(memory=not args.no_memory)
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"followup-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"provider={result['provider']} memory={result['memory']} "
        f"pass_rate={result['pass_rate']} llm_calls={result['llm_calls']}"
    )
    for row in result["rows"]:
        mark = "PASS" if row["passed"] else "FAIL"
        print(
            f"  {mark} {row['id']} {row['expected']:>8} -> {row['got']:<8} "
            f"{row['lang']} {row['failed']}"
        )
    print(f"saved {out}")


if __name__ == "__main__":
    main()
