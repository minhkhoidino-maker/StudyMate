"""Supporter replies (IDEA-004): warm, about what happened, and from the student's side.

    python -m eval.run_support --label before
    python -m eval.run_support --label after

Each case is sent with the same request the chat builds (handlers.support_request) and fixed
sample data: two upcoming deadlines and two weak topics. Checks are code, not the AI:
- words: at most 90 words
- no_self_feeling: the AI never says it feels sad/tired itself ("mình thấy nản", "I feel sad")
- no_cliche: none of "mình hiểu mà", "đừng lo", "I understand how you feel", "don't worry"
- pronoun: Vietnamese never uses "mình" for the student ("câu mình mất điểm", "làm phiền mình")
- language: Vietnamese answers have Vietnamese letters, English answers have none
- grade: names no deadline; mentions a weak topic or looking at what went wrong
- workload: names the most urgent deadline
- unclear: asks the student something (a "?")
Writes eval/results/support-<date>-<label>.json. Needs a real AI provider. Never edit results.
"""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

from eval import configure_console
from src.ai.llm import LLMError, get_llm
from src.core.config import get_settings
from src.orchestrator.handlers import support_request
from src.orchestrator.protocols import render_card
from src.planner.service import local_now

CASES = Path(__file__).parent / "cases" / "support.jsonl"
RESULTS = Path(__file__).parent / "results"
DEADLINES = [
    "- Review limits chapter (due Mon 23/11 19:10)",
    "- Week 4 problem set (due Tue 24/11 19:10)",
]
WEAK = ["recursion", "pointers"]
SELF_FEELING = re.compile(
    r"\bmình\s+(cũng\s+)?(thấy|cảm\s+thấy)\s+(thật\s+|rất\s+|hơi\s+)?(nản|buồn|mệt|chán|tiếc)|"
    r"\bI\s+(feel|am|'m)\s+(so\s+|really\s+)?(sad|down|tired|frustrated|sorry)",
    re.IGNORECASE,
)
CLICHE = re.compile(
    r"mình hiểu mà|mình hiểu cảm giác|đừng lo|I understand how you feel|don'?t worry",
    re.IGNORECASE,
)
WHAT_WENT_WRONG = re.compile(
    r"recursion|pointers|đệ quy|con trỏ|câu sai|chỗ sai|bài làm|đề thi|bài kiểm tra|"
    r"mistake|wrong|what went|the questions",
    re.IGNORECASE,
)
# "mình" meaning the student ("câu mình mất điểm"): StudyMate is "mình", the student is "bạn"
STUDENT_AS_MINH = re.compile(
    r"(câu|bài|điểm|đề|deadline|môn)\s+(của\s+)?mình\s+(mất|bị|làm|thi|học)|"
    r"\b(làm|khiến)\s+(phiền|bận|mệt|buồn|nản)\s+mình\b|\bcủa\s+mình\s+(bị|mất)",
    re.IGNORECASE,
)
VI_LETTERS = re.compile(r"[ăâđêôơưàáạảãèéẹẻẽìíịỉĩòóọỏõùúụủũỳýỵỷỹ]", re.IGNORECASE)


def check(text: str, case: dict) -> list[str]:
    """Names of the failed checks for one reply."""
    failed = []
    if len(text.split()) > 90:
        failed.append("words")
    if SELF_FEELING.search(text):
        failed.append("no_self_feeling")
    if CLICHE.search(text):
        failed.append("no_cliche")
    if STUDENT_AS_MINH.search(text):
        failed.append("pronoun")
    if bool(VI_LETTERS.search(text)) != (case["lang"] == "vi"):
        failed.append("language")
    named_deadline = "review limits" in text.lower() or "week 4" in text.lower()
    if case["kind"] == "grade" and (named_deadline or not WHAT_WENT_WRONG.search(text)):
        failed.append("grade")
    if case["kind"] == "workload" and "review limits" not in text.lower():
        failed.append("workload")
    if case["kind"] == "unclear" and "?" not in text:
        failed.append("unclear")
    return failed


def evaluate() -> dict:
    """Ask every case once; returns the summary and one row per case."""
    cases = [json.loads(x) for x in CASES.read_text(encoding="utf-8").splitlines() if x.strip()]
    now = local_now()
    rows = []
    for case in cases:
        llm = get_llm()
        user = support_request(case["text"], case["lang"], now, DEADLINES, WEAK)
        try:
            text = llm.generate_text(render_card("support_stressed"), user).strip()
            failed = check(text, case)
        except LLMError as exc:
            text, failed = str(exc)[:200], ["llm_error"]
        rows.append(
            {
                "id": case["id"],
                "kind": case["kind"],
                "passed": not failed,
                "failed": failed,
                "text": text,
            }
        )
    return {
        "provider": get_settings().LLM_PROVIDER,
        "pass_rate": round(sum(r["passed"] for r in rows) / len(rows), 3),
        "rows": rows,
    }


def main() -> None:
    configure_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run")
    args = parser.parse_args()
    result = evaluate()
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"support-{datetime.now():%Y%m%d-%H%M}-{args.label}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"provider={result['provider']} pass_rate={result['pass_rate']}")
    for row in result["rows"]:
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"  {mark} {row['id']} {row['kind']:<8} {row['failed']}\n      {row['text']}")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
