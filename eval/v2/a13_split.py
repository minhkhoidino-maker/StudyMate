"""Benchmark of A13 File → Book (v2 WP05): where files are cut, and which format text gets.

Usage: python -m eval.v2.a13_split     (no AI, no network, no database)

Cuts: each document's own headings are the truth about where a topic starts. The same text is read
as Markdown (headings marked), as a PDF made here (headings only bigger) and as plain text with
the headings taken out, and cut by A13. Baselines: one piece per PDF page, and every 500 words.
Formats: hand-written snippets with the format they should get (data/a13_formats.jsonl)."""

import json
import tempfile
import textwrap
from collections import Counter
from pathlib import Path

from src.books.convert import (
    PIECE_MAX,
    PIECE_MIN,
    build_pieces,
    convert,
    piece_sizes,
    piece_text,
    prepare,
    split_blocks,
    words_in,
)
from src.books.structure import read_structure
from src.models.schemas import FileBlock, FileStructure
from tests.books.sample_files import pdf

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = [
    "eval/corpus/ct-week2-decomposition-abstraction.md",
    "eval/corpus/pt-recursion.md",
    "eval/v2/cases/a13_documents/architecture.md",
    "eval/v2/cases/a13_documents/ai-integration.md",
    "eval/v2/cases/a13_documents/planner.md",
    "eval/v2/cases/a13_documents/frontend-design.md",
]
FORMATS = Path(__file__).parent / "cases" / "a13_formats.jsonl"
LINES_PER_PAGE, LINE_CHARS, FIXED_WORDS, TOLERANCE = 45, 90, 500, 3


def _read(data: bytes, file_type: str) -> FileStructure:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"sample.{file_type}"
        path.write_bytes(data)
        return read_structure(path, file_type)[0]


def _latin(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1").replace("?", " ")


def _as_pdf(blocks: list[FileBlock]) -> tuple[bytes, list[int]]:
    """The document as a PDF whose headings are only bigger, and the word each page starts at."""
    pages: list[list[tuple[str, int]]] = [[]]
    starts, seen = [0], 0
    for block in blocks:
        size = max(12, 20 - 2 * block.level) if block.kind == "heading" else 10
        for raw in block.text.splitlines():
            for line in textwrap.wrap(raw, LINE_CHARS) or []:
                if len(pages[-1]) >= LINES_PER_PAGE:
                    pages.append([])
                    starts.append(seen)
                pages[-1].append((line, size))
                seen += len(words_in(line))
    return pdf(pages), starts


def _cuts(blocks: list[FileBlock], spans: list[tuple[int, int]]) -> list[int]:
    """The word every piece but the first starts at."""
    at, seen = [], 0
    for block in blocks:
        at.append(seen)
        seen += len(words_in(block.text))
    return [at[start] for start, _ in spans[1:]]


def _headings(blocks: list[FileBlock], keep: bool) -> list[int]:
    """The word each section starts at; with `keep=False`, counted without the heading lines."""
    at, seen = [], 0
    for block in blocks:
        if block.kind == "heading":
            at.append(seen)
            seen += len(words_in(block.text)) if keep else 0
        else:
            seen += len(words_in(block.text))
    return at


def _good(cuts: list[int], truth: list[int]) -> int:
    return sum(any(abs(cut - start) <= TOLERANCE for start in truth) for cut in cuts)


def cut_table() -> list[tuple[str, int, int, float, int]]:
    """(method, pieces' cuts, cuts at a topic start, share of words in right-size pieces, words
    lost) summed over the documents."""
    total: dict[str, Counter] = {}

    def add(method: str, cuts: list[int], truth: list[int], sizes: list[float], lost: int) -> None:
        row = total.setdefault(method, Counter())
        fits = sum(size for size in sizes if PIECE_MIN <= size <= PIECE_MAX)
        row.update(cuts=len(cuts), good=_good(cuts, truth), fits=fits, words=sum(sizes), lost=lost)

    for name in DOCUMENTS:
        marked = _read((ROOT / name).read_bytes(), "md")
        source = [
            block.model_copy(update={"text": _latin(block.text), "kind": kind, "rows": []})
            for block in marked.blocks
            for kind in ["heading" if block.kind == "heading" else "paragraph"]
        ]
        data, page_starts = _as_pdf(source)
        truth, bare_truth = _headings(source, True), _headings(source, False)
        bare = "\n\n".join(block.text for block in source if block.kind != "heading")
        for method, structure, real in (
            ("A13, headings marked (Markdown)", marked, _headings(marked.blocks, True)),
            ("A13, headings only bigger (PDF)", _read(data, "pdf"), truth),
            ("A13, no headings at all (TXT)", _read(bare.encode(), "txt"), bare_truth),
        ):
            ready = prepare(structure)
            spans = split_blocks(ready.blocks)
            before = Counter(w for block in structure.blocks for w in words_in(block.text))
            pieces = build_pieces(ready, spans, "file")
            before -= Counter(w for piece in pieces for w in words_in(piece_text(piece)))
            sizes = piece_sizes(ready.blocks, spans)
            add(method, _cuts(ready.blocks, spans), real, sizes, before.total())
        words = sum(len(words_in(block.text)) for block in source)
        for method, starts in (
            ("One piece per PDF page", page_starts),
            (f"A cut every {FIXED_WORDS} words", list(range(0, words, FIXED_WORDS))),
        ):
            sizes = [b - a for a, b in zip(starts, [*starts[1:], words], strict=True)]
            add(method, starts[1:], truth, sizes, 0)
    return [
        (method, row["cuts"], row["good"], row["fits"] / row["words"], row["lost"])
        for method, row in total.items()
    ]


def format_results() -> list[tuple[str, str, str]]:
    """(wanted format, found format, first line) of every snippet. A snippet is right when one
    asset has the wanted format and no other special format appears."""
    out = []
    for line in FORMATS.read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        kinds = {p.content.format for p in convert(_read(case["text"].encode(), "md"), "file")}
        found = "+".join(sorted(kinds - {"text"})) or "text"
        out.append((case["want"], found, case["text"].splitlines()[0]))
    return out


def main() -> None:
    """Print both tables (A13)."""
    print(f"{len(DOCUMENTS)} documents\n")
    print("| Method | Cuts | At a topic start | Words in right-size pieces | Words lost |")
    print("|---|---|---|---|---|")
    for method, cuts, good, fits, lost in cut_table():
        share = f"{good} ({good / cuts:.0%})" if cuts else "–"
        print(f"| {method} | {cuts} | {share} | {fits:.0%} | {lost} |")
    results = format_results()
    print("\n| Wanted format | Snippets | Right |\n|---|---|---|")
    for want in sorted({want for want, _, _ in results}):
        mine = [found == want for wanted, found, _ in results if wanted == want]
        print(f"| {want} | {len(mine)} | {sum(mine)} |")
    print(f"| **all** | {len(results)} | {sum(want == found for want, found, _ in results)} |\n")
    for want, found, first in results:
        if want != found:
            print(f"- wanted {want}, got {found}: “{first}”")


if __name__ == "__main__":
    main()
