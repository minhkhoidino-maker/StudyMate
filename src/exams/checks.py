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


EXERCISE_THRESHOLD = 0.35

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]+\)")
_BLOCK_LATEX_RE = re.compile(
    r"\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\begin\{[^}]+\}[\s\S]+?\\end\{[^}]+\}",
)
_INLINE_LATEX_RE = re.compile(r"(?<!\\)\$([^$\n]+?)(?<!\\)\$|\\\(([^)\n]+?)\\\)")
_LATEX_CMD_RE = re.compile(
    r"\\(?:frac|dfrac|int|iint|sum|prod|lim|sqrt|sin|cos|tan|log|ln|vec|matrix|det)\b",
)
_CURRENCY_INNER_RE = re.compile(
    r"^\s*\d[\d,.\s]*(?:%|k|m|b|usd|vnd|eur)?\s*$|^\s*\d[\d,.\s]+\s+[a-zA-Z]{2,}",
    re.IGNORECASE,
)
_MATH_SYM_RE = re.compile(r"[∑∫√≤≥≠≈×÷±∞∈∉∪∩∀∃⇒⇔]")
_EQ_CAND_RE = re.compile(r"([^\n=]{1,35})\s*=\s*([^\n=]{1,60})")
_PROSE_RHS_RE = re.compile(r"^\s*[A-Za-zÀ-ỹ]{3,}(?:\s+[A-Za-zÀ-ỹ]{2,}){1,}\s*$")
_FENCE_RE = re.compile(r"```([a-zA-Z0-9_+.-]*)\n([\s\S]*?)```")
_CODE_LANGS = {"py", "python", "js", "ts", "java", "c", "cpp", "c++", "cs", "go", "rs", "sql"}
_CODE_LINE_RE = re.compile(
    r"^\s*(?:def\s+\w+\s*\(|for\s+\w+\s+in\s+|for\s*\(|while\s*\(|class\s+\w+[:({]"
    r"|return\s+[A-Za-z0-9_(\[\"\'-])",
    re.MULTILINE,
)
_EX_LABEL_RE = re.compile(
    r"\b(?:bài\s+tập|bài\s+toán|phiếu\s+bài\s+tập|bài\s+thực\s+hành|"
    r"câu\s+\d+|dạng\s+\d+|ví\s+dụ\s+\d+|"
    r"exercise\s*\d*|problem\s*\d*|homework|practice\s+problem|example\s+\d+|lab\s*\d+)\b",
    re.IGNORECASE,
)
_EX_TITLE_RE = re.compile(
    r"\b(?:bài\s+tập|bài\s+toán|công\s+thức|thực\s+hành|luyện\s+tập|"
    r"exercise|problem|formula|formulas|practice|homework|worksheet)\b",
    re.IGNORECASE,
)
_EX_VERB_RE = re.compile(
    r"\b(?:tính|giải|chứng\s+minh|rút\s+gọn|biến\s+đổi|khảo\s+sát|biện\s+luận|"
    r"solve|calculate|compute|prove|evaluate|derive|simplify|trace|implement|differentiate|integrate)\b",
    re.IGNORECASE,
)
_EX_STEP_RE = re.compile(
    r"^\s*(?:\d+[.)]|[a-d]\)|bước\s*\d+|step\s*\d+)\s+\S", re.MULTILINE | re.IGNORECASE
)


def _clean_for_signal(text: str) -> str:
    s = _strip_source_tags(text or "")
    s = _MD_LINK_RE.sub(r"\1", s)
    return _URL_RE.sub(" ", s)


def _count_formulas(text: str) -> tuple[int, int]:
    """Return (strong_formula_count, short_symbol_count), ignoring currency like $10."""
    strong = len(_BLOCK_LATEX_RE.findall(text))
    no_blocks = _BLOCK_LATEX_RE.sub(" ", text)
    short = 0
    for m in _INLINE_LATEX_RE.finditer(no_blocks):
        inner = m.group(1) if m.group(1) is not None else (m.group(2) or "")
        if m.group(1) is not None and inner != inner.strip():
            continue
        if _CURRENCY_INNER_RE.match(inner):
            continue
        if _LATEX_CMD_RE.search(inner) or re.search(r"[=+\-*/^_{}<>]", inner):
            strong += 1
        elif len(inner.strip()) <= 8:
            short += 1
        else:
            strong += 1
    strong += len(_LATEX_CMD_RE.findall(_INLINE_LATEX_RE.sub(" ", no_blocks)))
    return strong, short


def _count_math_ops(text: str) -> int:
    """Count math operators/equations while skipping abbreviation pairs (CPU = Central...)."""
    no_code = _FENCE_RE.sub(" ", text)
    ops = len(_MATH_SYM_RE.findall(no_code))
    for m in _EQ_CAND_RE.finditer(no_code):
        lhs, rhs = m.group(1).strip(), m.group(2).strip()
        if not lhs or not rhs:
            continue
        if _PROSE_RHS_RE.match(rhs) and not re.search(r"[\d+\-*/^\\∑∫√]", lhs):
            continue
        if re.search(r"[\d+\-*/^\\∑∫√()]", f"{lhs} {rhs}"):
            ops += 1
    return ops


def _count_code(text: str) -> int:
    """Count algorithmic code blocks/lines, ignoring prose-quote fences."""
    blocks = 0
    for m in _FENCE_RE.finditer(text):
        lang, body = m.group(1).strip().lower(), m.group(2)
        if lang in _CODE_LANGS:
            blocks += 1
        elif lang in ("", "text", "txt", "md", "markdown"):
            if len(_CODE_LINE_RE.findall(body)) >= 2 or re.search(r"[;{}]|=>|->", body):
                blocks += 1
    no_fences = _FENCE_RE.sub(" ", text)
    lines = len(_CODE_LINE_RE.findall(no_fences))
    return blocks + (1 if lines >= 2 else 0)


def exercise_signal(text: str, title: str = "", format_name: str = "") -> float:
    """Estimate [0.0, 1.0] how strongly a piece of material involves exercises or formulas."""
    del format_name  # keep signature compatible; never boost theory quizzes on format alone
    body = _clean_for_signal(text)
    head = _clean_for_signal(title).strip()
    combined = f"{head}\n{body}".strip()
    if not combined:
        return 0.0

    strong_formulas, short_symbols = _count_formulas(combined)
    math_ops = _count_math_ops(combined)
    codes = _count_code(body)
    labels = len(_EX_LABEL_RE.findall(combined))
    title_ex = bool(_EX_TITLE_RE.search(head) or _EX_LABEL_RE.search(head))
    verbs = len(_EX_VERB_RE.findall(combined))
    steps = len(_EX_STEP_RE.findall(body))

    hard_signal = (
        strong_formulas >= 1 or math_ops >= 2 or codes >= 1 or labels >= 1 or title_ex
    )

    score = 0.0
    score += min(0.50, strong_formulas * 0.16)
    score += min(0.10, short_symbols * 0.03)
    score += min(0.28, math_ops * 0.08)
    score += min(0.30, codes * 0.18)
    score += min(0.35, labels * 0.14)
    score += min(0.24, verbs * 0.08)
    if title_ex:
        score += 0.22
    if hard_signal and verbs >= 1 and steps >= 2:
        score += min(0.16, steps * 0.04)

    words = len(_ALPHA_WORD.findall(body))
    scale = max(1.0, words / 180.0)
    if words > 180:
        score = score / (scale**0.5)
    if not hard_signal:
        score = min(0.24, score)
    return min(1.0, round(score, 3))


def exercise_profile(
    source_scores: list[tuple[int, float]] | list[float],
) -> tuple[str, float]:
    """Return ('none' | 'light_exercise' | 'mixed_exercise' | 'heavy_exercise', volume_share)."""
    if not source_scores:
        return "none", 0.0
    pairs: list[tuple[int, float]] = [
        (max(1, int(item[0])), float(item[1]))
        if isinstance(item, tuple)
        else (1, float(item))
        for item in source_scores
    ]
    total_w = sum(w for w, _ in pairs)
    if total_w <= 0:
        return "none", 0.0
    ex_w = sum(w for w, s in pairs if s >= EXERCISE_THRESHOLD)
    if ex_w == 0:
        return "none", 0.0
    share = ex_w / total_w
    if share < 0.15:
        return "none", round(share, 3)
    if share < 0.45:
        return "light_exercise", round(share, 3)
    if share < 0.75:
        return "mixed_exercise", round(share, 3)
    return "heavy_exercise", round(share, 3)


def smart_excerpt(text: str, max_chars: int) -> str:
    """Keep intro context plus highest-exercise sections when `text` exceeds `max_chars`."""
    raw = (text or "").strip()
    if len(raw) <= max_chars or max_chars <= 0:
        return raw
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    if len(paragraphs) <= 1:
        return raw[:max_chars]

    # Merge bare markdown headings with their following paragraph so headings stay attached
    blocks: list[str] = []
    pending_head = ""
    for p in paragraphs:
        if re.match(r"^#{1,6}\s+\S", p) and "\n" not in p:
            pending_head = f"{pending_head}\n{p}".strip() if pending_head else p
            continue
        blocks.append(f"{pending_head}\n{p}".strip() if pending_head else p)
        pending_head = ""
    if pending_head:
        blocks.append(pending_head)
    if len(blocks) <= 1:
        return raw[:max_chars]

    intro_cap = int(max_chars * 0.4)
    chosen: dict[int, str] = {}
    used = 0
    for idx, blk in enumerate(blocks):
        if used + len(blk) > intro_cap and chosen:
            break
        chosen[idx] = blk[:max_chars]
        used += len(chosen[idx])

    rest = [
        (exercise_signal(blk), idx, blk)
        for idx, blk in enumerate(blocks)
        if idx not in chosen
    ]
    rest.sort(key=lambda item: (-item[0], item[1]))
    for _, idx, blk in rest:
        sep = 4 if chosen else 0
        rem = max_chars - used - sep
        if rem < 120:
            break
        piece = blk[:rem]
        chosen[idx] = piece
        used += len(piece) + sep

    ordered_indices = sorted(chosen)
    out: list[str] = []
    prev_idx = None
    for idx in ordered_indices:
        if prev_idx is not None and idx > prev_idx + 1:
            out.append("...")
        out.append(chosen[idx])
        prev_idx = idx
    return "\n\n".join(out)[:max_chars]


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
