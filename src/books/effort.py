"""A21 part 1 (v2 WP06): is an asset real work? `effort_factor` 0–1 multiplies its stars (A15).
Pure functions. Spec: docs/v2/04 Algorithms/A21 Effort and luck checks.md.

When in doubt the student keeps the stars: a wrong "fake" hurts a real learner more than a cheat
gains. So a text that only seems off topic is reported (`off_topic`), never punished.
"""

import re

from src.books.measure import is_vietnamese, key_terms
from src.exams.grading import normalize
from src.models.schemas import AssetOrigin, ChangedBy

REAL_WORD_MIN = 0.6
DUP_MIN = 0.85
TYPE_SPEED_MAX = 600  # characters per minute
PASTE_MIN_CHARS = 200  # a pasted word or sentence is normal editing
PASTE_FACTOR, MACHINE_FACTOR = 0.3, 0.3
REPEAT_MAX = 0.5  # more of the sentences than this are repeats
MIN_WORDS = 5  # shorter texts are not judged: "E = mc²" is a fine card
MACHINE_ORIGINS = {AssetOrigin.file, AssetOrigin.ai_chat, AssetOrigin.lecture, AssetOrigin.import_}

_WORD = re.compile(r"[^\W\d_]+")
_RUN = re.compile(r"([^\W\d_])\1{4,}", re.IGNORECASE)
_CODE = re.compile(r"```.*?```|`[^`\n]*`|\$[^$\n]+\$|https?://\S+", re.DOTALL)
# Any Vietnamese syllable without its accents: first consonants, vowels, last consonants.
_SYLLABLE = re.compile(
    r"(ngh|ng|gh|gi|kh|nh|ph|qu|th|tr|ch|[bcdghklmnprstvx])?[aeiouy]{1,3}(ng|nh|ch|[cmnpt])?"
)
# The 230 most common letter pairs of the English words in docs/ and eval/corpus/.
_PAIRS = frozenset(
    "ab ac ad ag ai ak al am an ap ar as at au av ay ba be bl bo br bu ca cc ce ch ci ck cl co cr "
    "ct cu da dd de di dl do dr ds du dy ea ec ed ee ef eg el em en ep eq er es et ev ew ex ey fa "
    "fe ff fi fl fo fr fu ge gg gh gi gn go gr gu ha he hi ho ht ia ic id ie if ig il im in io ip "
    "ir is it iv iz ke ki ks la ld le li ll lo ls lt lu ly ma mb me mi mm mo mp ms na nc nd ne nf "
    "ng ni nk nn no ns nt nu nv oa ob oc od og ok ol om on oo op or os ot ou ov ow pa pd pe pi pl "
    "po pp pr ps pt pu qu ra rc rd re rg ri rk rl rm rn ro rr rs rt ru ry sa sc se sh si sk so sp "
    "ss st su sw ta tc te th ti tl to tr ts tt tu ty ua ub uc ud ue ui ul um un up ur us ut va ve "
    "vi wa we wh wi wn wo wr xp xt yp ys ze".split()
)


def _looks_real(word: str) -> bool:
    plain = normalize(word)
    if len(plain) <= 2 or _SYLLABLE.fullmatch(plain):
        return True
    pairs = [plain[i : i + 2] for i in range(len(plain) - 1)]
    return sum(pair in _PAIRS for pair in pairs) >= 0.7 * len(pairs)


def real_word_share(text: str) -> float:
    """Share of words shaped like Vietnamese or English ones (code, formulas and links left out).
    Capitals are short names (HTTP, SQL) and count as real."""
    words = _WORD.findall(_CODE.sub(" ", text))
    if not words:
        return 1.0
    return sum(_looks_real(word) or (word.isupper() and len(word) <= 5) for word in words) / len(
        words
    )


def is_gibberish(text: str) -> bool:
    """Keyboard noise, one letter held down, or "lorem ipsum"."""
    words = _WORD.findall(_CODE.sub(" ", text))
    if len(words) < MIN_WORDS:
        long_noise = sum(map(len, words)) >= 20 and real_word_share(text) == 0
        return long_noise or any(len(m.group(0)) >= 10 for m in _RUN.finditer(text))
    held = sum(len(match.group(0)) for match in _RUN.finditer(text))
    return (
        real_word_share(text) < REAL_WORD_MIN
        or held > 0.2 * len(text)
        or "lorem ipsum dolor" in normalize(text)
    )


def is_repeated(text: str) -> bool:
    """The same sentences or the same few words over and over."""
    parts = [normalize(part) for part in re.split(r"[.!?…\n]+", _CODE.sub(" ", text))]
    sentences = [part for part in parts if len(part.split()) >= 3]
    if len(sentences) >= 4 and 1 - len(set(sentences)) / len(sentences) > REPEAT_MAX:
        return True
    words = [normalize(word) for word in _WORD.findall(_CODE.sub(" ", text))]
    return len(words) >= 40 and len(set(words)) < 0.1 * min(len(words), 200)


def shingles(text: str, size: int = 3) -> frozenset[str]:
    """Every run of three words, to compare two texts."""
    words = re.findall(r"\w+", normalize(text))
    if len(words) < size:
        return frozenset([" ".join(words)]) if words else frozenset()
    return frozenset(" ".join(words[i : i + size]) for i in range(len(words) - size + 1))


def similarity(one: frozenset[str], other: frozenset[str]) -> float:
    """Jaccard similarity of two texts' shingles."""
    return len(one & other) / len(one | other) if one and other else 0.0


def is_off_topic(text: str, around: str) -> bool:
    """Shares no key term with the Book around it. Only a hint: new topics look the same."""
    terms, known = set(key_terms(text)), set(key_terms(around))
    same_language = is_vietnamese(text) == is_vietnamese(around)
    return same_language and len(terms) >= 5 and len(known) >= 10 and not terms & known


def effort_factor(
    text: str,
    *,
    created_by: AssetOrigin | str = AssetOrigin.user,
    changed_by: ChangedBy | str = ChangedBy.user,
    others: list[str] | None = None,
    added_chars: int = 0,
    seconds: float | None = None,
) -> tuple[float, list[str]]:
    """(factor, why) for an asset that was made or grew. `others` are the student's other assets
    and earlier versions; `added_chars` in `seconds` is the typing speed (None = not known)."""
    if not text.strip():
        return 0.0, ["empty"]
    if is_gibberish(text):
        return 0.0, ["gibberish"]
    if is_repeated(text):
        return 0.0, ["repeated"]
    own = shingles(text)
    # Texts of very different length cannot be copies: skip them, comparing costs time.
    near = [o for o in others or [] if 0.6 * len(text) <= len(o) <= 1.7 * len(text)]
    if any(similarity(own, shingles(other)) >= DUP_MIN for other in near):
        return 0.0, ["copy"]
    factor, why = 1.0, []
    machine = AssetOrigin(created_by) in MACHINE_ORIGINS or ChangedBy(changed_by) != ChangedBy.user
    if machine:
        factor, why = factor * MACHINE_FACTOR, ["machine"]
    elif seconds is not None and added_chars >= PASTE_MIN_CHARS:
        if added_chars > TYPE_SPEED_MAX * max(seconds, 1) / 60:
            factor, why = factor * PASTE_FACTOR, ["paste"]
    return round(factor, 3), why
