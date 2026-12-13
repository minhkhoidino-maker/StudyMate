"""A13 File → Book (v2 WP05): headings are found, text is cut into right-sized pieces, each piece
gets the format that fits it, and no word of the file is lost. Pure functions: no database, no
AI. Spec: docs/v2/04 Algorithms/A13 File to Book conversion.md."""

import io
from collections import Counter
from pathlib import Path

import pytest

from src.books.convert import (
    PIECE_MAX,
    PIECE_MIN,
    apply_proposal,
    convert,
    cut_quality,
    file_confidence,
    link_of,
    piece_sizes,
    piece_text,
    prepare,
    split_blocks,
    table_content,
    term_of,
    words_in,
)
from src.books.structure import (
    blank_picture,
    collapse_runs,
    heading_sizes,
    numbered_level,
    pdf_blocks,
    read_structure,
    running_headers,
    slide_title_size,
    text_blocks,
)
from src.models.schemas import FileBlock, FileStructure, SplitPiece, SplitProposal
from tests.books import sample_files as samples
from tests.books.sample_files import words


def read(tmp_path: Path, name: str, data: bytes | str):
    path = tmp_path / name
    path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    structure, pictures = read_structure(path, name.rsplit(".", 1)[1])
    return structure, pictures, convert(structure, "file")


def formats(pieces) -> list[str]:
    return [piece.content.format for piece in pieces]


def lost_words(structure: FileStructure, pieces) -> Counter:
    before = Counter(w for block in structure.blocks for w in words_in(block.text))
    return before - Counter(w for piece in pieces for w in words_in(piece_text(piece)))


# --- Headings -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "level"),
    [
        ("Chương 2: Đệ quy", 1),
        ("Chapter IV", 1),
        ("IV. Kết quả", 1),
        ("1.3 Tìm kiếm nhị phân", 2),
        ("2.1.4 Edge cases", 3),
        ("Câu 1: Đệ quy là gì?", 0),  # an exercise, not a heading
        ("Phần 1 và phần 2 của đề này khác nhau.", 0),
        ("3.14 là số pi.", 0),
        ("Đây là một câu văn bình thường", 0),
    ],
)
def test_numbering_gives_the_heading_level(line: str, level: int) -> None:
    assert numbered_level(line) == level


def test_body_size_is_the_most_common_and_one_big_line_is_not_a_level() -> None:
    body = [("chữ thường trong bài " * 4, 11.0)] * 30
    sizes = heading_sizes([*body, ("Chương một", 18.0), ("Chương hai", 18.0), ("!", 60.0)])
    assert sizes == (11.0, [18.0])


def test_running_headers_ignore_page_numbers() -> None:
    pages = [["Khoa CNTT", f"nội dung {'abcdef'[i]}", f"Trang {i + 1}/6"] for i in range(6)]
    assert running_headers(pages) == {"Khoa CNTT", "Trang #/#"}
    assert running_headers(pages[:2]) == set()  # two pages prove nothing


def test_pdf_headings_come_from_font_sizes(tmp_path: Path) -> None:
    page = lambda name, topic: [  # noqa: E731
        ("KHOA CNTT", 8),
        (name, 20),
        *[(words(f"{topic}{i}x", 10), 11) for i in range(18)],
    ]
    data = samples.pdf([page("Recursion", "a"), page("Sorting", "b"), page("Graphs", "c")])
    structure, _, pieces = read(tmp_path, "slides.pdf", data)
    assert structure.tree_confidence == 0.7 and structure.page_count == 3
    assert [piece.title for piece in pieces] == ["Recursion", "Sorting", "Graphs"]
    assert [piece.pages for piece in pieces] == [[1], [2], [3]]
    said = " ".join(piece_text(piece) for piece in pieces)
    assert said.count("KHOA CNTT") == 1  # a running header is kept once
    assert not lost_words(structure, pieces)


def test_the_pdfs_own_outline_wins_over_font_sizes(tmp_path: Path) -> None:
    page = lambda name, topic: [  # noqa: E731
        (name, 11),
        ("Big but not a title", 20),
        *[(words(f"{topic}{i}x", 10), 11) for i in range(18)],
    ]
    data = samples.pdf(
        [page("Recursion", "a"), page("Sorting", "b")], [("Recursion", 1), ("Sorting", 2)]
    )
    structure, _, pieces = read(tmp_path, "book.pdf", data)
    assert structure.tree_confidence == 1
    assert [piece.title for piece in pieces] == ["Recursion", "Sorting"]


def test_doubled_bold_text_and_symbol_bullets_are_cleaned() -> None:
    line = lambda text: (text, 11.0, False)  # noqa: E731
    pages = [[line("/square6 /square6Object Object"), line("Class of things Class of things")]]
    blocks, _ = pdf_blocks(pages, {})
    assert blocks[0].text == "Object\nClass of things"


def test_plain_text_without_numbering_has_no_headings() -> None:
    blocks, confidence = text_blocks("Một đoạn văn.\n\nĐoạn thứ hai.")
    assert [block.kind for block in blocks] == ["paragraph"] and confidence == 0.3


# --- Size -------------------------------------------------------------------------------------


def markdown(sections: list[tuple[str, int]]) -> str:
    return "\n\n".join(f"{h}\n\n{words(f't{i}x', n)}" for i, (h, n) in enumerate(sections))


def test_pieces_follow_the_headings(tmp_path: Path) -> None:
    text = markdown([("# Bài 1", 20), ("## Biến", 300), ("## Vòng lặp", 400), ("## Hàm", 350)])
    structure, _, pieces = read(tmp_path, "bai.md", text)
    assert [piece.title for piece in pieces] == ["Bài 1", "Vòng lặp", "Hàm"]  # intro joined
    assert pieces[1].headings == ["Bài 1"]
    assert not lost_words(structure, pieces)
    assert all(piece.confidence == 1 for piece in pieces)


def test_small_pieces_join_and_big_ones_are_cut(tmp_path: Path) -> None:
    text = markdown([("## A", 40), ("## B", 50), ("## C", 90), ("## D", 3000)])
    structure, _, pieces = read(tmp_path, "bai.md", text)
    ready = prepare(structure)
    sizes = piece_sizes(ready.blocks, split_blocks(ready.blocks))
    assert all(PIECE_MIN <= size <= PIECE_MAX for size in sizes)
    assert pieces[0].title == "A" and "## B" in pieces[0].content.markdown
    assert [piece.title for piece in pieces[1:]] == ["D", "D (2)", "D (3)"]
    assert not lost_words(structure, pieces)


def test_a_small_last_section_never_moves_into_the_next_chapter(tmp_path: Path) -> None:
    text = markdown([("# Một", 200), ("## Cuối một", 30), ("# Hai", 300)])
    _, _, pieces = read(tmp_path, "bai.md", text)
    assert [piece.title for piece in pieces] == ["Một", "Hai"]
    assert "Cuối một" in pieces[0].content.markdown


def test_one_endless_line_still_fits(tmp_path: Path) -> None:
    structure, _, pieces = read(tmp_path, "dai.txt", " ".join(f"từ{i}" for i in range(5000)))
    assert len(pieces) >= 5 and not lost_words(structure, pieces)
    assert file_confidence(pieces) < 0.6  # cut without any heading: AI may look at it


# --- Formats ----------------------------------------------------------------------------------


def test_questions_with_answers_become_a_quiz(tmp_path: Path) -> None:
    text = (
        f"## Đệ quy\n\n{words('dequy', 200)}\n\n## Ôn tập\n\n"
        "Câu 1: Đệ quy là gì?\nA. Vòng lặp\nB. Hàm tự gọi\nĐáp án: B\n"
        "**Câu 2.** Trường hợp cơ sở để làm gì? Đáp án: Để dừng\n"
    )
    structure, _, pieces = read(tmp_path, "bai.md", text)
    assert formats(pieces) == ["text", "quiz"]
    quiz = pieces[1]
    assert quiz.title == "Ôn tập" and len(quiz.content.items) == 2
    assert quiz.content.items[0].question.endswith("B. Hàm tự gọi")
    assert quiz.content.items[0].answer == "B"
    assert quiz.content.items[1].answer == "Để dừng"
    assert "Ôn tập" not in pieces[0].content.markdown


def test_numbered_exercises_need_answers_to_be_a_quiz(tmp_path: Path) -> None:
    solved = "Bài 1. Tính 12 x 4\nLời giải: 48\n\nBài 2. Tính 81 : 9\nLời giải: 9"
    page = FileBlock(kind="paragraph", text=solved)
    [quiz] = convert(FileStructure(blocks=[page]), "file")
    assert [item.answer for item in quiz.content.items] == ["48", "9"]
    steps = "1. Mở máy tính lên\n2. Chạy chương trình\n3. Đọc kết quả"
    assert formats(read(tmp_path, "buoc.md", steps)[2]) == ["text"]


def test_an_exam_paper_without_answers_stays_text(tmp_path: Path) -> None:
    text = "Câu 1: Đệ quy là gì?\nCâu 2: Vòng lặp là gì?\nCâu 3: Hàm là gì?"
    assert formats(read(tmp_path, "de.txt", text)[2]) == ["text"]


def test_term_lists_become_flash_cards(tmp_path: Path) -> None:
    text = (
        "# Từ khóa\n\nCác khái niệm cần nhớ\n\n- **Class**: khuôn mẫu của đối tượng\n"
        "- **Object**: một thể hiện của class\n- Đóng gói – che giấu trạng thái bên trong\n"
    )
    structure, _, pieces = read(tmp_path, "tu.md", text)
    assert formats(pieces) == ["text", "flashcard"]
    cards = pieces[1].content.cards
    assert [card.front for card in cards] == ["Class", "Object", "Đóng gói"]
    assert cards[0].back == "khuôn mẫu của đối tượng"
    assert not lost_words(structure, pieces)


@pytest.mark.parametrize(
    "line",
    [
        "Ví dụ: một cái hộp có nắp",
        "P2 = 12 - 1 = 11",
        "10:30 vào lớp học nhé",
        "https://example.com/a b c",
        "Đây là một câu văn dài hơn tám từ nên không phải thuật ngữ: thật vậy đó",
    ],
)
def test_these_lines_are_not_definitions(line: str) -> None:
    assert term_of(line) is None


def test_a_list_of_links_becomes_links(tmp_path: Path) -> None:
    text = "# Đọc thêm\n\n- [Python](https://docs.python.org)\n- Git: https://git-scm.com/doc\n"
    _, _, pieces = read(tmp_path, "link.md", text)
    assert formats(pieces) == ["links"] and pieces[0].title == "Đọc thêm"
    assert [link.title for link in pieces[0].content.links] == ["Python", "Git"]
    assert link_of("xem https://a.vn và https://b.vn") is None  # the second would be lost


def test_tables_by_their_columns() -> None:
    quiz, _ = table_content([["STT", "Câu hỏi", "A", "Đáp án"], ["1", "2+2?", "4", "A"]])
    assert quiz.format == "quiz" and quiz.items[0].question == "2+2?\nSTT: 1\nA: 4"
    cards, sure = table_content([["Term", "Definition"], ["stack", "last in, first out"]])
    assert cards.format == "flashcard" and sure == 1
    unnamed, unsure = table_content(
        [["stack", "last in first out"], ["queue", "first in first out"], ["heap", "a tree shape"]]
    )
    assert unnamed.format == "flashcard" and len(unnamed.cards) == 3 and unsure < 1
    compared, _ = table_content([["Tiêu chí", "TCP", "UDP"], ["Tin cậy", "có", "không"]])
    assert [panel.title for panel in compared.panels] == ["TCP", "UDP"]
    assert compared.panels[1].details == ["Tin cậy: không"]
    assert table_content([["Tên", "Tuổi", "Lớp"], ["An", "18", "A"]]) is None  # just a table
    assert table_content([["Năm", "Số"], ["2025", "10"], ["2026", "12"]]) is None


# --- File types -------------------------------------------------------------------------------


def test_docx_styles_lists_tables_and_pictures(tmp_path: Path) -> None:
    structure, pictures, pieces = read(tmp_path, "bai.docx", samples.docx())
    assert structure.tree_confidence == 1 and len(pictures) == 1
    assert formats(pieces) == ["text", "image", "text", "comparison"]
    assert pieces[0].title == "Mạng máy tính" and pieces[2].title == "TCP và UDP"
    assert "- Bắt tay ba bước\n- Kiểm soát luồng" in pieces[2].content.markdown
    # only the name of the "Tiêu chí" column goes: it became the comparison format itself
    assert lost_words(structure, pieces) == {"tiêu": 1, "chí": 1}


def test_slides_join_into_groups(tmp_path: Path) -> None:
    deck = [(f"Slide {n}", [words(f"s{n}x", 30), words(f"r{n}x", 30)]) for n in "abcdef"]
    structure, _, pieces = read(tmp_path, "bai.pptx", samples.pptx(deck))
    assert structure.page_count == 6 and structure.tree_confidence == 1
    assert [piece.pages for piece in pieces] == [[1, 2, 3], [4, 5, 6]]
    assert pieces[0].title == "Slide a" and "## Slide b" in pieces[0].content.markdown
    assert not lost_words(structure, pieces)


def test_workbook_sheets(tmp_path: Path) -> None:
    data = samples.xlsx(
        {
            "Từ vựng": [["Từ", "Nghĩa"], ["apple", "quả táo"], ["pear", "quả lê"]],
            "Quiz": [["Question", "Answer"], ["2 + 2?", 4], ["3 * 3?", 9.0]],
            "Điểm": [["Tên", "Toán", "Lý"], ["An", 8.5, 9], ["Bình", 7, None]],
            "Trống": [],
        }
    )
    structure, _, pieces = read(tmp_path, "so.xlsx", data)
    assert structure.page_count == 3
    assert formats(pieces) == ["flashcard", "quiz", "text"]
    assert [piece.title for piece in pieces] == ["Từ vựng", "Quiz", "Điểm"]
    assert [item.answer for item in pieces[1].content.items] == ["4", "9"]
    assert "| An | 8.5 | 9 |" in pieces[2].content.markdown


def test_csv_with_any_separator(tmp_path: Path) -> None:
    for mark in (",", ";", "\t"):
        text = f"Thuật ngữ{mark}Định nghĩa\nstack{mark}vào sau ra trước\n"
        _, _, pieces = read(tmp_path, "the.csv", text)
        assert formats(pieces) == ["flashcard"]
        assert pieces[0].content.cards[0].back == "vào sau ra trước"


def test_notebook_code_keeps_its_indentation(tmp_path: Path) -> None:
    cells = [("markdown", "# Đệ quy\nHàm tự gọi"), ("code", "def f(n):\n    return f(n - 1)")]
    structure, _, pieces = read(tmp_path, "bai.ipynb", samples.notebook(cells))
    assert formats(pieces) == ["text"] and pieces[0].title == "Đệ quy"
    assert "```python\ndef f(n):\n    return f(n - 1)\n```" in pieces[0].content.markdown


def test_code_file_is_one_code_block(tmp_path: Path) -> None:
    code = "\n".join(f"x{i} = {i}" for i in range(400))
    _, _, pieces = read(tmp_path, "a.py", code)
    assert len(pieces) == 1
    assert pieces[0].content.markdown == f"```python\n{code}\n```"


def test_odt_headings_lists_and_tables(tmp_path: Path) -> None:
    body = (
        '<text:h text:outline-level="1">Mở đầu</text:h><text:p>Xin<text:s text:c="2"/>chào</text:p>'
        "<text:list><text:list-item><text:p>ý một</text:p></text:list-item></text:list>"
        "<table:table><table:table-row><table:table-cell><text:p>a</text:p></table:table-cell>"
        "<table:table-cell><text:p>b</text:p></table:table-cell></table:table-row></table:table>"
    )
    structure, _, pieces = read(tmp_path, "bai.odt", samples.odt(body))
    assert pieces[0].title == "Mở đầu"
    assert "Xin  chào" in pieces[0].content.markdown and "- ý một" in pieces[0].content.markdown
    assert "| a | b |" in pieces[0].content.markdown


# --- AI's version -----------------------------------------------------------------------------


def two_topics() -> FileStructure:
    texts = [words("meo", 300), words("meo", 300), words("cho", 300), words("cho", 300)]
    return FileStructure(
        blocks=[FileBlock(kind="paragraph", text=text) for text in texts], tree_confidence=0.3
    )


def proposal(*starts: int, **more) -> SplitProposal:
    return SplitProposal(
        pieces=[SplitPiece(first_block=s, title=f"Phần {s}") for s in starts], **more
    )


def test_cut_quality_prefers_cutting_where_the_topic_changes() -> None:
    blocks = two_topics().blocks
    assert cut_quality(blocks, [(0, 2), (2, 4)]) > cut_quality(blocks, [(0, 1), (1, 4)])


def test_a_proposal_moves_cuts_but_never_text() -> None:
    structure = two_topics()
    _, spans, pieces = apply_proposal(structure, proposal(0, 2), "file")
    assert spans == [(0, 2), (2, 4)]
    assert [piece.title for piece in pieces] == ["Phần 0", "Phần 2"]
    assert not lost_words(structure, pieces)


def test_invalid_proposals_are_refused() -> None:
    structure = two_topics()
    for bad in (proposal(1, 2), proposal(0, 2, 2), proposal(0, 9), proposal(0, as_text=[7])):
        assert apply_proposal(structure, bad, "file") is None


def test_ai_can_turn_false_cards_back_into_text(tmp_path: Path) -> None:
    text = "- An: học rất giỏi\n- Bình: chơi bóng đá\n- Chi: thích đọc sách\n"
    structure, _, pieces = read(tmp_path, "lop.md", text)
    assert formats(pieces) == ["flashcard"]
    _, _, changed = apply_proposal(prepare(structure), proposal(0, as_text=[0]), "file")
    assert formats(changed) == ["text"] and "Bình" in changed[0].content.markdown


# --- Slide decks exported to PDF (two real lecture decks: shadow text, repeated titles) --------


def _slide(title: str, *body: str) -> list[tuple[str, float, bool]]:
    topic = "".join(c for c in title.lower() if c.isalpha())[:6]  # no digits: pages differ
    filler = [(words(f"{topic}x", 12), 14.0, False)] * 6  # mostly body text
    return [(title, 28.0, False), *[(line, 14.0, False) for line in body], *filler]


def test_shadow_text_mixed_into_every_line_is_undoubled() -> None:
    assert collapse_runs("Operator n Operator n- -nary? nary?") == "Operator n-nary?"
    pages = [
        _slide(
            f"{name} {name}",
            "Operator on Operator on int int vs. Fraction: vs. Fraction:",
            "int int c = a + b; c = a + b;",
            "Re Re- -definable operators: definable operators:",
        )
        for name in ("Operator function", "Special operators", "Friend function")
    ]
    blocks, _ = pdf_blocks(pages, {})
    assert blocks[0].text == "Operator function"
    assert blocks[1].text.split("\n")[:3] == [
        "Operator on int vs. Fraction:",
        "int c = a + b;",
        "Re-definable operators:",
    ]


def test_a_file_that_is_not_doubled_keeps_its_repeated_words() -> None:
    line = lambda text: (text, 11.0, False)  # noqa: E731
    pages = [[line("bye bye now"), *[line(f"line {n} of the text") for n in range(9)]]] * 2
    blocks, _ = pdf_blocks(pages, {})
    assert blocks[0].text.startswith("bye bye now")


def test_symbol_bullets_inside_a_line_are_removed() -> None:
    pages = [
        _slide(name, f"{name}: /square6 /square6Operator > (class Fraction).")
        for name in ("Practice", "Homework", "Summary")
    ]
    blocks, _ = pdf_blocks(pages, {})
    assert "/square" not in blocks[1].text


def test_slide_deck_bullets_of_any_size_are_text_and_repeats_join(tmp_path: Path) -> None:
    footer = ("Object Oriented Programming - Teacher Name", 10)
    agenda = [("Contents", 28), ("Operator function.", 22), ("Friend function.", 22), footer]
    deck = [
        agenda,
        [("1. Operator function", 28), ("Concepts:", 22), (words("op", 40), 18), footer],
        [("1. Operator function (cont.)", 28), ("1.1. Usage", 18), (words("us", 40), 18), footer],
        agenda,
        [("2. Friend function", 28), ("Access:", 22), (words("fr", 40), 18), footer],
    ]
    structure, _, pieces = read(tmp_path, "deck.pdf", samples.pdf(deck))
    headings = [(b.text, b.level) for b in structure.blocks if b.kind == "heading"]
    assert headings == [
        ("Contents", 1),
        ("1. Operator function", 1),
        ("1.1. Usage", 2),  # numbered "2.1." lines inside a slide name its parts
        ("2. Friend function", 1),
    ]
    said = " ".join(piece_text(piece) for piece in pieces)
    assert said.count("Friend function.") == 1  # the agenda shown again is kept once
    assert said.count("Teacher Name") <= 1  # running footer, page number glued or not


def test_a_slide_title_drawn_after_its_text_moves_up() -> None:
    def page(n: int, a: str, b: str) -> list[tuple[str, float, bool, float]]:
        text = lambda topic: " ".join(f"{topic}{w}" for w in "abcdefghijklmnopqrst")  # noqa: E731
        return [
            (f"About {a}: {text(a)}", 14.0, False, -600.0),  # drawn first, below its title
            (f"{n}. Title {a}", 28.0, False, -740.0),
            (f"{n + 1}. Title {b}", 28.0, False, -380.0),  # the next slide on the page
            (f"About {b}: {text(b)}", 14.0, False, -330.0),
        ]

    pages = [page(1, "alpha", "beta"), page(3, "gamma", "delta"), page(5, "kappa", "omega")]
    blocks, _ = pdf_blocks(pages, {})
    assert [b.text.split(":")[0] for b in blocks[:4]] == [
        "1. Title alpha",
        "About alpha",
        "2. Title beta",  # never glued to "1. Title alpha"
        "About beta",
    ]


def test_a_book_with_some_big_headings_is_not_a_slide_deck() -> None:
    sizes = [[("Chapter", 20.0)] + [("body", 11.0)] * 30] + [[("body", 11.0)] * 30] * 5
    assert slide_title_size(sizes, [20.0]) is None
    deck = [[("Title", 20.0), ("bullet", 11.0)]] * 5
    assert slide_title_size(deck, [20.0]) == 20.0


def test_pictures_are_named_by_page_and_blank_ones_skipped(tmp_path: Path) -> None:
    from PIL import Image

    blank = io.BytesIO()
    Image.new("RGB", (400, 300), (255, 255, 255)).save(blank, "PNG")
    assert blank_picture(blank.getvalue()) and not blank_picture(samples.png())
    blocks = [
        FileBlock(kind="heading", text="Graphs", level=1, page=1),
        FileBlock(kind="paragraph", text=words("g", 200), page=1),
        FileBlock(kind="image", image=0, page=2),
        FileBlock(kind="image", image=1, page=2),
    ]
    pieces = convert(FileStructure(blocks=blocks), "file")
    assert [p.title for p in pieces] == ["Graphs", "Graphs (p. 2)", "Graphs (p. 2, 2)"]


def test_two_small_sections_joined_keep_both_names(tmp_path: Path) -> None:
    text = markdown([("# Bài", 1100), ("## Special operators", 60), ("## Friend function", 70)])
    _, _, pieces = read(tmp_path, "bai.md", text)
    assert pieces[-1].title == "Special operators · Friend function"
    assert "## Special operators" in pieces[-1].content.markdown
