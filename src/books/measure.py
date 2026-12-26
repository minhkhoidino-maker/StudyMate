"""A01 asset measurement (seam S4, v2 WP06): how much an asset holds, how hard and how complex it
is, and how many minutes it takes to learn. Pure functions, no database and no AI.

Spec: docs/v2/04 Algorithms/A01 Asset measurement.md. Numbers marked "proposal" there are starting
values. `src/books/measuring.py` reads the database and calls `measure`.
"""

import re
from collections import Counter
from functools import lru_cache
from math import exp
from typing import Any

from src.books.convert import W_CODE_LINE, W_FORMULA, W_TABLE_CELL
from src.exams.grading import key_words
from src.models.schemas import AssetMeasure

WPM_BASE, SLOWDOWN = 238, 0.5  # adult silent reading (Brysbaert 2019); half as fast at difficulty 1
W_IMAGE = 50
MIN_PER_QUESTION, MIN_PER_CARD = 1.0, 0.5
VIDEO_FACTOR = 1.5
COMPLEXITY_FACTOR = 0.5
CALIBRATION_ALPHA = 0.2
MIN_UNITS_FOR_CONFIDENT = 150
COLD_START = 0.5  # calibration before any real study time is known
TIMED_FOR_FULL = 20  # this many timed assets make the time estimate fully trusted
# A Vietnamese word is often written as two tokens ("máy tính"), an English one as one.
VI_TOKENS_PER_WORD = 1.25
UNKNOWN_VIDEO_MIN = 10  # a video link without a duration
MAX_MINUTES = 24 * 60

PEER_WEIGHT = 10  # the starting norms count like this many assets
# (mean, spread) of each difficulty feature before the Course has assets of its own.
NORMS = {
    "sentence": (13.0, 6.0),  # words per sentence
    "long": (0.2, 0.1),  # share of long words; foreign terms in a Vietnamese text
    "terms": (6.0, 4.0),  # key terms per 100 words
    "symbols": (0.1, 0.2),  # share of the length that is formulas and code
}
LENGTH_CUTS = (150, 400, 800, 1500)  # words: level 1 is below the first cut
DIFFICULTY_CUTS = (0.3, 0.43, 0.57, 0.7)
LEVEL_WEIGHT = 20  # the starting cuts count like this many of the student's assets
SMOOTH_CUT = 1e-9

_FENCE = re.compile(r"^(`{3,}|~{3,})[^\n]*\n(.*?)(?:^\1[ \t]*$|\Z)", re.MULTILINE | re.DOTALL)
_FORMULA = re.compile(r"\$\$.+?\$\$|\$[^$\n]+\$", re.DOTALL)
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)|https?://\S+")
_TABLE = re.compile(r"^\s*\|(.*)\|\s*$", re.MULTILINE)
_RULE = re.compile(r"^[\s|:\-]+$")
_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)?")
_HEADING = re.compile(r"^(#{1,6})\s+\S", re.MULTILINE)
_STEP = re.compile(r"^\s*(?:\d{1,2}[.)]|bước \d+|step \d+)\s*\S", re.MULTILINE | re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?…])\s+|\n+")
_BOLD = re.compile(r"\*\*([^*\n]{2,60})\*\*")
_VI_LETTER = re.compile(
    r"[ăâđêôơưàáạảãằắặẳẵầấậẩẫèéẹẻẽềếệểễìíịỉĩòóọỏõồốộổỗờớợởỡùúụủũừứựửữỳýỵỷỹ]", re.IGNORECASE
)


# --- 1. Units ------------------------------------------------------------------------------------


def is_vietnamese(text: str) -> bool:
    """True when enough words carry Vietnamese letters (some words have none: "hai", "con")."""
    words = _WORD.findall(text)
    return sum(bool(_VI_LETTER.search(word)) for word in words) > 0.2 * len(words)


@lru_cache(maxsize=512)
def _text_parts(text: str) -> tuple[str, dict[str, float]]:
    """(the prose of a Markdown text, its counted units)."""
    count: Counter[str] = Counter()
    for found in _FENCE.finditer(text):
        count["code_lines"] += sum(1 for line in found.group(2).splitlines() if line.strip())
    prose = _FENCE.sub("\n", text)
    count["formulas"] = len(_FORMULA.findall(prose))
    count["images"] = len(_IMAGE.findall(prose))
    prose = _LINK.sub(lambda m: m.group(1) or " ", _IMAGE.sub(" ", _FORMULA.sub(" ", prose)))
    for row in _TABLE.findall(prose):
        if not _RULE.match(row):
            count["cells"] += sum(1 for cell in row.split("|") if cell.strip())
    prose = _TABLE.sub("\n", prose)
    tokens = len(_WORD.findall(prose))
    count["words"] = tokens / VI_TOKENS_PER_WORD if is_vietnamese(prose) else tokens
    return prose, dict(count)


def units(content: dict[str, Any], text: str) -> dict[str, float]:
    """What an asset is made of, per format (A01 step 1). `text` is its plain text (S1)."""
    kind = content.get("format")
    count: Counter[str] = Counter(_text_parts(text)[1])
    if kind == "quiz":
        count["questions"] = len(content.get("items") or [])
    elif kind == "flashcard":
        count["cards"] = len(content.get("cards") or [])
    elif kind == "image":
        count["images"] += 1
    elif kind == "video":
        seconds = content.get("duration_s")
        count["video_minutes"] = seconds / 60 if seconds else UNKNOWN_VIDEO_MIN
        count["words"] = 0  # its text is only the link
    elif kind == "file":
        count["words"] = len((content.get("description") or "").split())
    return dict(count)


def length_of(count: dict[str, float]) -> float:
    """Reading-equivalent words (A01 step 2)."""
    return (
        count.get("words", 0)
        + W_FORMULA * count.get("formulas", 0)
        + W_CODE_LINE * count.get("code_lines", 0)
        + W_IMAGE * count.get("images", 0)
        + W_TABLE_CELL * count.get("cells", 0)
    )


# --- 2. Key terms, difficulty and complexity ---


@lru_cache(maxsize=512)
def key_terms(text: str) -> tuple[str, ...]:
    """The ideas a text is about: words (pairs of words in Vietnamese) that come back, and
    anything in bold. A small stand-in for YAKE, without a dictionary."""
    prose = _text_parts(text)[0]
    seen: Counter[str] = Counter()
    pairs = is_vietnamese(prose)
    for sentence in _SENTENCE.split(prose):
        words = [word for word in key_words(sentence) if not word.isdigit()]
        seen.update(
            [" ".join(two) for two in zip(words, words[1:], strict=False)] if pairs else words
        )
    bold = {" ".join(key_words(term)) for term in _BOLD.findall(prose)} - {""}
    repeated = [term for term, times in seen.most_common(60) if times >= 2]
    return tuple(dict.fromkeys([*sorted(bold), *repeated]))[:60]


@lru_cache(maxsize=512)
def features(text: str) -> dict[str, float]:
    """The surface features of difficulty (A01 step 3)."""
    prose, count = _text_parts(text)
    words = _WORD.findall(prose)
    if not words:
        return {}
    vietnamese = is_vietnamese(prose)
    per_word = VI_TOKENS_PER_WORD if vietnamese else 1
    sentences = [s for s in _SENTENCE.split(prose) if len(_WORD.findall(s)) >= 2]
    if vietnamese:  # no Vietnamese syllable is longer than 7 letters or lacks accents for long
        hard = sum(len(word) >= 5 and word.isascii() and word.isalpha() for word in words) * 2
    else:
        hard = sum(len(word) >= 8 for word in words)
    length = length_of(count) or 1
    symbols = W_FORMULA * count.get("formulas", 0) + W_CODE_LINE * count.get("code_lines", 0)
    return {
        "sentence": len(words) / per_word / max(1, len(sentences)),
        "long": min(1.0, hard / len(words)),
        "terms": 100 * len(key_terms(text)) / max(50, len(words) / per_word),
        "symbols": symbols / length,
    }


def difficulty_of(text: str, peers: list[dict[str, float]] | None = None) -> float:
    """0–1: how hard the text is to read, next to the other assets of its Course. The norms above
    fill in while the Course is small."""
    own = features(text)
    if not own:
        return 0.5
    total = 0.0
    for name, (mean, spread) in NORMS.items():
        others = [peer[name] for peer in peers or [] if name in peer]
        weight = PEER_WEIGHT + len(others)
        middle = (PEER_WEIGHT * mean + sum(others)) / weight
        variance = (
            PEER_WEIGHT * (spread**2 + (mean - middle) ** 2)
            + sum((value - middle) ** 2 for value in others)
        ) / weight
        total += max(-3.0, min(3.0, (own[name] - middle) / variance**0.5))
    return 1 / (1 + exp(-total / len(NORMS) * 1.5))


def complexity_of(text: str, needs: int = 0) -> float:
    """0–1: how many ideas must be held together (element interactivity, A01 step 4): ideas per
    sentence, number of ideas, steps, depth of headings, and assets that must be known first."""
    prose = _text_parts(text)[0]
    terms = key_terms(text)
    meets = []
    for sentence in _SENTENCE.split(prose):
        plain = f" {' '.join(key_words(sentence))} "
        if plain.strip():
            meets.append(sum(f" {term} " in plain for term in terms))
    together = sum(max(0, n - 1) for n in meets) / len(meets) if meets else 0
    depth = len({len(marks) for marks in _HEADING.findall(prose)})
    return min(
        1.0,
        0.4 * min(1, together / 4)
        + 0.3 * len(terms) / (len(terms) + 15)
        + 0.15 * min(1, len(_STEP.findall(prose)) / 8)
        + 0.05 * min(1, depth / 3)
        + 0.1 * min(1, needs / 3),
    )


# --- 3. Minutes, levels, confidence ---


def minutes_of(
    count: dict[str, float], difficulty: float, complexity: float, time_factor: float = 1.0
) -> float:
    """Reading + practice + video minutes, longer for complex assets (A01 step 5), times how long
    this student usually needs (step 6)."""
    reading = length_of(count) / (WPM_BASE * (1 - SLOWDOWN * difficulty))
    practice = MIN_PER_QUESTION * count.get("questions", 0) + MIN_PER_CARD * count.get("cards", 0)
    video = VIDEO_FACTOR * count.get("video_minutes", 0)
    total = (reading + practice + video) * (1 + COMPLEXITY_FACTOR * complexity) * time_factor
    return min(MAX_MINUTES, total)


def time_factor_of(pairs: list[tuple[float, float]]) -> float:
    """How long this student needs compared with the estimate: a running average over (real,
    estimated) minutes, oldest first. One odd session cannot move it far (A01 step 6)."""
    factor = 1.0
    for real, estimated in pairs:
        if real > 0 and estimated > 0:
            ratio = max(0.25, min(4.0, real / estimated))
            factor += CALIBRATION_ALPHA * (ratio - factor)
    return factor


def level_of(value: float, cuts: tuple[float, ...], own: list[float] | None = None) -> int:
    """Level 1–5. The cuts move from the starting values to the student's own quintiles as their
    assets grow, so level 3 becomes "typical for you" (A01 step 7)."""
    ranked = sorted(own or [])
    level = 1
    for number, cut in enumerate(cuts, start=1):
        if ranked:
            at = ranked[min(len(ranked) - 1, number * len(ranked) // 5)]
            cut = (LEVEL_WEIGHT * cut + len(ranked) * at) / (LEVEL_WEIGHT + len(ranked))
        level += value >= cut - SMOOTH_CUT
    return level


def coverage_of(content: dict[str, Any], count: dict[str, float]) -> float:
    """How much of the asset could be read at all."""
    kind = content.get("format")
    if kind == "image":
        return 1.0 if count.get("words", 0) >= 5 else 0.2
    if kind == "video":
        return 0.8 if content.get("duration_s") else 0.2
    if kind == "links":
        return 0.3  # the pages behind the links are not read
    if kind == "file":
        return 0.5  # downloadable study file attachment
    pictures = W_IMAGE * count.get("images", 0)
    return 1 - 0.5 * pictures / (length_of(count) or 1)


def measure(
    asset: Any,
    text: str,
    *,
    peers: list[dict[str, float]] | None = None,
    own_lengths: list[float] | None = None,
    own_difficulties: list[float] | None = None,
    time_factor: float = 1.0,
    timed: int = 0,
    needs: int = 0,
) -> AssetMeasure:
    """Measure one asset from its plain text (A01, seam S4). The keyword values come from the
    student's other assets: features of the same Course, lengths and difficulties for the levels,
    real study time (`timed` = how many assets have it), and assets to know first (`needs`)."""
    content = asset.content
    content = content.model_dump() if hasattr(content, "model_dump") else content or {}
    count = units(content, text)
    length = length_of(count)
    readable = count.get("words", 0) > 0 or count.get("code_lines", 0) > 0
    difficulty = difficulty_of(text, peers) if readable else 0.5
    complexity = complexity_of(text, needs) if readable else 0.0
    sized = length + WPM_BASE * count.get("video_minutes", 0)
    size = min(1.0, sized / MIN_UNITS_FOR_CONFIDENT)
    known = COLD_START + (1 - COLD_START) * min(1.0, timed / TIMED_FOR_FULL)
    return AssetMeasure(
        length_words=round(length),
        difficulty=round(difficulty, 3),
        complexity=round(complexity, 3),
        completion_minutes=round(minutes_of(count, difficulty, complexity, time_factor), 1),
        difficulty_level=level_of(difficulty, DIFFICULTY_CUTS, own_difficulties),
        length_level=level_of(sized, LENGTH_CUTS, own_lengths),
        confidence=round(coverage_of(content, count) * size * known, 3),
    )
