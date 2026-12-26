"""A10 rating blend (v2 WP06): the student's own 1–5 rating and the algorithm's level become one.
Pure functions. Spec: docs/v2/04 Algorithms/A10 Rating blend.md (start 1 : 1, lead 2026-12-10)."""

W_USER = 1.0
W_ALG_MAX = 1.0
BIAS_ALPHA = 0.1
BIAS_MIN_CONFIDENCE = 0.6  # only a confident measurement can show that the student rates high


def learn_bias(rated: list[tuple[float, float, float]]) -> float:
    """How much higher than the algorithm this student usually rates: a running average over
    (student's level, algorithm's level, confidence), oldest first."""
    bias = 0.0
    for user_level, level, confidence in rated:
        if confidence >= BIAS_MIN_CONFIDENCE:
            bias += BIAS_ALPHA * (user_level - level - bias)
    return bias


def blend(
    user_level: float | None, level: float, confidence: float, bias: float = 0.0
) -> tuple[float, float]:
    """(final level 1–5, confidence of the blend). Without a rating the algorithm's level stands;
    with an algorithm that knows nothing, the student's does."""
    own = W_ALG_MAX * max(0.0, min(1.0, confidence))
    if user_level is None:
        return float(level), own / (W_USER + W_ALG_MAX)
    corrected = max(1.0, min(5.0, user_level - bias))
    final = (W_USER * corrected + own * level) / (W_USER + own)
    return round(final, 2), (W_USER + own) / (W_USER + W_ALG_MAX)
