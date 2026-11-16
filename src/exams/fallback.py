"""Deterministic question builder used when the AI is unavailable (EXM-03 fallback).

It blanks out a key term of a sentence from the student's file. Two things keep the blanks
meaningful, also for Vietnamese, where one word is often two or three syllables ("hệ thống",
"chương trình"):
- a term is a run of 1-3 words; a single word only counts when it is a long Latin-script word
  (English terms such as "recursion"), because one Vietnamese syllable is rarely a concept;
- headings, numbered or bulleted lines and outline fragments ("Chương 2 - Biểu diễn số") are
  never used as questions, and structural words ("chương", "bài", "phần"...) never become answers.
"""

import re
from collections import Counter

from src.exams.grading import normalize
from src.models.schemas import GeneratedQuestion, QuestionType

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_LIST_START = re.compile(r"^\s*(?:\d+[.)]|[-–•*+]|[a-zA-Z][.)]|[IVXivx]+\.)\s")
_DASH = re.compile(r"\s[-–—]\s")
MAX_WORDS = 3
MIN_SENTENCE_WORDS = 6

# Never an answer on their own, never the first or last word of an answer. Compared with accents
# (casefold only): without them "mã" would equal "mà" and "phân" would equal "phần".
STOP = set(
    # English
    "a an the of to in on at by for with from as is are was were be been being it its this that "
    "these those which there their they them then than and or but not no can could would should "
    "will may might must have has had do does did such each every other another more most some "
    "any all both using used use into about after before because between through where while "
    "since until when what who how also only very just one two three first second figure table "
    "chapter section page part example".split()
    # Vietnamese function words and document structure words
    + "và là của các những một hai ba có không được cho với trong ngoài trên dưới này đó kia thì "
    "mà nên nếu vì để khi đã đang sẽ rất cũng như theo từ đến về ra vào lại còn hay hoặc mỗi "
    "nhiều ít thế nào gì ai đâu bao tại sau trước giữa bằng qua chỉ chữ chương bài phần mục "
    "trang hình ví dụ tiết buổi tuần slide người việc cách loại số ta thường luôn cùng".split()
)


def _is_content_line(sentence: str) -> bool:
    """A real sentence, not a heading, a list item or an outline fragment."""
    words = _WORD.findall(sentence)
    if len(words) < MIN_SENTENCE_WORDS or not 40 <= len(sentence) <= 300:
        return False
    if _LIST_START.match(sentence) or len(_DASH.findall(sentence)) >= 1:
        return False
    if sentence.count("(") + sentence.count(")") >= 3:
        return False
    letters = [c for c in sentence if c.isalpha()]
    upper = sum(c.isupper() for c in letters)
    return upper <= 0.4 * len(letters)  # SHOUTED HEADINGS are not sentences


def _terms(sentence: str) -> list[tuple[str, str]]:
    """Candidate answers in a sentence as (normalized key, spelling as written)."""
    matches = list(_WORD.finditer(sentence))
    found = []
    for i in range(len(matches)):
        for n in range(1, MAX_WORDS + 1):
            run = matches[i : i + n]
            if len(run) < n:
                break
            gaps = [sentence[a.end() : b.start()] for a, b in zip(run, run[1:], strict=False)]
            if any(gap.strip() for gap in gaps):  # punctuation inside: not one term
                break
            words = [normalize(m.group()) for m in run]
            plain = [m.group().casefold() for m in run]
            if plain[0] in STOP or plain[-1] in STOP or any(len(w) < 2 for w in words):
                continue
            if n == 1:
                word = run[0].group()
                if len(word) < 5 or not word.isascii():
                    continue  # one Vietnamese syllable is rarely a concept
            spelling = sentence[run[0].start() : run[-1].end()]
            found.append((" ".join(words), spelling))
    return found


def _blank(sentence: str, term: str) -> str:
    pattern = r"\s+".join(re.escape(part) for part in term.split())
    return re.sub(pattern, "___", sentence, count=1, flags=re.IGNORECASE)


def _size(key: str) -> int:
    return key.count(" ") + 1


def build_questions(
    passages: list[tuple[int, str]], count: int, types: list[QuestionType]
) -> list[GeneratedQuestion]:
    """Cloze-style questions from source sentences; every question keeps its chunk id (EXM-03)."""
    freq: Counter[str] = Counter()
    spelling: dict[str, str] = {}
    heading_spelling: dict[str, str] = {}
    sentences: list[tuple[int, str, list[tuple[str, str]]]] = []
    for chunk_id, text in passages:
        for sentence in (s.strip() for s in _SENTENCE.split(text)):
            terms = _terms(sentence)
            content = _is_content_line(sentence)
            for key, written in terms:
                freq[key] += 1
                # Spell a term as running text does, not as an UPPERCASE heading
                (spelling if content else heading_spelling).setdefault(key, written)
            if content:
                sentences.append((chunk_id, sentence, terms))
    if not freq or not sentences:
        return []
    for key, written in heading_spelling.items():
        spelling.setdefault(key, written)
    # A three-word run is one term only when its two halves never appear apart: "hệ thống số"
    # yes if it always comes whole, "thống số nhị" (two terms glued together) no
    for key in [k for k in freq if _size(k) == 3]:
        a, b, c = key.split()
        if freq[f"{a} {b}"] != freq[key] or freq[f"{b} {c}"] != freq[key]:
            del freq[key]
    # Two such runs that overlap by two words ("chuẩn dấu chấm" / "dấu chấm động") make the term's
    # edges a guess, so neither is used; their two-word parts still are
    triples = [k for k in freq if _size(k) == 3]
    ambiguous = {
        k
        for k in triples
        for other in triples
        if other != k
        and freq[other] == freq[k]
        and (other.split()[:2] == k.split()[1:] or other.split()[1:] == k.split()[:2])
    }
    for key in ambiguous:
        del freq[key]
    in_text = {key for _, _, terms in sentences for key, _ in terms if key in freq}
    # A longer term that repeats beats its single words: "base case" before "case"
    ranked = sorted(freq, key=lambda k: (-freq[k] * _size(k), -_size(k), -len(k), k))

    questions: list[GeneratedQuestion] = []
    used: set[str] = set()
    topics: dict[int, str] = {}
    for chunk_id, sentence, terms in sentences:
        if chunk_id not in topics:
            # Topic = the passage's own most frequent term, so per-topic scores can tell weak
            # areas apart (EXM-08, PRG-02)
            local = Counter(
                key for cid, _, ts in sentences if cid == chunk_id for key, _ in ts if key in freq
            )
            top = min(local, key=lambda k: (-local[k] * _size(k), -freq[k], k), default=None)
            topics[chunk_id] = spelling[top] if top else ""
        keys = {key for key, _ in terms if freq.get(key, 0) >= 2 and key not in used}
        if not keys:
            continue
        key = min(keys, key=lambda k: (-freq[k] * _size(k), -_size(k), -len(k), k))
        written = dict(terms)
        answer = written.get(key, spelling[key])
        q_type = types[len(questions) % len(types)]
        if q_type in (QuestionType.short_answer, QuestionType.essay):  # no AI: a blank instead
            q_type = QuestionType.fill_blank
        # Distractors look like the answer: same number of words, no shared word
        own = set(key.split())
        alike = [
            spelling[k] for k in ranked if k != key and k in in_text and not own & set(k.split())
        ]
        same_size = [s for s in alike if _size(normalize(s)) == _size(key)]
        options: list[str] = []
        if q_type == QuestionType.multiple_choice:
            distractors = (same_size + [s for s in alike if s not in same_size])[:3]
            if len(distractors) < 3:
                continue
            options = sorted([answer, *distractors], key=normalize)
        if q_type == QuestionType.true_false:
            here = normalize(sentence)
            swap = next((x for x in same_size + alike if normalize(x) not in here), None)
            if swap and len(questions) % 2:  # every other statement is made false
                q_text, answer = _blank(sentence, answer).replace("___", swap, 1), "false"
            else:
                q_text, answer = sentence, "true"
            options = ["true", "false"]
        else:
            q_text = _blank(sentence, answer)
        if q_text == sentence and q_type != QuestionType.true_false:
            continue
        used.add(key)
        questions.append(
            GeneratedQuestion(
                type=q_type,
                text=q_text,
                options=options,
                correct_answer=answer,
                explanation=sentence,
                topic=topics[chunk_id],
                source_chunk_id=chunk_id,
            )
        )
        if len(questions) >= count:
            return questions
    return questions
