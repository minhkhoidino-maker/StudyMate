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

from eval import configure_console
from src.ai.llm import LLMError, get_llm
from src.core.config import get_settings
from src.models.schemas import LearnerLevel, SearchHit
from src.orchestrator.handlers import compose_answer
from src.orchestrator.protocols import definition_mode, render_card
from src.safeguards import protocol_checks as proto_checks
from src.safeguards.answer_quality import check_answer, word_count

CASES = Path(__file__).parent / "cases" / "chat_quality.jsonl"
RESULTS = Path(__file__).parent / "results"


def _load_cases(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _eval_protocol_case(case: dict) -> dict:
    """Run one protocol_quality case through its card and deterministic code checks."""
    llm = get_llm()
    card = case["card"]
    lang = case.get("lang") or "vi"
    level = LearnerLevel(case["level"]) if case.get("level") else LearnerLevel.university
    turns = case.get("turns") or []
    last_text = next(
        (
            t.get("text") or t.get("answer") or ""
            for t in reversed(turns)
            if t.get("text") or t.get("answer")
        ),
        "",
    )
    reply_lang = "Vietnamese" if lang == "vi" else "English"
    error = ""
    text = ""
    failed: list[str] = []
    try:
        if card == "general_question":
            mode = definition_mode(last_text)
            user = "\n".join(
                [
                    f"Reply in language: {lang} ({reply_lang}).",
                    f"Level: {level.value}",
                    "Explanation level: normal",
                    f"Mode: {mode}",
                    f"<message>{last_text}</message>",
                ]
            )
            text, failed, _ = proto_checks.run_text_card(
                llm,
                render_card("general_question", level),
                user,
                lambda t: proto_checks.check_general(t, level, "normal", lang, mode),
            )
        elif card == "support_stressed":
            tasks = [t[0] for t in (case.get("setup") or {}).get("tasks", [])]
            situation = "workload" if tasks else "unclear"
            urgency = "near" if "tomorrow" in last_text.lower() else "none"
            deadlines = "\n".join(f"- {t}" for t in tasks) if tasks else "- none"
            user = "\n".join(
                [
                    f"Reply in {reply_lang}.",
                    f"Level: {level.value}",
                    f"Situation (from code): {situation}",
                    f"Urgency (from code): {urgency}",
                    f"Upcoming deadlines:\n{deadlines}",
                    f"<message>{last_text}</message>",
                ]
            )
            text, failed, _ = proto_checks.run_text_card(
                llm,
                render_card("support_stressed", level),
                user,
                lambda t: proto_checks.check_support(t, level, lang, tasks),
            )
        else:
            prompt_name = {
                "file_lesson": ("lesson_unit", "teach"),
                "cram_review": ("cram_turn", "ask"),
                "guided_solve": ("solve_turn", "overview"),
            }.get(card, (card, None))
            sys_prompt = render_card(prompt_name[0], level, prompt_name[1])
            msg_text = last_text or card
            user = f"Reply in {reply_lang}.\nLevel: {level.value}\n<message>{msg_text}</message>"
            text = llm.generate_text(sys_prompt, user)
            failed = proto_checks.shared_text_rules(text, lang, max_words=380)
    except LLMError as exc:
        text, failed, error = "", ["llm_error"], str(exc)[:200]
    return {
        "id": case["id"],
        "level": level.value,
        "lang": lang,
        "card": card,
        "situation": case.get("situation", ""),
        "passed": not failed,
        "failed": failed,
        "words": word_count(text),
        "llm_calls": llm.calls,
        "error": error,
        "answer": text,
    }


def evaluate_protocol_cases(cases: list[dict]) -> dict:
    """Evaluate protocol_quality.jsonl cases with code checks (no LLM judge)."""
    rows = [_eval_protocol_case(case) for case in cases]
    by_card: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        by_card[row["card"]].append(row["passed"])
    return {
        "provider": get_settings().LLM_PROVIDER,
        "protocol": True,
        "pass_rate": round(sum(r["passed"] for r in rows) / max(1, len(rows)), 3),
        "by_level": {k: round(sum(v) / len(v), 3) for k, v in by_card.items()},
        "rule_failures": dict(Counter(rule for r in rows for rule in r["failed"])),
        "llm_calls": sum(r["llm_calls"] for r in rows),
        "rows": rows,
    }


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
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run")
    parser.add_argument("--no-protocol", action="store_true")
    parser.add_argument("--cases", type=Path, default=CASES)
    args = parser.parse_args()
    cases = _load_cases(args.cases)
    if cases and "card" in cases[0]:
        result = evaluate_protocol_cases(cases)
        prefix = "protocol-quality"
    else:
        result = evaluate(protocol=not args.no_protocol)
        prefix = "chat-quality"
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{prefix}-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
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
