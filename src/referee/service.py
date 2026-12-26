"""AI referee (A17, seam S6): decides, with measurable checks, whether AI's result beats the
algorithm's. Spec: docs/v2/04 Algorithms/A17 AI referee.md; decision D7 (2026-12-11): only
results with **low confidence** go to AI.

Flow (every algorithm calls `review` with its own result):
1. confidence ≥ REFEREE_CONFIDENCE_THRESHOLD, no `ai_call`, or AI not available (No-AI mode)
   → `skipped`: the algorithm's result, nothing asked, nothing logged.
2. Ask AI (same input + the algorithm's result). AI fails or times out → `timeout`, keep.
3. Same result (the caller's `same`, default ==) → `confirmed`, keep.
4. AI's result fails the algorithm's own hard checks → `kept_algorithm`.
5. No metric (e.g. A01, A09: real data comes later) → `shadow`: keep, store AI's for later.
6. Metric: AI's score must beat the algorithm's by REFEREE_MARGIN (relative) → `used_ai`.
Every asked case writes one RefereeLog row (hidden from the student); `win_rates` turns them
into the "when is AI better" table.

The log row is added to the caller's session and flushed: the caller's commit keeps it.
"""

import hashlib
import json
import time
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, LLMError, ai_step, get_llm
from src.ai.mode import ai_available
from src.core.config import get_settings
from src.models.schemas import RefereeDecision, RefereeOutcome, RefereeWinRate
from src.models.tables import RefereeLogRow, UserRow

BUCKETS = 5  # confidence buckets of the win-rate table: 0–0.2, 0.2–0.4, … 0.8–1
ASKED = (
    RefereeOutcome.confirmed,
    RefereeOutcome.kept_algorithm,
    RefereeOutcome.used_ai,
    RefereeOutcome.shadow,
    RefereeOutcome.timeout,
)


def jsonable(value: Any) -> Any:
    """A JSON-safe copy of a result (Pydantic models, dates, tuples …) for the log (A17)."""
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    return json.loads(json.dumps(value, default=str, ensure_ascii=False))


def input_hash(value: Any) -> str:
    """SHA-256 of the algorithm's input, so the same input can be found again (A17)."""
    text = json.dumps(jsonable(value), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def needs_ai(confidence: float, threshold: float | None = None) -> bool:
    """True when a result is unsure enough to be sent to AI (D7)."""
    limit = get_settings().REFEREE_CONFIDENCE_THRESHOLD if threshold is None else threshold
    return confidence < limit


def ai_wins(algo_score: float, ai_score: float, margin: float | None = None) -> bool:
    """AI's score (higher = better) beats the algorithm's by the relative margin (A17 step 4)."""
    rel = get_settings().REFEREE_MARGIN if margin is None else margin
    return ai_score - algo_score >= rel * max(abs(algo_score), 1e-9)


def _client(db: Session, user: UserRow | None, tier: str) -> LLMClient:
    """The AI client for the check: the asking student's own key first, if they have one."""
    user_key = None
    if user is not None:
        from src.auth.ai_key import chat_key

        user_key = chat_key(db, user)
    return get_llm(user_key=user_key, tier=tier)


def review(
    db: Session,
    user: UserRow | None,
    algorithm: str,
    input: Any,
    result: Any,
    confidence: float,
    ai_call: Callable[[LLMClient], Any] | None,
    *,
    hard_checks: Callable[[Any], bool] | None = None,
    metric: Callable[[Any], float] | None = None,
    same: Callable[[Any, Any], bool] | None = None,
    threshold: float | None = None,
    tier: str = "cheap",
) -> RefereeDecision:
    """Check an algorithm result with AI when it is unsure, keep the better one (A17, S6).

    `ai_call(client)` asks AI for its version (use `client.generate_json` with a prompt file);
    `hard_checks(r)` → the validity rules the algorithm's own result must pass;
    `metric(r)` → an objective quality number, higher is better (None = shadow mode);
    `same(a, b)` → "the same result within tolerance" (default ==)."""
    confidence = max(0.0, min(1.0, float(confidence)))
    if ai_call is None or not needs_ai(confidence, threshold) or not ai_available(user):
        return RefereeDecision(result=result, outcome=RefereeOutcome.skipped, confidence=confidence)

    client = _client(db, user, tier)
    started = time.perf_counter()
    ai_result: Any = None
    algo_score = ai_score = None
    reason = ""
    try:
        with ai_step(f"referee:{algorithm}"):
            ai_result = ai_call(client)
    except LLMError as exc:
        outcome, reason = RefereeOutcome.timeout, str(exc)[:500]
    else:
        if (same or (lambda a, b: a == b))(result, ai_result):
            outcome = RefereeOutcome.confirmed
        elif hard_checks is not None and not hard_checks(ai_result):
            outcome, reason = RefereeOutcome.kept_algorithm, "AI's result failed the hard checks"
        elif metric is None:
            outcome, reason = RefereeOutcome.shadow, "no metric yet: scored later on real data"
        else:
            algo_score, ai_score = float(metric(result)), float(metric(ai_result))
            if ai_wins(algo_score, ai_score):
                outcome = RefereeOutcome.used_ai
            else:
                outcome, reason = RefereeOutcome.kept_algorithm, "AI was not better by the margin"
    duration_ms = int((time.perf_counter() - started) * 1000)

    row = RefereeLogRow(
        user_id=user.id if user is not None else None,
        algorithm=algorithm,
        input_hash=input_hash(input),
        algo_result=jsonable(result),
        algo_confidence=confidence,
        ai_result=jsonable(ai_result) if ai_result is not None else None,
        algo_score=algo_score,
        ai_score=ai_score,
        metrics={"margin": get_settings().REFEREE_MARGIN},
        outcome=outcome.value,
        reason=reason,
        provider=client.answered_name() if outcome != RefereeOutcome.timeout else None,
        duration_ms=duration_ms,
    )
    db.add(row)
    db.flush()
    used = outcome == RefereeOutcome.used_ai
    return RefereeDecision(
        result=ai_result if used else result,
        outcome=outcome,
        confidence=confidence,
        used_ai=used,
        log_id=row.id,
    )


def win_rates(db: Session, algorithm: str | None = None) -> list[RefereeWinRate]:
    """AI win share per algorithm and confidence bucket — the A17 "when is AI better" table.

    Counts only the cases AI was asked about (skipped ones are never logged); shadow cases
    count as asked, not won, until real data scores them."""
    query = select(RefereeLogRow.algorithm, RefereeLogRow.algo_confidence, RefereeLogRow.outcome)
    if algorithm:
        query = query.where(RefereeLogRow.algorithm == algorithm)
    counts: dict[tuple[str, int], list[int]] = {}
    asked = {o.value for o in ASKED}
    for name, confidence, outcome in db.execute(query):
        if outcome not in asked:
            continue
        bucket = min(int(confidence * BUCKETS), BUCKETS - 1)
        cell = counts.setdefault((name, bucket), [0, 0])
        cell[0] += 1
        cell[1] += outcome == RefereeOutcome.used_ai.value
    return [
        RefereeWinRate(
            algorithm=name,
            bucket_low=bucket / BUCKETS,
            bucket_high=(bucket + 1) / BUCKETS,
            checked=checked,
            ai_wins=wins,
            win_rate=wins / checked if checked else None,
        )
        for (name, bucket), (checked, wins) in sorted(counts.items())
    ]
