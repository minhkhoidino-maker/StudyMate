"""Review #5: extract_page_images caps while it iterates and survives one bad image."""

import io
from pathlib import Path

import pytest
from PIL import Image

from src.library import parsing


def _png(shade: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (240, 180), (shade, 10, 10)).save(buf, format="PNG")
    return buf.getvalue()


class _Img:
    def __init__(self, data: bytes) -> None:
        self.data = data


class _Images:
    """Like pypdf's lazy image list: decoding happens when an item is accessed."""

    def __init__(self, items: list, counter: list[int]) -> None:
        self.items = items
        self.counter = counter

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int) -> _Img:
        self.counter[0] += 1
        item = self.items[index]
        if isinstance(item, Exception):
            raise item
        return _Img(item)

    def __iter__(self):
        for i in range(len(self.items)):
            yield self[i]


class _Page:
    def __init__(self, images: _Images) -> None:
        self.images = images


def _reader(pages: list[list], counter: list[int]):
    class FakeReader:
        def __init__(self, _path: str) -> None:
            self.pages = [_Page(_Images(items, counter)) for items in pages]

    return FakeReader


def test_one_bad_image_does_not_fail_the_whole_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    counter = [0]
    pages = [[ValueError("bad stream"), _png(1)], [_png(2)]]
    monkeypatch.setattr(parsing, "PdfReader", _reader(pages, counter))
    found = parsing.extract_page_images(Path("x.pdf"), "pdf")
    assert [page for page, _, _ in found] == [1, 2]


def test_caps_apply_while_iterating_not_after_decoding_everything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    counter = [0]
    pages = [[_png(page * 10 + i) for i in range(6)] for page in range(1, 31)]
    monkeypatch.setattr(parsing, "PdfReader", _reader(pages, counter))
    found = parsing.extract_page_images(Path("x.pdf"), "pdf")
    assert len(found) == parsing.MAX_IMAGES_PER_FILE
    assert counter[0] <= parsing.MAX_IMAGES_PER_FILE + 2  # 180 images exist; ~20 were decoded
