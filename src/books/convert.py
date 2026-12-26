"""A13 steps 3 and 4: cut a file's blocks into right-sized pieces and give each piece the asset
format that fits it (v2 WP05). Pure functions, no database and no AI.

Spec: docs/v2/04 Algorithms/A13 File to Book conversion.md. `find_formats` turns questions with
answers, term lists, link lists and comparison tables into their own blocks; `split_blocks`
chooses the heading level whose pieces best fit PIECE_MIN–PIECE_MAX, cuts big pieces further and
joins small ones; `build_pieces` writes the assets. Text is moved, never dropped.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterable
from math import ceil

from src.books.structure import QUESTION_START
from src.models.schemas import (
    AssetPiece,
    ComparisonContent,
    ComparisonPanel,
    FileBlock,
    FileStructure,
    FlashCard,
    FlashcardContent,
    ImageContent,
    LinkItem,
    LinksContent,
    QuizAssetItem,
    QuizContent,
    SplitProposal,
    TextContent,
)

# Starting values of the spec (A13 "Parameters", A01 for the units); the benchmark may move them.
PIECE_MIN = 150
PIECE_MAX = 1200
W_FORMULA, W_CODE_LINE, W_TABLE_CELL = 15, 10, 3

MIN_QUESTIONS = 2
MIN_ANSWERED = 0.6  # fewer questions with an answer is an exam paper, kept as text
MIN_TERMS = 3
MIN_TERM_FIT = 0.7
MAX_TERM_WORDS = 8
MIN_LINKS = 2
MAX_PREFACE = 15  # words before the first heading (a page header) that do not name the piece
WHOLE_FILE = 0.9  # one piece: there was nothing to cut
FORCED_CUT = 0.4  # cut between paragraphs because no heading helped
MAX_TEXT_CHARS = 190_000  # below TextContent's limit
MAX_FIELD_CHARS = 4900  # below the limit of a question, an answer or the back of a card
LIST_FIELD = {"quiz": ("items", 500), "flashcard": ("cards", 2000), "links": ("links", 200)}

SPECIAL = ("quiz", "flashcard", "comparison", "links", "image")  # assets of their own

_FORMULA = re.compile(r"\$\$.+?\$\$|\$[^$\n]+\$", re.DOTALL)
_ANSWER_WORDS = (
    r"(đáp án(\s+đúng)?|trả lời|lời giải|hướng dẫn giải|gợi ý trả lời|answer|correct answer|"
    r"solution)"
)
# "A. Paris" is an option of a question, so the single letter only counts with a colon.
_ANSWER = re.compile(rf"^\W*({_ANSWER_WORDS}\W{{0,3}}\s*[:.\-–]|(đáp|ans|a)\s*:)\W*", re.I)
_INLINE_ANSWER = re.compile(rf"\s(?=\W{{0,3}}{_ANSWER_WORDS}\s*:)", re.I)
_ITEM_MARK = re.compile(r"^\s*([-*+]|\d{1,3}[.)])\s+")
_TERM = re.compile(
    r"^(?P<term>[^:–—]{1,80}?)\s*(?P<mark>\*\*\s*[:–—]|[:–—]\s*\*\*|:|\s[–—-])\s+(?P<text>\S.*)$"
)
_REAL_WORD = re.compile(r"[^\W\d_]{2,}")
_LABELS = re.compile(
    r"^(ví dụ|vd|lưu ý|chú ý|ghi chú|kết luận|nhận xét|bước \d+|tự kiểm tra|nguồn|hình \d+|"
    r"bảng \d+|example|e\.?g|note|notes|step \d+|check yourself|warning|tip|source|figure \d+|"
    r"table \d+|input|output|https?)$",
    re.IGNORECASE,
)
_URL = re.compile(r"https?://[^\s<>()\[\]\"']+")
_MD_LINK = re.compile(r"\[(?P<title>[^\]]*)\]\((?P<url>https?://[^)\s]+)\)")
_WORD = re.compile(r"\w+")

_COLUMN = {
    "question": r"câu hỏi|hỏi|nội dung câu hỏi|question|q",
    "answer": r"đáp án|đáp án đúng|trả lời|câu trả lời|answer|correct answer|a|solution",
    "term": r"thuật ngữ|khái niệm|từ|từ vựng|từ mới|mặt trước|term|word|concept|front|vocabulary",
    "definition": r"định nghĩa|giải thích|nghĩa|ý nghĩa|mặt sau|definition|meaning|explanation|"
    r"back",
    "criterion": r"|tiêu chí|đặc điểm|tính chất|thuộc tính|đại lượng|nội dung so sánh|so sánh|"
    r"điểm khác( biệt)?|criteria|criterion|feature|property|quantity|aspect|comparison|"
    r"characteristic",
}


# --- Size ----------------------------------------------------------------------------------------


def reading_words(block: FileBlock) -> float:
    """The block's length in reading-equivalent words (A01 "Length" weights)."""
    if block.kind in SPECIAL:
        return 0  # it becomes an asset of its own, next to the text
    if block.kind == "code":
        return W_CODE_LINE * sum(1 for line in block.text.splitlines() if line.strip())
    if block.kind == "table":
        return W_TABLE_CELL * sum(1 for row in block.rows for cell in row if cell)
    formulas = _FORMULA.findall(block.text)
    return len(_FORMULA.sub(" ", block.text).split()) + W_FORMULA * len(formulas)


def words_in(text: str) -> list[str]:
    """Every word of a text, for the "no text lost" check."""
    return _WORD.findall(text.lower())


# --- Formats: lines ------------------------------------------------------------------------------


def _plain(line: str) -> str:
    return _ITEM_MARK.sub("", line).strip()


def _too_long(texts: Iterable[str]) -> bool:
    return any(len(text) > MAX_FIELD_CHARS for text in texts)


def _asks(line: str) -> bool:
    return QUESTION_START.match(_plain(line)) is not None


def _numbered(line: str) -> bool:
    """ "Bài 2. …" or "3) …": a question only when answers follow, else a lesson or a list."""
    return (
        re.match(r"^\W*((bài( tập)?|exercise|problem)\s*\d+|\d{1,3}[.)]\s)", line, re.I) is not None
    )


def quiz_items(lines: list[str], starts: Callable[[str], bool] = _asks) -> list[tuple[str, str]]:
    """(question, answer) pairs of "Câu 1 … Đáp án …" lines; the first line starts a question.
    Lines after an answer belong to it (an explanation) until the next question."""
    items: list[tuple[list[str], list[str]]] = []
    in_answer = False
    for line in lines:
        if starts(line):
            question, answer = _question(line.strip())
            items.append(([question], [answer] if answer else []))
            in_answer = bool(answer)
        elif _ANSWER.match(_plain(line)):
            items[-1][1].append(_ANSWER.sub("", _plain(line)))
            in_answer = True
        else:
            items[-1][in_answer].append(line.rstrip())
    return [("\n".join(q).strip(), "\n".join(a).strip()) for q, a in items]


def _question(line: str) -> tuple[str, str]:
    """ "Câu 1: …? Đáp án: B" on one line as (question, answer)."""
    found = _INLINE_ANSWER.search(line)
    if not found:
        return line, ""
    return line[: found.start()].strip(), _ANSWER.sub("", line[found.end() :].strip())


def term_of(line: str) -> tuple[str, str] | None:
    """(term, definition) of a "term: definition" line, or None."""
    found = _TERM.match(_plain(line))
    if not found or QUESTION_START.match(_plain(line)):
        return None
    term = found.group("term").strip(" *_`")
    text = found.group("text").strip()
    if len(term.split()) > MAX_TERM_WORDS or _LABELS.match(term) or "=" in term:
        return None
    # "P2 - 1 = 11" and "10:30" are not definitions: both sides need real words, and more of
    # them after a dash, which has many other uses.
    least = 3 if found.group("mark").strip() in "–—-" else 2
    if not _REAL_WORD.search(term) or len(_REAL_WORD.findall(text)) < least:
        return None
    return term, text


def link_of(line: str) -> LinkItem | None:
    """The link of a line that is little more than one link."""
    text = _plain(line)
    if len(_URL.findall(text)) != 1:
        return None
    named = _MD_LINK.search(text)
    url = named.group("url") if named else _URL.search(text).group(0)  # type: ignore[union-attr]
    rest = text.replace(named.group(0) if named else url, " ")
    rest = " ".join(rest.split()).strip(" :-–—()<>")
    if len(rest.split()) > 12:
        return None
    title = " ".join(part for part in (rest, named.group("title") if named else "") if part)
    return LinkItem(url=url[:2000], title=title[:300])


Found = tuple[int, int, QuizContent | FlashcardContent | LinksContent, float]


def _quiz_run(lines: list[str]) -> Found | None:
    return _quiz_by(lines, _asks) or _quiz_by(lines, _numbered)


def _quiz_by(lines: list[str], starts: Callable[[str], bool]) -> Found | None:
    start = next((i for i, li in enumerate(lines) if starts(li)), None)
    if start is None:
        return None
    items = quiz_items(lines[start:], starts)
    answered = sum(bool(answer) for _, answer in items) / len(items)
    if len(items) < MIN_QUESTIONS or answered < MIN_ANSWERED:
        return None
    if _too_long(text for item in items for text in item):
        return None
    content = QuizContent(items=[QuizAssetItem(question=q, answer=a) for q, a in items])
    return start, len(lines), content, answered


def _run(
    lines: list[str], fits: list[bool], least: int, share: float
) -> tuple[int, int, float] | None:
    """The longest stretch that starts and ends with a fitting line, has no two misfits in a row
    (blank lines do not count) and fits enough."""
    best: tuple[int, int, float] | None = None
    i = 0
    while i < len(lines):
        if not fits[i]:
            i += 1
            continue
        end, hits, misses, gap = i, 0, 0, 0
        for j in range(i, len(lines)):
            if fits[j]:
                end, hits, misses, gap = j, hits + 1, misses + gap, 0
            elif lines[j].strip():
                gap += 1
                if gap > 1:
                    break
        fit = hits / (hits + misses)
        if hits >= least and fit >= share and (best is None or end - i >= best[1] - best[0]):
            best = (i, end + 1, fit)
        i = end + 1
    return best


def _term_run(lines: list[str]) -> Found | None:
    pairs = [term_of(line) for line in lines]
    found = _run(lines, [pair is not None for pair in pairs], MIN_TERMS, MIN_TERM_FIT)
    if found is None:
        return None
    start, end, fit = found
    cards: list[list[str]] = []
    for line, pair in zip(lines[start:end], pairs[start:end], strict=True):
        if pair is not None:
            cards.append(list(pair))
        elif line.strip():
            cards[-1][1] += f"\n{line.strip()}"  # the definition goes on
    if _too_long(back for _, back in cards):
        return None
    return start, end, FlashcardContent(cards=[FlashCard(front=f, back=b) for f, b in cards]), fit


def _link_run(lines: list[str]) -> Found | None:
    links = [link_of(line) for line in lines]
    found = _run(lines, [link is not None for link in links], MIN_LINKS, 1)
    if found is None:
        return None
    start, end, fit = found
    return (
        start,
        end,
        LinksContent.model_construct(links=[li for li in links[start:end] if li]),
        fit,
    )


# --- Formats: tables -----------------------------------------------------------------------------


def _column_is(role: str, name: str) -> bool:
    return re.fullmatch(_COLUMN[role], name.strip(), re.IGNORECASE) is not None


def _find_column(header: list[str], role: str) -> int | None:
    """The column with this role. The longest name wins: next to "Đáp án", "A" is an option."""
    fitting = [i for i, name in enumerate(header) if _column_is(role, name)]
    return max(fitting, key=lambda i: len(header[i].strip()), default=None)


def _with_extras(text: str, header: list[str], row: list[str], used: set[int]) -> str:
    """The cell, then the row's other columns ("A: …", "B: …"), so nothing is lost."""
    extras = [
        f"{header[i]}: {cell}" if header[i] else cell
        for i, cell in enumerate(row)
        if i not in used and cell
    ]
    return "\n".join([text, *extras]).strip()


def _quiz(pairs: list[tuple[str, str]], fit: float) -> tuple[QuizContent, float] | None:
    if any(not question for question, _ in pairs) or _too_long(t for p in pairs for t in p):
        return None
    return QuizContent.model_construct(
        items=[QuizAssetItem(question=q, answer=a) for q, a in pairs]
    ), fit


def _cards(pairs: list[tuple[str, str]], fit: float) -> tuple[FlashcardContent, float] | None:
    if any(not front or len(front) > 1000 for front, _ in pairs):
        return None
    if _too_long(back for _, back in pairs):
        return None
    return FlashcardContent.model_construct(
        cards=[FlashCard(front=f, back=b) for f, b in pairs]
    ), fit


def table_content(
    rows: list[list[str]],
) -> tuple[QuizContent | FlashcardContent | ComparisonContent, float] | None:
    """The asset a table should be, with how well it fits, or None when it stays a table:
    question/answer or term/definition columns by name; two unnamed columns by their cells; a
    "Tiêu chí | A | B" table compares A and B (A13 step 4)."""
    if len(rows) < 2 or len(rows[0]) < 2:
        return None
    header, body = rows[0], rows[1:]
    for roles, build in ((("question", "answer"), _quiz), (("term", "definition"), _cards)):
        front, back = (_find_column(header, role) for role in roles)
        if front is None or back is None:
            continue
        used = {front, back}
        on_front = build is _quiz  # answer options belong to the question
        pairs = [
            (
                _with_extras(row[front], header, row, used) if on_front else row[front],
                row[back] if on_front else _with_extras(row[back], header, row, used),
            )
            for row in body
        ]
        found = build(pairs, sum(bool(b) for _, b in pairs) / len(pairs))
        if found is not None:
            return found
    if len(header) == 2 and all(row[0] for row in rows):
        asked = sum(row[0].endswith("?") for row in rows) / len(rows)
        if asked >= MIN_TERM_FIT:
            return _quiz([(a, b) for a, b in rows], asked * 0.9)
        fit = sum(
            len(a.split()) <= MAX_TERM_WORDS and len(b.split()) >= 2 and any(c.isalpha() for c in a)
            for a, b in rows
        ) / len(rows)
        if len(rows) >= MIN_TERMS and fit >= MIN_TERM_FIT:
            return _cards([(a, b) for a, b in rows], fit * 0.8)
    if 3 <= len(header) <= 5 and len(body) <= 100 and all(header[1:]):
        if _column_is("criterion", header[0]) and all(row[0] for row in body):
            panels = [
                ComparisonPanel(
                    title=header[i][:200],
                    details=[f"{row[0]}: {row[i]}" if row[i] else row[0] for row in body],
                )
                for i in range(1, len(header))
            ]
            return ComparisonContent(panels=panels), 0.9 if header[0].strip() else 0.75
    return None


def markdown_table(rows: list[list[str]]) -> str:
    """Rows as a Markdown table; the first row is the header."""
    cells = [[cell.replace("|", "\\|").replace("\n", " ") for cell in row] for row in rows]
    rule = ["---"] * len(cells[0])
    return "\n".join(f"| {' | '.join(row)} |" for row in [cells[0], rule, *cells[1:]])


# --- From blocks to pieces -----------------------------------------------------------------------


def find_formats(blocks: list[FileBlock]) -> list[FileBlock]:
    """Take questions with answers, term lists, link lists and recognised tables out of the text
    as blocks of their own (they keep their original text in `text`)."""
    out: list[FileBlock] = []
    heading = ""
    for block in blocks:
        if block.kind == "heading":
            heading = block.text
        found = table_content(block.rows) if block.kind == "table" else None
        if found is not None:
            content, fit = found
            change = {"kind": content.format, "content": content, "fit": fit, "title": heading}
            out.append(block.model_copy(update=change))
        elif block.kind == "paragraph":
            out.extend(_split_paragraph(block, heading))
        else:
            out.append(block)
    return out


def _split_paragraph(block: FileBlock, heading: str) -> list[FileBlock]:
    lines = block.text.split("\n")
    for run in (_quiz_run, _term_run, _link_run):
        found = run(lines)
        if found is None:
            continue
        start, end, content, fit = found
        change = {
            "kind": content.format,
            "text": "\n".join(lines[start:end]),
            "content": content,
            "fit": fit,
            "title": heading,
        }
        before, after = (
            _split_paragraph(block.model_copy(update={"text": text}), heading)
            if (text := "\n".join(part).strip("\n")).strip()
            else []
            for part in (lines[:start], lines[end:])
        )
        return [*before, block.model_copy(update=change), *after]
    return [block]


def cap_blocks(blocks: list[FileBlock]) -> list[FileBlock]:
    """Break paragraphs, code and tables bigger than PIECE_MAX, so every piece can be made to
    fit: at blank lines first, then lines, sentences, and at last words. A file that is nothing
    but code stays one block (A13: "code files: one code block")."""
    only_code = all(block.kind == "code" for block in blocks)
    out: list[FileBlock] = []
    for block in blocks:
        too_big = reading_words(block) > PIECE_MAX or len(block.text) > MAX_TEXT_CHARS
        if not too_big or block.kind == "heading" or block.kind in SPECIAL:
            out.append(block)
        elif block.kind == "table":
            step = max(1, PIECE_MAX // (W_TABLE_CELL * max(1, len(block.rows[0]))))
            header, body = block.rows[0], block.rows[1:]
            for i in range(0, len(body), step):
                rows = [header, *body[i : i + step]]
                text = "\n".join("\t".join(row) for row in rows)
                out.append(block.model_copy(update={"rows": rows, "text": text}))
        elif block.kind == "code":
            most = len(block.text) + 1 if only_code else PIECE_MAX // W_CODE_LINE
            for text in _packed(block.text.split("\n"), "\n", most, lambda _: 1):
                out.append(block.model_copy(update={"text": text}))
        else:
            for text in _cut_text(block.text):
                out.append(block.model_copy(update={"text": text}))
    return out


def _packed(parts: list[str], glue: str, most: float, size: Callable[[str], float]) -> list[str]:
    """Join parts in order into texts of at most `most` (by `size`) and MAX_TEXT_CHARS."""
    out: list[list[str]] = [[]]
    used = chars = 0.0
    for part in parts:
        add = size(part)
        if out[-1] and (used + add > most or chars + len(part) > MAX_TEXT_CHARS):
            out.append([])
            used = chars = 0
        out[-1].append(part)
        used, chars = used + add, chars + len(part) + len(glue)
    return [glue.join(group) for group in out if any(part.strip() for part in group)]


def _cut_text(text: str) -> list[str]:
    """A paragraph that is too big, in steps of about PIECE_MIN words: `split_blocks` (or AI)
    then chooses between them where the pieces start."""
    for pattern, glue in ((r"\n\s*\n", "\n\n"), (r"\n", "\n"), (r"(?<=[.!?…])\s+", " ")):
        parts = re.split(pattern, text)
        if len(parts) > 1:
            fine = [
                small
                for part in parts
                for small in (_cut_text(part) if len(part.split()) > PIECE_MAX else [part])
            ]
            return _packed(fine, glue, PIECE_MIN, lambda part: len(part.split()))
    return _packed(text.split(" "), " ", PIECE_MIN, lambda _: 1)


Span = tuple[int, int]


def closeness(words: float) -> float:
    """1 when a piece is in the size range, less the further it is outside."""
    return min(1.0, words / PIECE_MIN, PIECE_MAX / words) if words > 0 else 0.0


def _size(blocks: list[FileBlock], span: Span) -> float:
    return sum(reading_words(block) for block in blocks[span[0] : span[1]])


def split_fit(blocks: list[FileBlock], spans: list[Span]) -> float:
    """How well the cut fits the size range, weighted by words: 1 = every word is in a piece of
    the right size. It chooses the heading level, and the referee compares AI's cut with it."""
    sizes = [_size(blocks, span) for span in spans]
    total = sum(sizes)
    return sum(size * closeness(size) for size in sizes) / total if total else 1.0


def piece_sizes(blocks: list[FileBlock], spans: list[Span]) -> list[float]:
    """Reading-equivalent words of every piece."""
    return [_size(blocks, span) for span in spans]


def _key_words(blocks: list[FileBlock]) -> set[str]:
    return {word for block in blocks for word in words_in(block.text) if len(word) >= 4}


def cut_quality(blocks: list[FileBlock], spans: list[Span]) -> float:
    """The referee's measure of a cut, higher is better: the size fit, times how much each cut
    stands where the topic changes — at a heading, or between texts that share few key words."""
    changes = []
    for (start, cut), (_, end) in zip(spans, spans[1:], strict=False):
        if blocks[cut].kind == "heading":
            changes.append(1.0)
            continue
        before, after = _key_words(blocks[start:cut]), _key_words(blocks[cut:end])
        shared = len(before & after) / max(1, min(len(before), len(after)))
        changes.append(1 - shared)
    topic = sum(changes) / len(changes) if changes else 0.5
    return split_fit(blocks, spans) * (0.5 + 0.5 * topic)


def _cut_at(blocks: list[FileBlock], span: Span, level: int) -> list[Span]:
    start, end = span
    cuts = [start] + [
        i for i in range(start + 1, end) if blocks[i].kind == "heading" and blocks[i].level <= level
    ]
    return list(zip(cuts, [*cuts[1:], end], strict=True))


def _shrink(blocks: list[FileBlock], span: Span) -> list[Span]:
    """Cut a too-big span at its next heading level, else between blocks into equal parts."""
    size = _size(blocks, span)
    if size <= PIECE_MAX:
        return [span]
    start, end = span
    inner = {block.level for block in blocks[start + 1 : end] if block.kind == "heading"}
    if inner:
        parts = _cut_at(blocks, span, min(inner))
        return [small for part in parts for small in _shrink(blocks, part)]
    target = size / ceil(size / PIECE_MAX)
    out: list[Span] = []
    first, used = start, 0.0
    for i in range(start, end):
        words = reading_words(blocks[i])
        if used and used + words > PIECE_MAX:
            out.append((first, i))
            first, used = i, 0.0
        used += words
        if used >= target and i + 1 < end:
            out.append((first, i + 1))
            first, used = i + 1, 0.0
    if first < end:
        out.append((first, end))
    return out


def _start_level(blocks: list[FileBlock], span: Span) -> int:
    first = blocks[span[0]]
    return first.level if first.kind == "heading" else 99


def _join_small(blocks: list[FileBlock], spans: list[Span]) -> list[Span]:
    """Join a too-small piece with the next one, or with the one before when the next one opens
    a higher chapter. Never past PIECE_MAX; a section that is only a quiz, cards … stays alone."""
    spans = list(spans)
    i = 0
    while i < len(spans):
        size = _size(blocks, spans[i])
        only_special = not size or not any(
            block.kind not in SPECIAL and block.kind != "heading"
            for block in blocks[spans[i][0] : spans[i][1]]
        )
        has_special = any(b.kind in SPECIAL for b in blocks[spans[i][0] : spans[i][1]])
        if size >= PIECE_MIN or (only_special and has_special):
            i += 1
            continue
        level = _start_level(blocks, spans[i])
        after = spans[i + 1] if i + 1 < len(spans) else None
        before = spans[i - 1] if i else None
        if (
            after is not None
            and size + _size(blocks, after) <= PIECE_MAX
            # words before the first heading of the file belong to what follows them
            and (_start_level(blocks, after) >= min(level, 98) or (i == 0 and level == 99))
        ):
            spans[i : i + 2] = [(spans[i][0], after[1])]
        elif (
            before is not None
            and size + _size(blocks, before) <= PIECE_MAX
            and _start_level(blocks, before) <= level
        ):
            spans[i - 1 : i + 1] = [(before[0], spans[i][1])]
        else:
            i += 1
    return spans


def split_blocks(blocks: list[FileBlock]) -> list[Span]:
    """Where to cut (A13 step 3): cut at every heading level, cut big pieces further and join
    small ones, and keep the level whose pieces best fit the size range — the finer cut on a
    tie, so that one asset is about one topic. Every block is in exactly one span."""
    if not blocks:
        return []
    whole = (0, len(blocks))
    levels = sorted({block.level for block in blocks if block.kind == "heading"})
    cuts = [[whole], *(_cut_at(blocks, whole, level) for level in levels)]
    options = [
        _join_small(blocks, [small for span in cut for small in _shrink(blocks, span)])
        for cut in cuts
    ]
    return max(options, key=lambda spans: (round(split_fit(blocks, spans), 2), len(spans)))


def _markdown(block: FileBlock, base: int) -> str:
    if block.kind == "heading":
        return f"{'#' * min(6, block.level - base + 2)} {block.text}"
    if block.kind == "code":
        fence = "````" if "```" in block.text else "```"
        return f"{fence}{block.lang}\n{block.text}\n{fence}"
    if block.kind == "table":
        return markdown_table(block.rows)
    return block.text


def _short(text: str, limit: int = 200) -> str:
    text = " ".join(re.sub(r"[*_`#]+", "", text).split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def _paths(blocks: list[FileBlock]) -> list[list[str]]:
    """For every block, the headings above it, outermost first."""
    stack: list[FileBlock] = []
    out = []
    for block in blocks:
        if block.kind == "heading":
            stack = [above for above in stack if above.level < block.level]
        out.append([above.text for above in stack])
        if block.kind == "heading":
            stack.append(block)
    return out


def _title_after_preface(blocks: list[FileBlock]) -> str:
    """The first heading, when only a few words (a page header, a date) stand before it."""
    words = 0.0
    for block in blocks:
        if block.kind == "heading":
            return _short(block.text)
        words += reading_words(block)
        if words > MAX_PREFACE:
            break
    return ""


def _is_title_of_special(blocks: list[FileBlock], i: int, end: int) -> bool:
    """A heading with nothing but a quiz, cards … under it is their title, not text."""
    found = False
    for block in blocks[i + 1 : end]:
        if block.kind == "heading":
            return found and block.level <= blocks[i].level
        if block.kind not in SPECIAL:
            return False
        found = found or block.kind != "image"
    return found


def _group_title(blocks: list[FileBlock], first: int, end: int) -> str:
    """The name of a piece that joined small sections of one level (a group of slides): both
    names for two ("Special operators · Friend function"); for more, the one with over half of
    the words, else "" (the first one names it)."""
    level = blocks[first].level
    starts = [
        i for i in range(first, end) if blocks[i].kind == "heading" and blocks[i].level == level
    ]
    if len(starts) < 2 or any(
        blocks[i].kind == "heading" and blocks[i].level < level for i in range(first, end)
    ):
        return ""
    if len(starts) == 2:
        return _short(" · ".join(blocks[i].text for i in starts))
    bounds = [*starts[1:], end]
    sizes = [
        sum(reading_words(b) for b in blocks[a + 1 : z] if b.kind not in SPECIAL)
        for a, z in zip(starts, bounds, strict=True)
    ]
    biggest = max(range(len(starts)), key=lambda n: (sizes[n], -n))
    return _short(blocks[starts[biggest]].text) if sizes[biggest] * 2 > sum(sizes) else ""


def _distinct(piece: AssetPiece) -> str:
    """A few words of what a quiz or card set holds, to tell it from its section's text."""
    content = piece.content
    if content.format == "flashcard":
        return ", ".join(_short(card.front, 40) for card in content.cards[:3])
    if content.format == "quiz":
        return _short(content.items[0].question, 60)
    if content.format == "links":
        return ", ".join(_short(link.title or link.url, 40) for link in content.links[:3])
    if content.format == "comparison":
        return " / ".join(_short(panel.title, 40) for panel in content.panels[:3])
    return ""


def build_pieces(
    structure: FileStructure, spans: list[Span], name: str, titles: list[str] | None = None
) -> list[AssetPiece]:
    """Write the assets of a cut, in file order: one Text box per span, and the quizzes, cards,
    comparisons, links and pictures that stood in it (A13 step 4)."""
    blocks, tree = structure.blocks, structure.tree_confidence
    paths = _paths(blocks)
    continued: dict[str, int] = {}  # pieces cut out of one long section: "Title (2)"
    pieces: list[tuple[int, AssetPiece]] = []  # with the block each one starts at
    for number, (start, end) in enumerate(spans):
        specials = [i for i in range(start, end) if blocks[i].kind in SPECIAL]
        texts = [
            i
            for i in range(start, end)
            if blocks[i].kind not in SPECIAL
            and not (blocks[i].kind == "heading" and _is_title_of_special(blocks, i, end))
        ]
        title = _short(titles[number]) if titles else ""
        body = next((i for i in texts if blocks[i].kind != "heading"), None)
        if texts and (body is not None or not specials):
            # The heading right above the first real text names the piece and leaves the text;
            # a chapter heading before it, with no text of its own, stays in the text.
            lead = [i for i in texts if body is None or i < body]
            if lead and not title:
                title = _short(blocks[lead[-1]].text)
            if lead and title == _short(blocks[lead[-1]].text) and not titles:
                title = _group_title(blocks, lead[-1], end) or title
            named = next((i for i in reversed(lead) if blocks[i].text == title), None)
            pages = sorted({blocks[i].page for i in texts})
            if named is not None and len(texts) > 1:
                texts.remove(named)
            base = min((blocks[i].level for i in texts if blocks[i].kind == "heading"), default=1)
            markdown = "\n\n".join(_markdown(blocks[i], base) for i in texts)
            if not title and paths[start]:
                above = _short(paths[start][-1], 190)
                continued[above] = continued.get(above, 1) + 1
                title = f"{above} ({continued[above]})"
            if not title:
                title = _title_after_preface([blocks[i] for i in texts])
            if not title and len(spans) > 1:
                first_line = next((li for li in markdown.splitlines() if _short(li)), "")
                title = _short(_plain(first_line), 80)
            if len(spans) == 1:
                sure = WHOLE_FILE
            elif blocks[start].kind == "heading" or start == 0:
                sure = tree
            else:
                sure = min(tree, FORCED_CUT)
            piece = AssetPiece(
                title=title or _short(name) or "—",
                content=TextContent(markdown=markdown),
                pages=pages,
                headings=paths[start if named is None else named],
                confidence=round(sure, 3),
            )
            pieces.append((lead[0] if lead else texts[0], piece))
        for i in specials:
            found = _special_pieces(blocks[i], paths[i], title or _short(name), tree)
            pieces.extend((i, piece) for piece in found)
    out = [piece for _, piece in sorted(pieces, key=lambda pair: pair[0])]
    # a quiz, card set … named like another piece says what it holds: "Title — term, term"
    used = Counter(piece.title for piece in out)
    for piece in out:
        if piece.content.format in SPECIAL and used[piece.title] > 1:
            if extra := _distinct(piece):
                piece.title = _short(f"{piece.title} — {extra}", 200)
    # several pictures of one section on one page: "Title (p. 2)", "Title (p. 2, 2)" …
    shared = Counter(piece.title for piece in out if piece.content.format == "image")
    seen: Counter[str] = Counter()
    for piece in out:
        if piece.content.format == "image" and shared[piece.title] > 1:
            seen[piece.title] += 1
            if seen[piece.title] > 1:
                piece.title = f"{piece.title[:-1]}, {seen[piece.title]})"
    return out


def _special_pieces(block: FileBlock, path: list[str], title: str, tree: float) -> list[AssetPiece]:
    if block.kind == "image":
        content = ImageContent(ocr_text=block.text)
        named = _short(path[-1], 180) if path else _short(title, 180)
        return [
            AssetPiece(
                title=f"{named} (p. {block.page})" if named else f"p. {block.page}",
                content=content,
                pages=[block.page],
                headings=path,
                image=block.image,
            )
        ]
    contents = [block.content]
    if block.kind in LIST_FIELD:  # a very long list becomes several assets
        field, most = LIST_FIELD[block.kind]
        items = getattr(block.content, field)
        contents = [
            type(block.content)(**{field: items[i : i + most]}) for i in range(0, len(items), most)
        ]
    return [
        AssetPiece(
            title=_short(block.title) or title or "—",
            content=content,
            pages=[block.page],
            headings=path,
            confidence=round(block.fit * tree, 3),
        )
        for content in contents
    ]


# --- The whole algorithm, and AI's version of it -------------------------------------------------


def prepare(structure: FileStructure) -> FileStructure:
    """Find the special formats and cap the block size, before cutting."""
    return structure.model_copy(update={"blocks": cap_blocks(find_formats(structure.blocks))})


def convert(structure: FileStructure, name: str) -> list[AssetPiece]:
    """A13 without AI: blocks → assets."""
    ready = prepare(structure)
    return build_pieces(ready, split_blocks(ready.blocks), name)


def file_confidence(pieces: list[AssetPiece]) -> float:
    """One number for the file: the pieces' confidence, weighted by their text."""
    weights = [1 + len(words_in(piece_text(piece))) for piece in pieces]
    if not pieces:
        return 0.0
    return sum(w * p.confidence for w, p in zip(weights, pieces, strict=True)) / sum(weights)


def piece_text(piece: AssetPiece) -> str:
    """Everything a piece says: the headings above it, its title and its content."""
    return "\n".join([*piece.headings, piece.title, as_markdown(piece)])


def as_markdown(piece: AssetPiece) -> str:
    """A piece as Markdown, to add any format to a Text box (merge into an asset)."""
    content = piece.content
    if isinstance(content, TextContent):
        return content.markdown
    if isinstance(content, QuizContent):
        return "\n\n".join(
            f"{item.question}\n\n→ {item.answer}" if item.answer else item.question
            for item in content.items
        )
    if isinstance(content, FlashcardContent):
        return "\n".join(f"- **{card.front}**: {card.back}" for card in content.cards)
    if isinstance(content, LinksContent):
        return "\n".join(f"- [{link.title or link.url}]({link.url})" for link in content.links)
    if isinstance(content, ComparisonContent):
        return "\n\n".join(
            "\n".join([f"**{panel.title}**", "", *(f"- {d}" for d in panel.details)])
            for panel in content.panels
        )
    return getattr(content, "ocr_text", "") or getattr(content, "url", None) or ""


def outline(blocks: list[FileBlock], spans: list[Span]) -> str:
    """What AI sees of the file: one line per block with its number, kind, size and first words;
    `>` marks where the algorithm cut (never the whole text, AGENTS.md 6.6)."""
    starts = {start for start, _ in spans}
    lines = []
    for i, block in enumerate(blocks):
        kind = f"h{block.level}" if block.kind == "heading" else block.kind
        first = " ".join(block.text.split()[:14])
        mark = ">" if i in starts else " "
        lines.append(f"{mark}{i} [{kind}, {len(words_in(block.text))} words] {first}")
    return "\n".join(lines)


def apply_proposal(
    structure: FileStructure, proposal: SplitProposal, name: str
) -> tuple[FileStructure, list[Span], list[AssetPiece]] | None:
    """Pieces cut the way AI proposed, or None when the proposal is not a valid cut. The text
    itself always comes from the file, so AI cannot add or drop any."""
    blocks = list(structure.blocks)
    starts = [piece.first_block for piece in proposal.pieces]
    if not blocks or starts[0] != 0 or starts != sorted(set(starts)) or starts[-1] >= len(blocks):
        return None
    for i in proposal.as_text:
        if not 0 <= i < len(blocks):
            return None
        if blocks[i].kind in SPECIAL and blocks[i].kind != "image":
            kind = "table" if blocks[i].rows else "paragraph"
            blocks[i] = blocks[i].model_copy(update={"kind": kind, "content": None})
    spans = list(zip(starts, [*starts[1:], len(blocks)], strict=True))
    changed = structure.model_copy(update={"blocks": blocks})
    return changed, spans, build_pieces(changed, spans, name, [p.title for p in proposal.pieces])
