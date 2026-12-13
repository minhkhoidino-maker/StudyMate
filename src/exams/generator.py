"""A07 question generation (v2 WP08): questions made from assets by rules, best ones first.

Spec: docs/v2/04 Algorithms/A07 Question generation.md. Pure functions: no database, no AI.

Everything becomes a *fact* first: something the student should know, with the term to ask for.
Facts come from the student's own quiz items and flash cards, from comparison panels, from
definitions ("X là …", "X is …") and from sentences with a key term (the cloze rules of
`fallback.py`). One fact can be asked in several ways. Far more candidates are made than needed;
each is checked and scored, and only the best are kept.
"""

import random
import re
from collections import Counter
from collections.abc import Iterable
from math import log
from typing import Any

from src.books.assets import asset_text
from src.exams import checks, templates
from src.exams.difficulty import TARGETS, estimate
from src.exams.fallback import build_questions
from src.exams.grading import default_rubric, is_vietnamese, key_words, normalize
from src.models.schemas import Difficulty, GeneratedQuestion, QuestionDraft, QuestionType

Q = QuestionType
MAX_TERM_WORDS = 6
MIN_DEFINITION_WORDS = 4
OVER_GENERATE = 4  # cloze candidates per wanted question
QUESTIONS_PER_100_WORDS = 2
WEAK_BOOST = 2.0
MAX_REFERENCE = 600  # characters of a reference answer
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_MARKUP = re.compile(r"\*\*|__|`|^\s{0,3}(?:#{1,6}|>|[-*+•]|\d+[.)])\s+", re.MULTILINE)
_DEFINITION = re.compile(
    r"^(?P<term>[^.:;,!?()\n]{2,70}?)\s*(?:\([^)]{1,60}\)\s*)?"
    r"(?:\s(?:được định nghĩa là|được hiểu là|là|is defined as|refers to|is|are|means)\s|:\s+)"
    r"(?P<meaning>[^\n]{15,500})$",
    re.IGNORECASE,
)
_CALLED = re.compile(
    r"^(?P<meaning>[^\n]{15,300}?)\s(?:được gọi là|gọi là|is called|are called|is known as)\s"
    r"(?P<term>[^.,;:!?()\n]{2,60})[.!]?$",
    re.IGNORECASE,
)
# "It is …", "Mục đích là …", "When … is …": what stands before the verb is no term to learn
_NO_TERM = re.compile(
    r"(?:đây|đó|nó|này|kia|họ|chúng|ta|tôi|bạn|mục đích|lý do|kết quả là|vấn đề|điều (?:này|đó)|"
    r"ví dụ|lưu ý|chú ý|nếu|khi|vì|do|để|các|những|một|có|phần|chương|bài|câu|đáp án|trong|tại|"
    r"theo|ở|với|sau|trước|nên|nhưng|và|vậy|"
    r"it|this|that|these|those|they|he|she|we|you|there|here|what|which|who|the reason|reason|"
    r"purpose|result|problem|example|note|answer|question|if|when|while|because|since|in|on|at|for|"
    r"to|and|but|so|as|one|some|each|every|all|chapter|section)\b",
    re.IGNORECASE,
)
# "X is …" defines X only when a noun follows: "is a list", not "is fast" or "is in third form"
_IS_NOUN = re.compile(r"(?:an?|the|any|one)\s", re.IGNORECASE)
_PLAIN_IS = re.compile(r"\s(?:is|are)\s+$", re.IGNORECASE)
_HIDDEN = re.compile(r"```.*?```|\$\$.+?\$\$|\$[^$\n]+\$|`[^`\n]+`", re.DOTALL)
_ARTICLE = re.compile(r"^(?:an?|the)\s+", re.IGNORECASE)
_OPTION = re.compile(r"^\s*([A-D])[.)]\s*(.+?)\s*$", re.MULTILINE)
_TRUE, _FALSE = {"true", "dung", "đúng"}, {"false", "sai"}


class Fact:
    """One thing to ask about. `blank` holds ___ where `term` belongs; `meaning` is the full
    answer to "what is <term>?", empty when the sentence is not a definition."""

    __slots__ = ("asset", "term", "blank", "meaning", "said", "score", "topic", "own")

    def __init__(self, asset: Any, term: str, blank: str, meaning: str, said: str, **more: Any):
        self.asset, self.term, self.blank = asset, term.strip(), blank.strip()
        self.meaning, self.said = meaning.strip()[:MAX_REFERENCE], said.strip()
        self.score: float = more.get("score", 0.5)
        self.topic: str = more.get("topic") or asset.title or self.term
        self.own: bool = more.get("own", False)  # written by the student as a question or card


def _clean(text: str) -> str:
    return _MARKUP.sub("", text).strip()


def _is_term(term: str) -> bool:
    words = [w.casefold() for w in re.findall(r"\w+", term)]
    return bool(words and len(words) <= MAX_TERM_WORDS and key_words(term))


_PRIVATE = re.compile(r"[\ue000-\uf8ff]")


class _Hidden:
    """Formulas and code out of the way while terms are searched: a blank inside `$\\langle x$`
    is no question. Each becomes one character without meaning and comes back at the end."""

    def __init__(self, text: str):
        self.parts: list[str] = []
        # A PDF icon font can leave private characters of its own: drop them, or `back` would look
        # them up in `parts` (B05, IndexError in POST /quiz).
        self.text = _HIDDEN.sub(self._hide, _PRIVATE.sub("", text))

    def _hide(self, match: re.Match[str]) -> str:
        if len(self.parts) >= 6000:  # as many as there are private characters
            return " "
        self.parts.append(match[0])
        return chr(0xE000 + len(self.parts) - 1)

    def back(self, text: str) -> str:
        return _PRIVATE.sub(self._part, text)

    def _part(self, match: re.Match[str]) -> str:
        index = ord(match[0]) - 0xE000
        return self.parts[index] if index < len(self.parts) else ""


# Words that follow a term without being part of it: "ánh sáng để làm", "derivative of"
_GLUE = set(
    "để của và là các những được bị cho với trong ngoài trên dưới thì mà nên nếu vì khi đã đang sẽ "
    "có không theo từ đến về ở bằng hoặc hay như cũng phải cần giúp gồm khác này đó "
    "of to in on is are was were and or the a an for with by as from at which that can has have "
    "must should will do does not than when where if".split()
)


def whole_term(term: str, text: str) -> str | None:
    """The term with the word that always follows it: "hiệu điện" → "hiệu điện thế". None when it
    grows into a phrase, such as "number tells how many": then it was no term."""
    limit = len(term.split()) + 1
    while True:
        found = re.findall(rf"(?<!\w){re.escape(term)}(?!\w)(?:[ \t]+(\w+))?", text, re.IGNORECASE)
        after = {word.casefold() for word in found}
        if len(found) < 2 or len(after) != 1 or after <= _GLUE | {""}:
            return term
        if len(term.split()) >= limit:
            return None
        term = f"{term} {found[0]}"


def definitions(text: str) -> list[tuple[str, str, str]]:
    """(term, meaning, sentence) of every definition in a text (A07 step 2)."""
    found = []
    for sentence in (_clean(s) for s in _SENTENCE.split(text)):
        if "___" in sentence or sentence.endswith("?"):
            continue
        match = _CALLED.match(sentence) or _DEFINITION.match(sentence)
        if match is None:
            continue
        term, meaning = _ARTICLE.sub("", match["term"].strip()), match["meaning"].strip()
        if _NO_TERM.match(match["term"].strip()) or not _is_term(term):
            continue
        link = sentence[: match.start("meaning")]
        if _PLAIN_IS.search(link) and not _IS_NOUN.match(meaning):
            continue
        if len(meaning.split()) >= MIN_DEFINITION_WORDS:
            found.append((term, meaning, sentence))
    return found


# --- Wrong options (A07 step 6) ------------------------------------------------------------------


def _alike(one: str, other: str) -> bool:
    """The same word twice among the options: a shared word, or "packet" next to "packets"."""
    a, b = set(one.split()), set(other.split())
    return bool(a & b) or any(x == f"{y}s" or y == f"{x}s" for x in a for y in b)


def _only_starts(term: str, text: str) -> bool:
    places = [m.start() for m in re.finditer(re.escape(term), text)]
    before = [text[:at].rstrip(" \t*#-_") for at in places]
    return bool(places) and all(not b or b[-1] in "\n.!?" for b in before)


class Terms:
    """The terms of the chosen assets and how often they share a sentence, for wrong options."""

    def __init__(self, terms: Iterable[str], sentences: list[str]):
        self.names: dict[str, str] = {}
        whole = "\n".join(sentences)
        for term in terms:
            small = term[:1].lower() + term[1:]
            # "Water can be …" only ever starts a sentence: inside one it is "water"
            if term[1:2].islower() and (small in whole or _only_starts(term, whole)):
                term = small
            self.names.setdefault(normalize(term), term)
        self.names.pop("", None)
        self.times: Counter[str] = Counter()
        self.pairs: Counter[tuple[str, str]] = Counter()
        self.total = max(1, len(sentences))
        texts = [f" {' '.join(re.findall(r'\w+', normalize(s)))} " for s in sentences]
        for i, text in enumerate(texts):  # "near" = this sentence and the next one
            near = text + (texts[i + 1] if i + 1 < len(texts) else "")
            present = sorted(key for key in self.names if f" {key} " in near)
            self.times.update(present)
            self.pairs.update((a, b) for a in present for b in present if a < b)

    def pmi(self, one: str, other: str) -> float:
        """How much more often two terms appear together than by chance; 0 when never."""
        together = self.pairs[(min(one, other), max(one, other))]
        if not together:
            return 0.0
        return max(0.0, log(together * self.total / (self.times[one] * self.times[other])))

    def wrong_options(self, answer: str, said: str, count: int = 3) -> list[str]:
        """Terms that look right: same kind and size, met near the answer, not in its sentence."""
        key, here = normalize(answer), f" {' '.join(re.findall(r'\w+', normalize(said)))} "
        own = set(key.split())
        number = any(c.isdigit() for c in key)
        found = []
        for other, name in self.names.items():
            if other == key or f" {other} " in here or own & set(other.split()):
                continue
            if any(c.isdigit() for c in other) != number:
                continue
            size = abs(len(other.split()) - len(key.split()))
            found.append((size - min(2.0, self.pmi(key, other)), size, -self.times[other], name))
        options: list[str] = []
        for *_, name in sorted(found):
            if not any(_alike(normalize(name), normalize(o)) for o in [answer, *options]):
                options.append(name)
        return options[:count]


# --- Facts ---------------------------------------------------------------------------------------


def _card_facts(asset: Any) -> list[Fact]:
    facts = []
    for card in asset.content.get("cards", []):
        front, back = _clean(card.get("front", "")), _clean(card.get("back", ""))
        if front and back:
            said = f"{front}: {back}"
            facts.append(Fact(asset, front, f"___: {back}", back, said, score=1, own=True))
    return facts


def _panel_facts(asset: Any) -> list[Fact]:
    panels = asset.content.get("panels", [])
    everywhere = Counter(
        normalize(line) for p in panels for line in {str(d).strip() for d in p.get("details", [])}
    )
    facts = []
    for panel in panels:
        title = _clean(panel.get("title", ""))
        for line in panel.get("details", []):
            text = _clean(line)
            alone = everywhere[normalize(str(line).strip())] == 1
            if (
                title
                and alone
                and len(text.split()) >= 3
                and normalize(title) not in normalize(text)
            ):
                facts.append(
                    Fact(asset, title, f"___: {text}", "", f"{title}: {text}", score=1, own=True)
                )
    return facts


def _text_facts(asset: Any, text: str, count: int) -> list[Fact]:
    facts = []
    seen = set()
    hidden = _Hidden(text)
    text, back = hidden.text, hidden.back
    for term, meaning, sentence in definitions(text):
        pattern = re.compile(re.escape(term), re.IGNORECASE)
        blank = pattern.sub("___", sentence, count=1)
        times = len(pattern.findall(text))
        facts.append(
            Fact(
                asset,
                back(term),
                back(blank),
                back(meaning),
                back(sentence),
                score=min(1, 0.7 + 0.1 * (times - 1)),
            )
        )
        seen.add(normalize(sentence))
    plain = _clean(text)
    for q in build_questions([(0, plain)], count * OVER_GENERATE, [Q.fill_blank]):
        sentence, term = q.explanation, whole_term(q.correct_answer, plain)
        if normalize(sentence) in seen or term is None:
            continue
        pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE)
        blank, replaced = pattern.subn("___", sentence, count=1)
        if not replaced:  # the sentence uses the shorter form only
            continue
        score = min(0.9, 0.25 + 0.12 * len(pattern.findall(plain)))  # central terms come back
        facts.append(Fact(asset, term, back(blank), "", back(sentence), score=score, topic=q.topic))
    return facts


# --- Asking a fact -------------------------------------------------------------------------------


def _ask(fact: Fact, kind: Q, terms: Terms, text: str, odd: bool) -> dict[str, Any] | None:
    """The fields of one question of this type about the fact, or None when it cannot be one."""
    vietnamese = is_vietnamese(fact.said + text[:300])
    if kind in (Q.fill_blank, Q.multiple_choice) and normalize(fact.term) in normalize(fact.blank):
        return None  # "a late ___ is worse than a lost packet" answers itself
    if kind == Q.fill_blank:
        if len(fact.term.split()) > MAX_TERM_WORDS:
            return None
        return {"text": fact.blank, "correct_answer": fact.term}
    if kind == Q.multiple_choice:
        wrong = terms.wrong_options(fact.term, fact.said)
        if len(wrong) < 3:
            return None
        right = terms.names.get(normalize(fact.term), fact.term)  # spelled like the others
        options = sorted([right, *wrong], key=normalize)
        return {"text": fact.blank, "options": options, "correct_answer": right}
    if kind == Q.true_false:
        options = ["true", "false"]
        wrong = terms.wrong_options(fact.term, fact.said, 1) if odd else []
        if not wrong:
            return {"text": fact.said, "options": options, "correct_answer": "true"}
        false = fact.blank.replace("___", wrong[0], 1)
        false = false[:1].upper() + false[1:]
        return {"text": false, "options": options, "correct_answer": "false"}
    if kind == Q.short_answer:
        if not fact.meaning:
            return None
        if fact.term.endswith("?"):
            return {"text": fact.term, "correct_answer": fact.meaning}
        ask = f"{fact.term} là gì?" if vietnamese else f"What does “{fact.term}” mean?"
        return {"text": ask, "correct_answer": fact.meaning}
    near = [
        s
        for s in (_clean(s) for s in _SENTENCE.split(text))
        if normalize(fact.term) in normalize(s) and len(s.split()) >= 6
    ]
    if len(near) < 2:  # an essay needs more than one sentence to be about something
        return None
    ask = (
        f"Trình bày những điều bạn biết về “{fact.term}” và cho một ví dụ."
        if vietnamese
        else f"Explain what you know about “{fact.term}” and give an example."
    )
    answer = " ".join(near)[: 2 * MAX_REFERENCE]
    return {"text": ask, "correct_answer": answer, "rubric": default_rubric(vietnamese)}


def _own_question(asset: Any, item: dict[str, Any]) -> dict[str, Any] | None:
    """A question the student already wrote (a quiz item), with its own type (A07 step 1)."""
    text, answer = str(item.get("question", "")).strip(), str(item.get("answer", "")).strip()
    if not text or not answer:
        return None
    options = {letter: option for letter, option in _OPTION.findall(text)}
    if len(options) == 4 and len({normalize(o) for o in options.values()}) == 4:
        picked = re.match(r"^\(?([A-Da-d])\)?(?:[.):\s]|$)", answer)
        right = options.get(picked[1].upper()) if picked else None
        right = right or next(
            (o for o in options.values() if normalize(o) == normalize(answer)), None
        )
        asked = _OPTION.sub("", text).strip()
        if right and asked:
            fields = {"text": asked, "options": list(options.values()), "correct_answer": right}
            return {"type": Q.multiple_choice, **fields}
    if normalize(answer) in _TRUE | _FALSE:
        key = "true" if normalize(answer) in _TRUE else "false"
        fields = {"text": text, "options": ["true", "false"], "correct_answer": key}
        return {"type": Q.true_false, **fields}
    kind = Q.fill_blank if "___" in text else Q.short_answer
    return {"type": kind, "text": text, "correct_answer": answer}


# --- Candidates and the choice -------------------------------------------------------------------


def asset_difficulty(asset: Any) -> float:
    """0–1, measured by A01; the middle when the asset was not measured."""
    return float((asset.measure or {}).get("difficulty") or 0.5)


def _draft(asset: Any, kind: Q, fields: dict[str, Any], **more: Any) -> QuestionDraft:
    return QuestionDraft(
        type=kind,
        explanation=more["said"],
        topic=(more["topic"] or asset.title)[:120],
        asset_id=asset.id,
        book_id=asset.book_id,
        confidence=round(max(0.0, min(1.0, more["confidence"])), 3),
        difficulty=round(estimate(asset_difficulty(asset), kind), 3),
        reused=more.get("own", False),
        **fields,
    )


def _passes(draft: QuestionDraft, passage: str) -> bool:
    """The checks every generated question must pass (EXM-03, EXM-05)."""
    probe = GeneratedQuestion(
        **draft.model_dump(
            include={"type", "text", "options", "correct_answer", "explanation", "topic", "rubric"}
        ),
        source_chunk_id=0,
    )
    if checks.structure_problem(probe):
        return False
    return draft.reused or checks.is_supported(probe, passage)


def candidates(assets: list[Any], count: int, types: list[Q], seed: int = 0) -> list[QuestionDraft]:
    """Every question the rules can make from these assets, all checked (A07 steps 1–7)."""
    texts = {asset.id: asset_text(asset) for asset in assets}
    facts: list[Fact] = []
    drafts: list[QuestionDraft] = []
    for asset in assets:
        kind = (asset.content or {}).get("format")
        if kind == "quiz":
            for item in asset.content.get("items", []):
                fields = _own_question(asset, item)
                if fields and fields["type"] in types:
                    qtype = fields.pop("type")
                    said = str(item.get("answer", ""))
                    drafts.append(
                        _draft(
                            asset,
                            qtype,
                            fields,
                            said=said,
                            topic=asset.title,
                            confidence=1,
                            own=True,
                        )
                    )
        elif kind == "flashcard":
            facts += _card_facts(asset)
        elif kind == "comparison":
            facts += _panel_facts(asset)
        elif kind in ("text", "image"):
            facts += _text_facts(asset, texts[asset.id], count)
        if kind in ("text", "image", "flashcard"):
            for fields in templates.questions(
                texts[asset.id], types, random.Random(seed + asset.id)
            ):
                said = fields.pop("explanation")
                qtype = fields.pop("type")
                drafts.append(
                    _draft(
                        asset, qtype, fields, said=said, topic=asset.title, confidence=1, own=True
                    )
                )
    sentences = [s for text in texts.values() for s in _SENTENCE.split(text) if s.strip()]
    terms = Terms((fact.term for fact in facts), sentences)
    for number, fact in enumerate(facts):
        text = texts[fact.asset.id]
        for kind in types:
            fields = _ask(fact, kind, terms, text, odd=number % 2 == 1)
            if fields is None:
                continue
            support = 1.0 if fact.own else checks.support_ratio(fact.term, text)
            drafts.append(
                _draft(
                    fact.asset,
                    kind,
                    fields,
                    said=fact.said,
                    topic=fact.topic,
                    confidence=support * fact.score,
                    own=fact.own,
                )
            )
    return [draft for draft in drafts if _passes(draft, texts[draft.asset_id])]


def _clarity(draft: QuestionDraft) -> float:
    """1 for a question of a comfortable length, less for very short or very long ones."""
    words = len(draft.text.split())
    if draft.type in (Q.short_answer, Q.essay):
        return 1.0 if words >= 3 else 0.6
    return 1.0 if 8 <= words <= 35 else 0.8 if 5 <= words <= 60 else 0.5


def choose(
    drafts: list[QuestionDraft],
    count: int,
    types: list[Q],
    *,
    difficulty: Difficulty = Difficulty.mixed,
    words: dict[int, int] | None = None,
    weak: set[int] | None = None,
    taken: Iterable[str] = (),
) -> list[QuestionDraft]:
    """The best `count` questions: types in turn, every asset its share (by length, double when
    the student is weak there), one question per idea while there are enough ideas."""
    weak, words = weak or set(), words or {}
    share = {
        asset: max(1.0, words.get(asset, 100) * QUESTIONS_PER_100_WORDS / 100)
        * (WEAK_BOOST if asset in weak else 1)
        for asset in {draft.asset_id for draft in drafts}
    }
    target = TARGETS.get(difficulty)

    def score(draft: QuestionDraft) -> float:
        fit = 0.0 if target is None else abs(draft.difficulty - target)
        return draft.confidence * _clarity(draft) - fit

    seen = {checks.dedupe_key(text) for text in taken}
    used: Counter[int] = Counter()
    ideas: set[tuple[int, str]] = set()
    pool = sorted(drafts, key=lambda d: (-score(d), d.asset_id, d.text))
    picked: list[QuestionDraft] = []
    for again in (False, True):  # second round: an idea may come back in another form
        misses = 0
        while len(picked) < count and misses < len(types):
            kind = types[(len(picked) + misses) % len(types)]
            best = None
            for draft in pool:
                key = checks.dedupe_key(draft.text)
                idea = (draft.asset_id, normalize(draft.explanation))
                if draft.type != kind or key in seen or (idea in ideas and not again):
                    continue
                rank = (used[draft.asset_id] + 1) / share[draft.asset_id]
                if best is None or rank < best[0]:
                    best = (rank, draft, key, idea)
            if best is None:
                misses += 1
                continue
            _, draft, key, idea = best
            picked.append(draft)
            seen.add(key)
            ideas.add(idea)
            used[draft.asset_id] += 1
            misses = 0
    return picked


def is_about(draft: QuestionDraft, topic: str) -> bool:
    """The question mentions every key word of the topic the student typed."""
    said = normalize(" ".join([draft.text, draft.explanation, draft.topic, *draft.options]))
    return all(word in said for word in key_words(topic))
