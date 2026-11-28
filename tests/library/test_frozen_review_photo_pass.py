"""Review #6: a short handwritten note is not re-read as a diagram."""

from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.models.schemas import OcrResult
from tests.library.test_frozen_code_and_diagrams import _chunks, _noise_png, _upload


def test_short_handwritten_notes_get_one_read_and_stay_image_ocr(signed_in: TestClient) -> None:
    seen: list[str] = []

    def fixture(system: str, user: str) -> OcrResult:
        seen.append(system)
        return OcrResult(text="Bài 3: ôn chương 2 trước thứ Sáu", confidence=0.9)

    StubClient.register(OcrResult, fixture)
    file = _upload(signed_in, "note.png", _noise_png(), "image/png")
    assert len(seen) == 1
    assert all(c.kind == "image_ocr" for c in _chunks(file["id"]))


def test_notes_with_one_small_sketch_are_not_a_drawing(signed_in: TestClient) -> None:
    words = " ".join(f"từ{i}" for i in range(60))
    seen: list[str] = []

    def fixture(system: str, user: str) -> OcrResult:
        seen.append(system)
        return OcrResult(text=f"{words}\n[diagram: a small tree]", confidence=0.9)

    StubClient.register(OcrResult, fixture)
    file = _upload(signed_in, "notes.png", _noise_png(), "image/png")
    assert len(seen) == 1
    assert all(c.kind == "image_ocr" for c in _chunks(file["id"]))
