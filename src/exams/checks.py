"""Checks every generated question must pass before it is saved (EXM-03, EXM-05)."""

import re

from src.exams.grading import normalize
from src.models.schemas import GeneratedQuestion, QuestionType

MIN_SUPPORT = 0.5
# An essay's model answer adds working and wording the passage does not hold (EXM-24)
MIN_ESSAY_SUPPORT = 0.3
_WORD = re.compile(r"\w+", re.UNICODE)
_SOURCE_TAG_RE = re.compile(r"<source\b[^>]*>|</source>", re.IGNORECASE)
_ALPHA_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_VI_CHAR_RE = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
    re.IGNORECASE,
)


def _strip_source_tags(text: str) -> str:
    return _SOURCE_TAG_RE.sub(" ", text or "")


def _vi_word_stats(text: str) -> tuple[int, int]:
    """Return (vietnamese_accented_words, total_alphabetic_words)."""
    words = _ALPHA_WORD.findall(_strip_source_tags(text))
    if not words:
        return 0, 0
    vi = sum(1 for w in words if _VI_CHAR_RE.search(w))
    return vi, len(words)


def dominant_language(sources: list[str], fallback: str = "en") -> str:
    """Detect one dominant language ('vi' or 'en') across the whole source set."""
    combined = " ".join(sources or [])
    vi_words, total_words = _vi_word_stats(combined)
    fb = "vi" if str(fallback or "").lower().startswith("vi") else "en"
    if total_words == 0:
        return fb
    if total_words < 10:
        return "vi" if vi_words > 0 else fb
    if vi_words / total_words >= 0.08:
        return "vi"
    return "en"


def text_matches_language(text: str, target_lang: str, *, allow_neutral: bool = False) -> bool:
    """Return True when `text` matches `target_lang` ('vi' or 'en')."""
    vi_words, total_words = _vi_word_stats(text)
    if total_words == 0:
        return True
    if target_lang == "vi":
        if vi_words > 0:
            return True
        if total_words == 1:
            return True
        return allow_neutral and total_words <= 3
    if vi_words == 0:
        return True
    return total_words >= 15 and vi_words == 1


def question_matches_language(
    text: str,
    options: list[str] | None,
    explanation: str | None,
    target_lang: str,
    *,
    rubric_names: list[str] | None = None,
    correct_answer: str | None = None,
    qtype: str | None = None,
) -> bool:
    """Ensure every component of a question uses the same `target_lang`."""
    if not text_matches_language(text, target_lang, allow_neutral=False):
        return False
    if explanation and not text_matches_language(explanation, target_lang, allow_neutral=False):
        return False
    opt_neutral = qtype != QuestionType.true_false.value
    for opt in options or []:
        if opt.strip().lower() in ("true", "false"):
            continue
        if not text_matches_language(opt, target_lang, allow_neutral=opt_neutral):
            return False
    if qtype in (QuestionType.short_answer.value, QuestionType.essay.value) and correct_answer:
        if not text_matches_language(correct_answer, target_lang, allow_neutral=False):
            return False
    for name in rubric_names or []:
        if not text_matches_language(name, target_lang, allow_neutral=True):
            return False
    return True


_EX_FORMULA_RE = re.compile(
    r"\$\$[\s\S]+?\$\$|\$[^$\n]+\$|\\\([^)]+\\\)|\\\[[\s\S]+?\\\]"
    r"|\\(?:frac|int|sum|prod|lim|sqrt|sin|cos|tan|log|ln)\b",
)
_EX_MATH_OP_RE = re.compile(r"[=∑∫√≤≥≠≈×÷]|(?:\b[a-zA-Z]\s*\([^)\n]{1,12}\)\s*=)")
_EX_CODE_RE = re.compile(r"```[\s\S]+?```|^\s*(?:def |for |while |if |return |class )\b", re.M)
_EX_LABEL_RE = re.compile(
    r"\b(?:bài(?:\s+tập)?|ví\s+dụ|câu\s+\d+|exercise|problem|example|practice|homework)\b",
    re.IGNORECASE,
)
_EX_VERB_RE = re.compile(
    r"\b(?:tính|giải|chứng\s+minh|tìm|xác\s+định|rút\s+gọn|biến\s+đổi|áp\s+dụng|"
    r"solve|calculate|compute|prove|find|determine|evaluate|derive|simplify|trace|implement)\b",
    re.IGNORECASE,
)
_EX_STEP_RE = re.compile(
    r"^\s*(?:\d+[.)]|[a-d]\)|bước\s*\d+|step\s*\d+)\s+\S", re.MULTILINE | re.IGNORECASE
)


def exercise_signal(text: str, title: str = "", format_name: str = "") -> float:
    """Estimate [0.0, 1.0] how strongly a piece of material involves exercises or formulas."""
    body = _strip_source_tags(text or "")
    head = (title or "").strip()
    combined = f"{head}\n{body}".strip()
    if not combined:
        return 0.0

    formulas = len(_EX_FORMULA_RE.findall(combined))
    math_ops = len(_EX_MATH_OP_RE.findall(combined))
    codes = len(_EX_CODE_RE.findall(combined))
    labels = len(_EX_LABEL_RE.findall(combined))
    verbs = len(_EX_VERB_RE.findall(combined))
    steps = len(_EX_STEP_RE.findall(body))

    score = 0.0
    score += min(0.45, formulas * 0.14)
    score += min(0.25, math_ops * 0.06)
    score += min(0.25, codes * 0.15)
    score += min(0.30, labels * 0.12)
    score += min(0.25, verbs * 0.08)
    if steps >= 2:
        score += min(0.18, steps * 0.04)
    if _EX_LABEL_RE.search(head) or _EX_VERB_RE.search(head):
        score += 0.18
    if format_name == "quiz":
        score += 0.15
    return min(1.0, round(score, 3))


def exercise_profile(source_scores: list[float]) -> tuple[str, float]:
    """Return ('none' | 'mixed_exercise' | 'heavy_exercise', weighted_exercise_share)."""
    if not source_scores:
        return "none", 0.0
    ex_count = sum(1 for s in source_scores if s >= 0.25)
    if ex_count == 0:
        return "none", 0.0
    share = ex_count / len(source_scores)
    if share >= 0.75:
        return "heavy_exercise", round(share, 3)
    return "mixed_exercise", round(share, 3)


_TRUE_VALS = {"true", "dung", "yes", "t", "a"}
_FALSE_VALS = {"false", "sai", "no", "f", "b"}
_LETTER_IDX = {"a": 0, "b": 1, "c": 2, "d": 3}


def normalize_true_false(options: list[str], correct_answer: str) -> tuple[list[str], str] | None:
    """Validate and normalize single-statement or multi-statement (2-4 items) true/false."""
    raw_opts = [str(o or "").strip() for o in (options or []) if str(o or "").strip()]
    if not raw_opts or [o.lower() for o in raw_opts] == ["true", "false"]:
        low = normalize(correct_answer)
        if low in _TRUE_VALS:
            return ["true", "false"], "true"
        if low in _FALSE_VALS:
            return ["true", "false"], "false"
        return None
    clean_opts: list[str] = []
    seen: set[str] = set()
    for opt in raw_opts:
        key = normalize(opt)
        if key not in seen:
            seen.add(key)
            clean_opts.append(opt)
    if not (2 <= len(clean_opts) <= 4):
        return None
    parts = [p.strip() for p in re.split(r"[|,]", correct_answer or "") if p.strip()]
    if len(parts) != len(clean_opts):
        return None
    mapped: list[str] = []
    for p in parts:
        low = normalize(p)
        if low in _TRUE_VALS - {"a"}:
            mapped.append("true")
        elif low in _FALSE_VALS - {"b"}:
            mapped.append("false")
        else:
            return None
    return clean_opts, "|".join(mapped)


def normalize_multiple_choice(
    options: list[str], correct_answer: str
) -> tuple[list[str], str] | None:
    """Validate and normalize a 4-option multiple choice question."""
    clean_opts: list[str] = []
    seen: set[str] = set()
    for opt in options or []:
        o = str(opt or "").strip()
        if o and normalize(o) not in seen:
            seen.add(normalize(o))
            clean_opts.append(o)
    if len(clean_opts) < 4:
        return None
    ans = (correct_answer or "").strip()
    exact = next((o for o in clean_opts if normalize(o) == normalize(ans)), None)
    if exact is None and ans.lower().rstrip(".)") in _LETTER_IDX:
        idx = _LETTER_IDX[ans.lower().rstrip(".)")]
        if idx < len(clean_opts):
            exact = clean_opts[idx]
    if exact is None:
        return None
    picked = clean_opts[:4]
    if exact not in picked:
        picked = [*clean_opts[:3], exact]
    if len(picked) != 4 or len(set(picked)) != 4 or exact not in picked:
        return None
    return picked, exact


def structure_problem(q: GeneratedQuestion) -> str | None:
    """Check structure of the question (EXM-03)."""
    if not q.text.strip():
        return "empty question"
    if q.type == QuestionType.multiple_choice:
        if len(q.options) != 4 or len(set(normalize(o) for o in q.options)) != 4:
            return "needs 4 distinct options"
        if sum(1 for o in q.options if normalize(o) == normalize(q.correct_answer)) != 1:
            return "needs exactly one correct option"
    elif q.type == QuestionType.true_false:
        if normalize_true_false(q.options, q.correct_answer) is None:
            return "answer must be true or false"
    elif q.type == QuestionType.fill_blank:
        if "___" not in q.text:
            return "fill-in needs a ___ blank"
        if not q.correct_answer.strip():
            return "needs a reference answer"
    elif q.type == QuestionType.short_answer:
        if not q.correct_answer.strip():
            return "needs a reference answer"
    elif q.type == QuestionType.essay:
        if not q.correct_answer.strip():
            return "needs a model answer"
        if q.rubric and sum(c.weight for c in q.rubric) != 100:
            return "rubric weights must add up to 100"
        if len({normalize(c.name) for c in q.rubric}) != len(q.rubric):
            return "rubric criteria need different names"
    return None


def support_ratio(answer: str, passage: str) -> float:
    """Calculate support ratio of answer in passage (EXM-05)."""
    answer_words = _WORD.findall(normalize(answer))
    passage_words = set(_WORD.findall(normalize(passage)))
    valid_answer_words = [w for w in answer_words if len(w) >= 3]
    if not valid_answer_words:
        return 1.0
    matched = sum(1 for w in valid_answer_words if w in passage_words)
    return round(matched / len(valid_answer_words), 3)


def is_supported(q: GeneratedQuestion, passage: str) -> bool:
    """Check if answer is supported by passage (EXM-05)."""
    if q.type == QuestionType.true_false:
        answer = q.text
    elif q.type == QuestionType.fill_blank:
        answer = q.correct_answer.split("|")[0]
    else:
        answer = q.correct_answer
    floor = MIN_ESSAY_SUPPORT if q.type == QuestionType.essay else MIN_SUPPORT
    return support_ratio(answer, passage) >= floor


def dedupe_key(text: str) -> str:
    """Create a deduplication key for text (EXM-05)."""
    return re.sub(r"\W+", "", normalize(text))


# --- Reworded questions for the real exam (EXM-18) ---

MIN_KEPT = 0.4  # share of the original's words a reworded question must keep
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_NEGATION = re.compile(
    r"\b(?:not|no|never|none|neither|nor|cannot|without|khong|chang|chua)\b|n't", re.UNICODE
)


def reword_problem(original: str, reworded: str, q_type: QuestionType, answer: str) -> str | None:
    """Why a reworded question may not replace the original; None when it may (EXM-18).

    The answer key is never reworded, so the new text must still ask for the same thing: same
    blank, same numbers, same polarity, most key words kept, and no answer given away.
    """
    new = reworded.strip()
    if not new or dedupe_key(new) == dedupe_key(original):
        return "not reworded"
    if not 0.5 <= len(new) / max(len(original), 1) <= 2.0:
        return "length changed too much"
    if original.count("___") != new.count("___"):
        return "blank changed"
    if sorted(_NUMBER.findall(original)) != sorted(_NUMBER.findall(new)):
        return "numbers changed"
    if support_ratio(original, new) < MIN_KEPT:
        return "key words lost"
    old_norm, new_norm = normalize(original), normalize(new)
    if len(_NEGATION.findall(old_norm)) % 2 != len(_NEGATION.findall(new_norm)) % 2:
        return "negation changed"
    key = normalize(answer.split("|")[0])
    if q_type != QuestionType.true_false and len(key) >= 3:
        if key in new_norm and key not in old_norm:
            return "answer leaked"
    return None


# --- Source sentence (EXM-21) ---

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
MAX_SNIPPET = 300
MAX_AROUND = 1500


def around(text: str, question: str, answer: str, size: int = MAX_AROUND) -> str:
    """The part of a long text around the sentence that carries the answer (v2 WP08)."""
    if len(text) <= size:
        return text
    sentence = best_sentence(text, question, answer)
    at = max(0, text.find(sentence[:60]) if sentence else 0)
    start = max(0, at - size // 3)
    start = text.rfind("\n", 0, start) + 1 if start else 0
    return text[start : start + size]


# English function words that never belong in a Vietnamese explanation (EXM-22, 2026-11-29:
# Claude Haiku wrote "ghi each dòng của A thành cột"). Terms copied from a passage are nouns and
# are not in this list; text in quotes, brackets or code is skipped.
_ENGLISH_GLUE = frozenset(
    "the each every of is are was were and or but with which that this these those from into "
    "then than because so its their there here when where while what how why also only".split()
)
_QUOTED = re.compile(r"(`[^`]*`|\"[^\"]*\"|“[^”]*”|\([^)]*\)|\[[^\]]*\])")


def stray_english(text: str) -> list[str]:
    """English function words in a text meant to be Vietnamese (EXM-22)."""
    words = re.findall(r"[A-Za-z]+", _QUOTED.sub(" ", text))
    return [w for w in words if w.lower() in _ENGLISH_GLUE]


_LINE_BREAK = re.compile(r"(\S*)\n(?=(\w))")
_GLUED_SYMBOL = re.compile(r"([^\W\d_])([A-Z])(?![^\W\d_])")
# A line that ends with one of these words (or a comma) goes on on the next line, even when that
# line starts with a capital math symbol: "ký hiệu là\nAt (hay AT) là ma trận …"
_GOES_ON = frozenset(
    "là và của hoặc với cho bằng thì nên mà các những một từ khi nếu "
    "is are the of and or with to a an by".split()
)


def _joined(match: re.Match[str]) -> str:
    last, first = match.group(1), match.group(2)
    goes_on = last.endswith(",") or last.lower() in _GOES_ON
    return f"{last} " if first.islower() or goes_on else f"{last}\n"


def _readable(passage: str) -> str:
    """PDF text as sentences a student can read (EXM-21, 2026-11-29): a line break is the PDF
    wrapping a sentence, not its end, when the next line starts lowercase or the line ends with
    a comma or a joining word ("nhân tất\ncả các phần tử" was cut to "cả các phần tử …"), and a
    one-letter math symbol the PDF glued to the word before it gets its space back ("củaA" ->
    "của A")."""
    text = _LINE_BREAK.sub(_joined, passage)
    return _GLUED_SYMBOL.sub(
        lambda m: f"{m.group(1)} {m.group(2)}" if m.group(1).islower() else m.group(0), text
    )


def best_sentence(passage: str, question: str, answer: str) -> str:
    """The sentence of the passage that best matches a question and its answer (EXM-21).

    Answer words count double. With no match at all the start of the passage is returned.
    """
    q_words = {w for w in _WORD.findall(normalize(question)) if len(w) >= 3}
    a_words = {w for w in _WORD.findall(normalize(answer)) if len(w) >= 3}
    best, best_score = "", 0
    for sentence in (s.strip() for s in _SENTENCE.split(_readable(passage))):
        words = set(_WORD.findall(normalize(sentence)))
        score = 2 * len(a_words & words) + len(q_words & words)
        if score > best_score:
            best, best_score = sentence, score
    return (best or passage.strip())[:MAX_SNIPPET]
