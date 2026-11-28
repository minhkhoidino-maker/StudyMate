"""Review #12: chunk_code splits very long lines and uses the same page rule as the viewer."""

from src.library.parsing import MAX_CODE_CHARS, _split_code_pages, chunk_code


def test_a_very_long_line_is_split_into_bounded_chunks() -> None:
    text = "x = 1\n" + "d = '" + "z" * 6000 + "'\n" + "y = 2\n"
    chunks = chunk_code(text)
    assert all(len(body) <= MAX_CODE_CHARS for body, _, _, _ in chunks)
    long_line = [c for c in chunks if c[1] == c[2] == 2]
    assert len(long_line) >= 3  # the one line became several chunks, all pointing at line 2
    assert "".join(body for body, _, _, _ in long_line).count("z") == 6000


def test_chunk_pages_agree_with_the_pages_of_the_viewer() -> None:
    lines = [f"value_{i} = {i}  # " + "c" * 40 for i in range(250)]  # ~15000 chars: 5+ pages
    text = "\n".join(lines)
    pages = _split_code_pages(text)
    assert len(pages) > 3
    chunks = chunk_code(text)
    assert max(page for _, _, _, page in chunks) == len(pages)
    for _body, line_start, _, page in chunks:
        assert lines[line_start - 1].strip() in pages[page - 1]
