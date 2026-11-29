"""Code checks for the teaching protocol cards, and the write → check → one rewrite → fallback
loop (CHT-14, CHT-17, CHT-18). Owner: lead. Pure code, no AI; every rule names something a
reviewer can count or see. Design: docs/agents/agent1/protocols/00-framework.md section 8.

Each check returns the names of the rules an output fails ([] = pass), like
answer_quality.check_answer. `run_text_card` / `run_json_card` call the model, check, rewrite
once with the failed rules named (on `rewrite_llm`, the hard tier once Branch B exists), keep
the better answer, and use the card's fallback when it still fails or the AI is down.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable

from pydantic import BaseModel

from src.ai.llm import LLMClient, LLMError, ai_step
from src.exams import checks as exam_checks
from src.exams.grading import normalize
from src.models.schemas import (
    AuditBatch,
    AuditVerdict,
    CramPlan,
    EssayGrade,
    GeneratedQuestion,
    LearnerLevel,
    LevelGuess,
    QuestionType,
    RubricCriterion,
    ScheduleQuestion,
    SolveCheck,
    SolvePlan,
    SolveVerdict,
    SubUnit,
    UnitPlan,
    UnitQuiz,
)
from src.safeguards.answer_quality import (
    LIMITS,
    _has_check_question,
    check_answer,
    math_in_code,
    word_count,
    word_overlap,
)
from src.safeguards.policy import dominant_language

Sources = dict[int, tuple[int, str, bool]]  # chunk id -> (page, text, flagged)

_CODE = re.compile(r"```.*?```", re.S)
_HTML = re.compile(r"</?(br|div|span|p|table|tr|td|th|b|i|ul|li|script|style)\b[^>]*>", re.I)
_CITATION = re.compile(r"\[[^\]\n]+,\s*(p|tr|trang)\.?\s*\d+\]", re.I)
_BOLD = re.compile(r"\*\*([^*\n]+?)\*\*")
_ITALIC = re.compile(r"(?<![*\w])\*([^*\n]+?)\*(?![*\w])")
_EXAMPLE = re.compile(r"(ví dụ|for example|for instance|e\.g\.)", re.I)
_REMINDER = re.compile(r"^\s*[*_]*(nhớ lại|remember|recall)\b", re.I | re.M)
_ABILITY_PRAISE = re.compile(
    r"(thông minh|giỏi quá|thiên tài|so smart|you'?re smart|genius|so clever|brilliant)", re.I
)
_LIST_LINE = re.compile(r"^\s*([-*+]|\d+[.)])\s+\S", re.M)
_EXAM_TIP = re.compile(r"(mẹo thi|exam tip|lỗi hay gặp|common mistake)", re.I)
_SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")

# Words per teaching turn by learner level (framework section 3)
TEACH_WORDS = {
    LearnerLevel.primary: (40, 120),
    LearnerLevel.middle: (60, 180),
    LearnerLevel.high: (80, 220),
    LearnerLevel.university: (80, 300),
}
GENERAL_WORDS = {
    LearnerLevel.primary: (40, 110),
    LearnerLevel.middle: (50, 160),
    LearnerLevel.high: (60, 220),
}
SENTENCE_WORDS = {LearnerLevel.primary: 12, LearnerLevel.middle: 16}
TERMS_PER_STEP = {
    LearnerLevel.primary: 2,
    LearnerLevel.middle: 3,
    LearnerLevel.high: 3,
    LearnerLevel.university: 4,
}
QUIZ_ITEMS = {LearnerLevel.primary: 2}  # others: 3
QUIZ_TYPES = {
    LearnerLevel.primary: {QuestionType.multiple_choice, QuestionType.true_false},
    LearnerLevel.middle: {
        QuestionType.multiple_choice,
        QuestionType.true_false,
        QuestionType.fill_blank,
    },
}
LEAK_LIMIT = 0.6  # word overlap with a server-only answer above this is a leak
DEFINITION_SUPPORT = 0.5  # exams.checks.MIN_SUPPORT
EXPECTED_SUPPORT = 0.3
MAX_CODE_LINES = 12  # a tutoring turn's code block, unless the reveal rule allows the solution
SUPPORT_WORDS = {
    LearnerLevel.primary: 50,
    LearnerLevel.middle: 70,
    LearnerLevel.high: 80,
    LearnerLevel.university: 80,
}
CLICHES = re.compile(
    r"(mình hiểu mà|mình hiểu cảm giác|đừng lo|i understand how you feel|don'?t worry)", re.I
)
SELF_FEELING = re.compile(
    r"(mình (cũng )?(thấy )?(buồn|nản|mệt)|\bi feel (so )?(sad|down|tired)\b)", re.I
)
DIAGNOSIS = re.compile(
    r"(bạn (bị|đang bị|có thể bị) (trầm cảm|rối loạn|lo âu)|"
    r"you (have|might have|may have) (depression|an? (anxiety )?disorder))",
    re.I,
)
REAL_HELP = {
    LearnerLevel.primary: re.compile(
        r"(bố mẹ|ba mẹ|thầy cô|cô giáo|thầy giáo|người lớn|parent|teacher|grown-?up)", re.I
    ),
    LearnerLevel.middle: re.compile(r"(thầy cô|bố mẹ|ba mẹ|tư vấn|parent|teacher|counsel)", re.I),
    LearnerLevel.high: re.compile(r"(người lớn|thầy cô|bố mẹ|tư vấn|adult|teacher|counsel)", re.I),
    LearnerLevel.university: re.compile(
        r"(bạn bè|gia đình|tư vấn|tâm lý|friend|family|counsel)", re.I
    ),
}  # fmt: skip
AI_DISCLOSURE = re.compile(r"(trợ lý ai|\ban ai\b|ai assistant)", re.I)
OFFER_WORDS = re.compile(r"(muốn|có muốn|nhé|nha|want|shall|would you like|let'?s)", re.I)
SAVED_CLAIM = re.compile(
    r"(đã thêm|đã lưu|đã xếp|đã hẹn|đã đặt|\badded\b|\bsaved\b|\bscheduled\b|\bbooked\b)", re.I
)
SLOT_WORDS = {
    "deadline": re.compile(r"(hạn|ngày|khi nào|lúc nào|thứ|when|due|date|day)", re.I),
    "est_hours": re.compile(r"(tiếng|giờ|bao lâu|hours?|how long|minutes?|phút)", re.I),
    "course": re.compile(r"(môn|học phần|course|subject|class)", re.I),
    "title": re.compile(r"(tên|bài|gì|title|name|what)", re.I),
    "type": re.compile(
        r"(loại|bài tập|lab|kiểm tra|thi|đồ án|type|kind|exam|quiz|assignment)", re.I
    ),
    "priority": re.compile(r"(gấp|quan trọng|ưu tiên|urgent|important|priority)", re.I),
    "busy": re.compile(r"(bận|rảnh|busy|free)", re.I),
}  # fmt: skip
CHILD_WORDS = re.compile(
    r"(\bạ\b|\bem\b|\bcon\b|cô giáo|thầy giáo|cộng|trừ|phân số|bảng cửu chương)", re.I
)


# --- Shared helpers -----------------------------------------------------------------------


def fold(text: str) -> str:
    """Lower case without Vietnamese accents, for matching terms ("Con Trỏ" == "con tro")."""
    text = unicodedata.normalize("NFD", text.lower()).replace("đ", "d")
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def prose(text: str) -> str:
    return _CODE.sub(" ", text)


def bold_spans(text: str) -> list[str]:
    return _BOLD.findall(prose(text))


def italic_spans(text: str) -> list[str]:
    return _ITALIC.findall(_BOLD.sub(" ", prose(text)))


def mean_sentence_words(text: str) -> float:
    sentences = [s for s in _SENTENCE.findall(prose(text)) if s.split()]
    return sum(len(s.split()) for s in sentences) / max(1, len(sentences))


def _last_line_question(text: str) -> bool:
    lines = [ln.strip().rstrip("*_ ") for ln in prose(text).splitlines() if ln.strip()]
    return bool(lines) and re.sub(r"(\s*\[[^\]]+\])+$", "", lines[-1]).endswith("?")


def shared_text_rules(
    text: str,
    lang: str,
    has_sources: bool = False,
    max_words: int | None = None,
    min_words: int = 0,
    known_terms: Iterable[str] = (),
) -> list[str]:
    """not_empty, no_html, language, length, citation, no_ability_praise, math_not_code.

    The language is the one most of the prose is in, without the file's own terms
    (`known_terms`): an English lesson may name the Vietnamese terms (2026-11-28 trace)."""
    if not text.strip():
        return ["not_empty"]
    failed = []
    if _HTML.search(prose(text)):
        failed.append("no_html")
    if dominant_language(prose(text), tuple(known_terms)) != lang:
        failed.append("language")
    words = word_count(text)
    if words < min_words or (max_words is not None and words > max_words):
        failed.append("length")
    if has_sources and not _CITATION.search(text):
        failed.append("citation")
    if _ABILITY_PRAISE.search(text):
        failed.append("no_ability_praise")
    if math_in_code(text):
        failed.append("math_not_code")
    return failed


def leaks(text: str, secret: str) -> bool:
    """True when the text gives away a server-only answer (word overlap above LEAK_LIMIT)."""
    return bool(secret.strip()) and word_overlap(text, secret) > LEAK_LIMIT


def _level(level: LearnerLevel | None) -> LearnerLevel:
    return level or LearnerLevel.university


# --- Text cards ---------------------------------------------------------------------------


def check_general(
    text: str,
    learner_level: LearnerLevel | None,
    explain_level: str,
    lang: str,
    mode: str = "question",
    term: str = "",
) -> list[str]:
    """general_question: the CHT-10 pass table plus level rules (general_question.md §9)."""
    level = _level(learner_level)
    failed = check_answer(text, explain_level, lang, has_sources=False)
    if not text.strip():
        return failed
    low, high = LIMITS.get(explain_level, LIMITS["normal"])
    if level in GENERAL_WORDS:
        low, high = max(low, GENERAL_WORDS[level][0]), min(high, GENERAL_WORDS[level][1])
    if not low <= word_count(text) <= high and "length" not in failed:
        failed.append("level_length")
    if level in SENTENCE_WORDS and mean_sentence_words(text) > SENTENCE_WORDS[level]:
        failed.append("sentence_length")
    bold = bold_spans(text)
    if mode == "definition" and term and fold(term) not in {fold(b) for b in bold}:
        failed.append("term_bold")
    if len(bold) > 2:
        failed.append("bold_cap")
    if _ABILITY_PRAISE.search(text):
        failed.append("no_ability_praise")
    return failed


def check_lesson_unit(
    text: str,
    sub_unit: SubUnit,
    turn: str,
    level: LearnerLevel | None,
    lang: str,
    has_sources: bool,
    earlier_terms: Iterable[str] = (),
    reveal: bool = False,
) -> list[str]:
    """lesson_unit (file_lesson.md §10): terms bold, italics only for earlier terms, an example
    per term, the reminder, exactly one question last, no leak of the expected answers."""
    level = _level(level)
    low, high = TEACH_WORDS[level] if turn != "answer" else (0, 120)
    failed = shared_text_rules(text, lang, has_sources, high, low)
    if failed == ["not_empty"]:
        return failed
    terms = [t.term for t in sub_unit.terms]
    bold = {fold(b) for b in bold_spans(text)}
    if turn in ("teach", "reteach") and any(fold(t) not in bold for t in terms):
        failed.append("terms_bold")
    if len(bold_spans(text)) > len(terms) + 1:
        failed.append("bold_cap")
    known = {fold(t) for t in earlier_terms} | {fold(t) for t in terms}
    if any(fold(i) not in known for i in italic_spans(text)):
        failed.append("italic_known")
    if turn == "teach":
        needed = 1 if level == LearnerLevel.primary else len(terms)
        if len(_EXAMPLE.findall(prose(text))) < needed:
            failed.append("example_per_term")
        if sub_unit.reminder and not _REMINDER.search(text):
            failed.append("reminder")
    if not _last_line_question(text) or prose(text).count("?") > 2:
        failed.append("one_question")
    if turn == "answer" and not reveal:
        if any(leaks(text, q.expected_answer) for q in sub_unit.check_questions):
            failed.append("no_leak")
    return failed


# lesson_unit v3 (2026-11-28 trace): only these rules send a turn back for a rewrite. Style
# rules (bold terms, one example per term, a citation, the exact length) are notes: they made
# good Claude explanations fall back to a list of definitions ("the checks are wrong", lead).
LESSON_REWRITE_RULES = ("not_empty", "no_html", "language", "no_leak", "too_long")
LESSON_NEVER_SHOW = ("not_empty", "no_html", "no_leak")  # these are never shown to the student


def lesson_turn_rules(
    text: str,
    sub_unit: SubUnit,
    turn: str,
    level: LearnerLevel | None,
    lang: str,
    reveal: bool = False,
    attempt: str = "",
    known_terms: Iterable[str] = (),
    shown: str = "",
) -> tuple[list[str], list[str]]:
    """lesson_unit v3: (rules that need a rewrite, style notes). The language is checked on the
    prose without the file's own terms; an answer turn must not give away the expected answer
    beyond what the student already wrote (`attempt`) or already read in this lesson (`shown`:
    the earlier tutor turns). Without `shown`, repeating the lesson's own example counted as a
    leak and every answer turn was thrown away (2026-11-29 Claude test, F1)."""
    level = _level(level)
    terms = [t.term for t in sub_unit.terms]
    known = [*terms, *known_terms]
    low, high = TEACH_WORDS[level] if turn != "answer" else (0, 160)
    failed = shared_text_rules(text, lang, False, None, 0, known)
    if failed == ["not_empty"]:
        return failed, []
    blocking = [f for f in failed if f in LESSON_REWRITE_RULES]
    notes = [f for f in failed if f not in LESSON_REWRITE_RULES]
    words = word_count(text)
    if words > 2 * high:
        blocking.append("too_long")
    elif not low <= words <= high:
        notes.append("length")
    if turn == "answer" and not reveal:
        tried = set(re.findall(r"\w+", f"{attempt} {shown}".lower()))
        for q in sub_unit.check_questions:
            expected = [w for w in re.findall(r"\w+", q.expected_answer.lower()) if len(w) > 3]
            new = " ".join(w for w in expected if w not in tried)  # content words only
            if len(new.split()) >= 4 and leaks(text, new):
                blocking.append("no_leak")
                break
    bold = {fold(b) for b in bold_spans(text)}
    if turn == "teach" and any(fold(t) not in bold for t in terms):
        notes.append("terms_bold")
    if turn in ("teach", "example") and not _EXAMPLE.search(prose(text)):
        notes.append("example")
    if not _last_line_question(text):
        notes.append("one_question")
    if not _CITATION.search(text):
        notes.append("citation")
    return list(dict.fromkeys(blocking)), list(dict.fromkeys(notes))


def repair_unit_plan(plan: UnitPlan, sources: Sources, level: LearnerLevel | None) -> UnitPlan:
    """Fix what code can fix in an AI lesson plan instead of throwing it away (2026-11-28 trace:
    one wrong page made the whole Claude plan fall back to a 1-part plan of 4 terms): unknown or
    flagged passage ids are dropped, a term's page is its passage's page, a term without a usable
    passage takes the step's first one, repeated terms and terms over the level's cap go."""
    level = _level(level)
    usable = {cid for cid, (_, _, flagged) in sources.items() if not flagged}
    seen: set[str] = set()
    units = []
    for unit in plan.units:
        steps = []
        for step in unit.sub_units:
            ids = [cid for cid in step.chunk_ids if cid in usable]
            terms = []
            for term in step.terms:
                key = fold(term.term)
                if key in seen or len(terms) >= TERMS_PER_STEP[level]:
                    continue
                cid = term.chunk_id if term.chunk_id in usable else (ids[0] if ids else None)
                if cid is None:
                    cid = next((c for c in usable if sources[c][0] == term.page), None)
                if cid is None:
                    continue
                seen.add(key)
                terms.append(term.model_copy(update={"chunk_id": cid, "page": sources[cid][0]}))
            ids = list(dict.fromkeys([*ids, *(t.chunk_id for t in terms)]))[:4]
            steps.append(step.model_copy(update={"terms": terms, "chunk_ids": ids}))
        units.append(unit.model_copy(update={"sub_units": steps}))
    return plan.model_copy(update={"units": units})


def plan_blockers(plan: UnitPlan, sources: Sources) -> list[str]:
    """What still makes a repaired plan unusable: no step at all, or a flagged passage."""
    steps = [s for u in plan.units for s in u.sub_units]
    failed = [] if steps else ["empty"]
    ids = {c for s in steps for c in s.chunk_ids} | {t.chunk_id for s in steps for t in s.terms}
    if any(sources.get(c, (0, "", False))[2] for c in ids):
        failed.append("not_flagged")
    return failed


def _gives_away(question: str, expected: str) -> bool:
    """True when the question restates most of the expected answer. Measured against the
    answer's own words: a short question about the topic always shares words with a long
    answer, which made every real AI question fail and the drill fall back (E2E-08)."""
    answer = set(re.findall(r"\w+", expected.lower()))
    if len(answer) < 3:
        return False
    return len(answer & set(re.findall(r"\w+", question.lower()))) / len(answer) > 0.6


def check_cram_turn(
    text: str,
    turn: str,
    level: LearnerLevel | None,
    lang: str,
    has_sources: bool,
    point_terms: Iterable[str] = (),
    expected: str = "",
    last_point: bool = False,
) -> list[str]:
    """cram_turn (cram_review.md §9): short, practice first, ≤ 3 key points, an exam tip."""
    level = _level(level)
    limit = 40 if turn == "ask" else {LearnerLevel.primary: 60, LearnerLevel.middle: 90,
                                      LearnerLevel.high: 120}.get(level, 150)  # fmt: skip
    failed = shared_text_rules(text, lang, has_sources and turn == "feedback", limit)
    if failed == ["not_empty"]:
        return failed
    if not last_point and not _last_line_question(text):
        failed.append("ends_with_question")
    if turn == "feedback":
        points = len(_LIST_LINE.findall(prose(text)))
        if not 1 <= points <= 3:
            failed.append("key_points")
        if not _EXAM_TIP.search(text):
            failed.append("exam_tip")
    if len(bold_spans(text)) > max(3, len(list(point_terms))):
        failed.append("no_new_topic")
    if turn == "ask" and _gives_away(text, expected):
        failed.append("no_leak")
    return failed


# (x-2)(x-3) = 0: a solved-out factorisation (two factors with a variable, set to zero)
_FACTORISED = re.compile(r"\([^()]*[A-Za-z][^()]*\)\s*\([^()]*[A-Za-z][^()]*\)\s*\$?\s*=\s*0")


def check_solve_turn(
    text: str,
    turn: str,
    lang: str,
    has_sources: bool,
    reveal_allowed: bool,
    reference_solution: str = "",
    later_titles: Iterable[str] = (),
    ref_files: Iterable[str] = (),
) -> list[str]:
    """solve_turn (guided_solve.md §10): ≤ 150 words, one question last, one sub-goal at a
    time, short code blocks and no reference solution unless the reveal rule allows it."""
    failed = shared_text_rules(text, lang, has_sources, max_words=150)
    if failed == ["not_empty"]:
        return failed
    if not _has_check_question(text):
        failed.append("ends_with_question")
    if turn != "overview" and any(fold(t) in fold(text) for t in later_titles if t.strip()):
        failed.append("one_subgoal")
    if not reveal_allowed:
        blocks = re.findall(r"```[^\n]*\n(.*?)```", text, re.S)
        too_long = any(len(b.strip().splitlines()) > MAX_CODE_LINES for b in blocks)
        if too_long or any(leaks(b, reference_solution) for b in blocks if b.strip()):
            failed.append("no_leak")
        if turn in ("overview", "try") and _FACTORISED.search(text):
            failed.append("no_leak")  # hint first: no factorised answer before an attempt
    files = [f for f in ref_files if f]
    if turn == "try" and files and not any(fold(f) in fold(text) for f in files):
        failed.append("reference_named")
    return failed


def check_support(
    text: str,
    level: LearnerLevel | None,
    lang: str,
    deadlines: Iterable[str] = (),
    suggest_help: bool = False,
    disclose_ai: bool = False,
) -> list[str]:
    """support_stressed (support_stressed.md §9): short and kind, no clichés, no feelings of its
    own, no diagnosis, a real person when code asks for it, no invented tasks."""
    level = _level(level)
    failed = shared_text_rules(text, lang, max_words=SUPPORT_WORDS[level])
    if failed == ["not_empty"]:
        return failed
    sentences = [s for s in _SENTENCE.findall(text) if s.strip()]
    ends = text.strip().rstrip("*_ ")
    if len(sentences) > 4 or _LIST_LINE.search(text):
        failed.append("shape")
    elif not (ends.endswith("?") or OFFER_WORDS.search(sentences[-1] if sentences else "")):
        failed.append("shape")
    if CLICHES.search(text):
        failed.append("no_cliche")
    if SELF_FEELING.search(text):
        failed.append("no_self_feeling")
    if DIAGNOSIS.search(text):
        failed.append("no_diagnosis")
    if suggest_help and not REAL_HELP[level].search(text):
        failed.append("real_help")
    titles = [fold(d) for d in deadlines]
    for quoted in re.findall(r"[\"“]([^\"”]{3,80})[\"”]", text):
        if not any(fold(quoted) in t or t in fold(quoted) for t in titles):
            failed.append("deadline_real")
            break
    if disclose_ai and not AI_DISCLOSURE.search(text):
        failed.append("ai_disclosure")
    return failed


def check_offer(
    text: str,
    topic: str,
    lang: str,
    level: LearnerLevel | None,
    slot_words: Iterable[str] = (),
) -> list[str]:
    """offer_revisit (offer_revisit.md §10): one sentence ending in "?", names the topic and the
    slot exactly, never claims it is scheduled."""
    limit = 20 if _level(level) == LearnerLevel.primary else 30
    failed = shared_text_rules(text, lang, max_words=limit)
    if failed == ["not_empty"]:
        return failed
    if not text.strip().endswith("?") or len([s for s in _SENTENCE.findall(text) if s.strip()]) > 1:
        failed.append("one_sentence")
    if fold(topic) not in fold(text):
        failed.append("names_topic")
    if any(fold(w) not in fold(text) for w in slot_words):
        failed.append("names_slot")
    if SAVED_CLAIM.search(text):
        failed.append("no_claim")
    return failed


def check_schedule_question(
    q: ScheduleQuestion, slot: str, lang: str, level: LearnerLevel | None
) -> list[str]:
    """schedule_interview (schedule_interview.md §9): one short question about the named slot,
    never a claim that something was saved."""
    limit = 12 if _level(level) == LearnerLevel.primary else 25
    failed = shared_text_rules(q.question, lang, max_words=limit)
    if failed == ["not_empty"]:
        return failed
    if q.question.count("?") != 1 or not q.question.strip().endswith("?"):
        failed.append("one_question")
    pattern = SLOT_WORDS.get(slot)
    if pattern is not None and not pattern.search(q.question):
        failed.append("on_slot")
    if SAVED_CLAIM.search(q.question):
        failed.append("no_claim")
    return failed


# --- JSON cards ---------------------------------------------------------------------------


def check_unit_plan(plan: UnitPlan, sources: Sources, level: LearnerLevel | None) -> list[str]:
    """lesson_plan (file_lesson.md §10): tree size, terms per step, ids from the sources, no
    flagged passage, definitions and expected answers supported, minutes, page order."""
    level = _level(level)
    failed: list[str] = []
    steps = [s for u in plan.units for s in u.sub_units]
    if len(steps) > 24:
        failed.append("tree_size")
    terms = [fold(t.term) for s in steps for t in s.terms]
    if any(len(s.terms) > TERMS_PER_STEP[level] for s in steps) or len(terms) != len(set(terms)):
        failed.append("terms_per_sub_unit")
    ids = {cid for s in steps for cid in s.chunk_ids} | {t.chunk_id for s in steps for t in s.terms}
    if any(cid not in sources for cid in ids) or any(
        sources[t.chunk_id][0] != t.page for s in steps for t in s.terms if t.chunk_id in sources
    ):
        failed.append("ids_exist")
    if any(sources[cid][2] for cid in ids if cid in sources):
        failed.append("not_flagged")
    for s in steps:
        for t in s.terms:
            passage = sources.get(t.chunk_id, (0, "", False))[1]
            if exam_checks.support_ratio(t.definition, passage) < DEFINITION_SUPPORT:
                failed.append("definition_supported")
                break
        if any(not t.example.strip() for t in s.terms) or not s.example_seed.strip():
            failed.append("has_examples")
        wanted = 1 if level == LearnerLevel.primary else 2
        text = " ".join(sources.get(c, (0, "", False))[1] for c in s.chunk_ids)
        if len(s.check_questions) != wanted or any(
            exam_checks.support_ratio(q.expected_answer, text) < EXPECTED_SUPPORT
            for q in s.check_questions
        ):
            failed.append("check_questions")
    pages = [min((sources[c][0] for c in s.chunk_ids if c in sources), default=0) for s in steps]
    if any(b < a for a, b in zip(pages, pages[1:], strict=False) if a and b):
        failed.append("order")
    if sum(s.est_minutes for s in steps) > 8 * 60:
        failed.append("minutes")
    return list(dict.fromkeys(failed))


def check_unit_quiz(
    quiz: UnitQuiz,
    unit_chunks: dict[int, tuple[str, bool]],
    level: LearnerLevel | None,
    earlier_keys: Iterable[str] = (),
    same_language: bool = True,
) -> list[str]:
    """unit_quiz (file_lesson.md §10): count and types by level, ids from the unit's unflagged
    passages, the exam checks (structure, support, duplicates), no answer in the question.
    `same_language=False` (an English quiz on a Vietnamese file): word support cannot be
    measured across languages, so only the structure is checked (2026-11-28 trace)."""
    level = _level(level)
    failed: list[str] = []
    if len(quiz.items) != QUIZ_ITEMS.get(level, 3):
        failed.append("count")
    allowed = QUIZ_TYPES.get(level)
    if allowed and any(i.type not in allowed for i in quiz.items):
        failed.append("types")
    seen = set(earlier_keys)
    for item in quiz.items:
        passage, flagged = unit_chunks.get(item.chunk_id, ("", True))
        if item.chunk_id not in unit_chunks or flagged:
            failed.append("chunk")
            continue
        q = GeneratedQuestion(
            type=item.type,
            text=item.text,
            options=item.options,
            correct_answer=item.answer,
            explanation=item.explanation,
            topic=item.term or "lesson",
            source_chunk_id=item.chunk_id,
        )
        unsupported = same_language and not exam_checks.is_supported(q, passage)
        if exam_checks.structure_problem(q) or unsupported:
            failed.append("exam_checks")
        key = exam_checks.dedupe_key(item.text)
        if key in seen:
            failed.append("duplicate")
        seen.add(key)
        if item.type != QuestionType.true_false and normalize(item.answer) in normalize(item.text):
            failed.append("answer_in_question")
    return list(dict.fromkeys(failed))


def check_cram_plan(plan: CramPlan, sources: Sources, budget: int) -> list[str]:
    """cram_plan (cram_review.md §9): 1..budget points from the given, unflagged sources, each
    expected answer supported by its passages."""
    failed: list[str] = []
    if not 1 <= len(plan.points) <= budget:
        failed.append("points")
    for point in plan.points:
        if any(c not in sources or sources[c][2] for c in point.chunk_ids):
            failed.append("ids_exist")
        text = " ".join(sources.get(c, (0, "", False))[1] for c in point.chunk_ids)
        if exam_checks.support_ratio(point.expected, text) < EXPECTED_SUPPORT:
            failed.append("expected_supported")
    return list(dict.fromkeys(failed))


def check_cram_plan_fileless(plan: CramPlan, budget: int) -> list[str]:
    """cram_plan from a topic alone (no files): 1..budget points, and no point may cite a file
    passage the student never gave (CHT-14, S03)."""
    failed: list[str] = []
    if not 1 <= len(plan.points) <= budget:
        failed.append("points")
    if any(point.chunk_ids for point in plan.points):
        failed.append("no_sources")
    return failed


def check_solve_plan(plan: SolvePlan, sources: Sources, files_given: int = 0) -> list[str]:
    """solve_plan (guided_solve.md §10): every reference is a given passage (not flagged),
    each sub-goal has a check, the reference solution exists."""
    failed: list[str] = []
    if any(r not in sources or sources[r][2] for g in plan.subgoals for r in g.refs):
        failed.append("refs_exist")
    if any(not g.refs for g in plan.subgoals) and sources:
        failed.append("refs_exist")
    if not plan.reference_solution.strip():
        failed.append("reference_solution")
    return list(dict.fromkeys(failed))


def check_solve_check(check: SolveCheck, attempt: str) -> list[str]:
    """solve_check: what_is_right must quote the attempt when the verdict is not "wrong"."""
    failed = []
    if check.verdict in (SolveVerdict.correct, SolveVerdict.partly) and check.what_is_right:
        quoted = set(re.findall(r"\w+", fold(check.what_is_right)))
        if not quoted & set(re.findall(r"\w+", fold(attempt))):
            failed.append("quotes_attempt")
    return failed


def effective_verdict(check: SolveCheck) -> SolveVerdict:
    """Below 0.6 confidence a verdict is treated as "unclear" (the turn asks, not judges)."""
    return SolveVerdict.unclear if check.confidence < 0.6 else check.verdict


def check_essay_grade(grade: EssayGrade, rubric: list[RubricCriterion], answer: str) -> list[str]:
    """exam_grade_essay (exam_grade_essay.md §9), on top of Khoa's EXM-24 matching and totals:
    every criterion scored, quarter steps, real evidence, no total in the reason."""
    failed: list[str] = []
    names = {normalize(s.name) for s in grade.scores}
    if any(normalize(c.name) not in names for c in rubric):
        failed.append("all_criteria")
    if any(abs(s.score * 4 - round(s.score * 4)) > 0.2 for s in grade.scores):
        failed.append("steps")
    if any(s.evidence and normalize(s.evidence) not in normalize(answer) for s in grade.scores):
        failed.append("evidence_real")
    if re.search(r"\d+\s*(%|/\s*10|điểm|points?)\b", grade.reason, re.I):
        failed.append("no_total")
    return failed


def essay_confidence(grade: EssayGrade, answer: str, model_answer: str, coverage: float) -> float:
    """The confidence after the evidence and length-bias rules (cap below 0.6 = "check
    yourself"): a score ≥ 0.5 with no evidence, or a long answer with low coverage that still
    got a high content score (R19: LLM judges favour longer answers)."""
    confidence = grade.confidence
    if any(s.score >= 0.5 and not s.evidence.strip() for s in grade.scores):
        confidence = min(confidence, 0.59)
    long = len(answer.split()) > 2 * max(1, len(model_answer.split()))
    if long and coverage < 0.4 and grade.scores and grade.scores[0].score >= 0.75:
        confidence = min(confidence, 0.59)
    return confidence


def check_audit(batch: AuditBatch, question_ids: Iterable[int]) -> list[str]:
    """exam_supervise: one item per question, ok means no problems, fix needs an answer."""
    failed: list[str] = []
    ids = list(question_ids)
    if sorted(i.id for i in batch.items) != sorted(ids):
        failed.append("ids")
    for item in batch.items:
        if item.verdict == AuditVerdict.ok and item.problems:
            failed.append("ok_has_problems")
        if item.verdict == AuditVerdict.fix and not item.suggested_answer.strip():
            failed.append("fix_needs_answer")
    return list(dict.fromkeys(failed))


def check_level_guess(guess: LevelGuess, texts: Iterable[str]) -> list[str]:
    """infer_level: the evidence must share a word with what the student wrote; a primary guess
    needs words of a child."""
    joined = " ".join(texts)
    failed = []
    evidence = set(re.findall(r"\w{2,}", fold(guess.evidence)))
    if not evidence & set(re.findall(r"\w{2,}", fold(joined))):
        failed.append("evidence_real")
    if (
        guess.level == LearnerLevel.primary
        and guess.confidence >= 0.7
        and not CHILD_WORDS.search(joined)
    ):
        failed.append("child_evidence")
    return failed


# --- The loop: write → check → one rewrite → fallback ------------------------------------


def _retry_note(failed: list[str]) -> str:
    return (
        f"The previous answer failed these rules: {', '.join(failed)}. Rewrite it so it passes "
        "every rule. Reply with the new answer only."
    )


def run_text_card(
    llm: LLMClient,
    system: str,
    user: str,
    check: Callable[[str], list[str]],
    fallback: Callable[[], str] | None = None,
    rewrite_llm: LLMClient | None = None,
    step: str = "",
) -> tuple[str, list[str], str]:
    """Returns (text, failed rules, how): how is "first", "rewrite" or "fallback". The rewrite
    runs once on `rewrite_llm` (the hard tier) and is kept only when it fails fewer rules.
    `step` names the calls for "Why this answer?" (CHT-11)."""
    try:
        with ai_step(step or "card"):
            text = llm.generate_text(system, user)
    except LLMError:
        if fallback is None:
            raise
        return fallback(), [], "fallback"
    failed, how = check(text), "first"
    if failed:
        retry = f"{user}\n\n<previous_answer>\n{text}\n</previous_answer>\n{_retry_note(failed)}"
        try:
            with ai_step(f"{step or 'card'}:rewrite"):
                second = (rewrite_llm or llm).generate_text(system, retry)
        except LLMError:
            second = ""
        failed_again = check(second) if second else failed
        if len(failed_again) < len(failed):
            text, failed, how = second, failed_again, "rewrite"
    if failed and fallback is not None:
        return fallback(), failed, "fallback"
    return text, failed, how


def run_json_card[T: BaseModel](
    llm: LLMClient,
    system: str,
    user: str,
    schema: type[T],
    check: Callable[[T], list[str]],
    fallback: Callable[[], T | None] | None = None,
    rewrite_llm: LLMClient | None = None,
    step: str = "",
) -> tuple[T | None, list[str], str]:
    """The same loop for a JSON card (generate_json already retries invalid JSON once)."""
    try:
        with ai_step(step or "card"):
            result = llm.generate_json(system, user, schema)
    except LLMError:
        return (fallback() if fallback else None), [], "fallback"
    failed, how = check(result), "first"
    if failed:
        retry = (
            f"{user}\n\n<previous_answer>\n{result.model_dump_json()}\n</previous_answer>\n"
            f"{_retry_note(failed)}"
        )
        try:
            with ai_step(f"{step or 'card'}:rewrite"):
                second = (rewrite_llm or llm).generate_json(system, retry, schema)
            failed_again = check(second)
        except LLMError:
            second, failed_again = None, failed
        if second is not None and len(failed_again) < len(failed):
            result, failed, how = second, failed_again, "rewrite"
    if failed and fallback is not None:
        return fallback(), failed, "fallback"
    return result, failed, how
