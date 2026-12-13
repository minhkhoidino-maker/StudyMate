"""Reading pictures (A03, v2 WP19): reading order, tables, diagrams, the give-up rule, the AI
fallback through the referee, and image assets read by the job or on request. The real engines
(PaddleOCR, VietOCR) are never loaded here: a fake engine stands in for them."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from src.ai.stub import StubClient
from src.books import ocr
from src.core.config import get_settings
from src.db import engine
from src.models.schemas import OcrResult
from src.models.tables import UserRow

API = "/api/v1"


def _line(text: str, x: float, y: float, conf: float = 0.95, w: float = 200, h: float = 30):
    return (text, conf, (x, y, x + w, y + h))


class _Result:
    def __init__(self, lines):
        self.json = {"res": {"rec_texts": [t for t, _, _ in lines],
                             "rec_scores": [c for _, c, _ in lines],
                             "rec_boxes": [list(b) for _, _, b in lines]}}  # fmt: skip


class FakePaddle:
    def __init__(self, lines):
        self.lines = lines

    def predict(self, image):
        return [_Result(self.lines)]


def _png(width: int = 800, height: int = 300) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def own_upload_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", tmp_path / "uploads")


# --- Pure parts --------------------------------------------------------------------------------


def test_reading_order_is_rows_then_left_to_right() -> None:
    lines = [_line("world", 300, 12), _line("Hello", 10, 10), _line("second row", 10, 80)]
    assert ocr.reading_order(lines) == "Hello world\nsecond row"
    assert ocr.table_markdown(lines) == ["| Hello | world |", "| second row |"]


def test_arrows_between_boxes_become_lines_with_their_direction() -> None:
    lines = [_line("Input", 20, 20, w=60), _line("Sort", 320, 20, w=60)]
    boxes = [(0, 0, 120, 80), (300, 0, 420, 80)]
    arrows = [(120, 40, 300, 40, 2), (5, 300, 600, 300, 0)]  # the second touches no box
    found, linked = ocr.diagram(lines, boxes, arrows)
    assert found == ["Input → Sort"] and linked == 0.5
    found, _ = ocr.diagram(lines, boxes, [(120, 40, 300, 40, 1)])
    assert found == ["Sort → Input"]


def test_the_give_up_rule() -> None:
    good = [_line("Recursion is a function calling itself", 0, 0)]
    assert ocr.give_up(good, 0.3, "printed", 1.0) == []
    blurry = [_line("xqzt vbnm", 0, 0, conf=0.4)]
    assert {"low_confidence", "many_low_lines", "few_real_words"} <= set(
        ocr.give_up(blurry, 0.3, "printed", 1.0)
    )
    assert ocr.give_up(good, 0.3, "diagram", 0.5) == ["type:diagram"]
    assert "type:chart" in ocr.give_up([], 0.0, "chart", 1.0)


def test_real_words_numbers_and_confidence() -> None:
    assert ocr.real_word_share("Đệ quy là hàm gọi chính nó 2024") == 1.0
    assert ocr.real_word_share("xqz bcd") == 0.0
    assert ocr.same_numbers("O(n log n), 2024", "2024 and n log n") is True
    assert ocr.same_numbers("2024", "2025") is False
    assert ocr.confidence([_line("Hello world", 0, 0, conf=0.9)], 1.0) == 0.9


def test_image_type_from_measurements() -> None:
    assert ocr.image_type(0.3, 0, 0, 0.0) == "printed"
    assert ocr.image_type(0.2, 3, 2, 0.0) == "diagram"
    assert ocr.image_type(0.2, 0, 8, 0.0) == "table"
    assert ocr.image_type(0.02, 0, 3, 0.6) == "chart"
    assert ocr.image_type(0.0, 0, 0, 0.0) == "empty"


def test_read_uses_the_engine_and_keeps_a_clear_page() -> None:
    ocr.use_engines({"paddle": FakePaddle([
        _line("Recursion is a function calling itself.", 20, 20),
        _line("Đệ quy là hàm gọi chính nó.", 20, 80),
    ])})  # fmt: skip
    found = ocr.read(_png())
    assert found["text"].startswith("Recursion is a function calling itself.\nĐệ quy")
    assert found["reasons"] == [] and found["image_type"] == "printed"
    assert found["engines"] == ["paddle"]


def test_without_an_engine_the_picture_goes_to_ai() -> None:
    assert ocr.read(_png())["reasons"] == ["no_engine"]


# --- Image assets --------------------------------------------------------------------------------


def _picture(client: TestClient) -> dict:
    res = client.post(f"{API}/books/upload", files={"file": ("board.png", _png())})
    assert res.status_code == 201, res.text
    return res.json()["assets"][0]


def test_a_clear_picture_is_read_by_ocr(signed_in: TestClient) -> None:
    ocr.use_engines({"paddle": FakePaddle([_line("Merge sort runs in n log n time", 10, 10)])})
    asset = _picture(signed_in)
    res = signed_in.post(f"{API}/assets/{asset['id']}/read")
    assert res.status_code == 200, res.text
    content = res.json()["content"]
    assert content["read_by"] == "ocr" and content["ocr_text"] == "Merge sort runs in n log n time"
    assert res.json()["version"] == 2


def test_a_picture_ocr_cannot_read_goes_to_ai(signed_in: TestClient) -> None:
    ocr.use_engines({"paddle": FakePaddle([_line("xq zt", 10, 10, conf=0.3)])})
    StubClient.register(
        OcrResult, lambda s, u: OcrResult(text="Binary search halves the range", confidence=0.9)
    )
    asset = _picture(signed_in)
    content = signed_in.post(f"{API}/assets/{asset['id']}/read").json()["content"]
    assert content["read_by"] == "ai" and content["ocr_text"] == "Binary search halves the range"


def test_without_ai_an_unreadable_picture_is_marked(signed_in: TestClient) -> None:
    signed_in.patch(f"{API}/auth/me", json={"ai_enabled": False})
    asset = _picture(signed_in)  # no engine, no AI
    content = signed_in.post(f"{API}/assets/{asset['id']}/read").json()["content"]
    assert content["unreadable"] is True and content["ocr_text"] == ""


def test_new_pictures_are_read_by_the_lazy_job(signed_in: TestClient) -> None:
    ocr.use_engines({"paddle": FakePaddle([_line("Queue keeps the frontier", 10, 10)])})
    asset = _picture(signed_in)
    with Session(engine) as db:
        user = db.query(UserRow).one()
        from src.core import jobs

        assert "a03_read_images" in jobs.run_due(db, user)
    content = signed_in.get(f"{API}/assets/{asset['id']}").json()["content"]
    assert content["ocr_text"] == "Queue keeps the frontier" and content["read_by"] == "ocr"


def test_only_picture_assets_are_read(signed_in: TestClient) -> None:
    book = signed_in.post(f"{API}/books", json={"name": "Notes"}).json()["id"]
    body = {"title": "T", "content": {"format": "text", "markdown": "hello"}}
    asset = signed_in.post(f"{API}/books/{book}/assets", json=body).json()["id"]
    assert signed_in.post(f"{API}/assets/{asset}/read").status_code == 422


# --- Two reads of one picture at once (the 2026-12-13 UNIQUE asset_versions crash) -------------


class _SecondReader(FakePaddle):
    """An engine that, the first time it reads, lets something else touch the same asset, as the
    upload's background read and the lazy job do when they meet."""

    def __init__(self, lines, meanwhile):
        super().__init__(lines)
        self.meanwhile = meanwhile

    def predict(self, image):
        meanwhile, self.meanwhile = self.meanwhile, None
        if meanwhile:
            meanwhile()
        return super().predict(image)


def _unread_picture(client: TestClient, monkeypatch) -> int:
    """A picture the upload did not read yet (its background read is switched off)."""
    from src.books import router

    monkeypatch.setattr(router, "_read_pictures", lambda *args: None)
    return _picture(client)["id"]


def _versions(asset_id: int) -> list[int]:
    from sqlalchemy import select

    from src.models.tables import AssetVersionRow

    with Session(engine) as db:
        query = select(AssetVersionRow.version).where(AssetVersionRow.asset_id == asset_id)
        return sorted(db.scalars(query))


def test_the_job_skips_a_picture_the_upload_is_reading(signed_in: TestClient, monkeypatch) -> None:
    from src.core import jobs

    asset_id = _unread_picture(signed_in, monkeypatch)

    def job_runs_meanwhile() -> None:
        with Session(engine) as other:
            assert "a03_read_images" in jobs.run_due(other, other.query(UserRow).one())

    ocr.use_engines({"paddle": _SecondReader([_line("Stack is last in first out", 10, 10)],
                                             job_runs_meanwhile)})  # fmt: skip
    with Session(engine) as db:
        ocr.read_asset(db, db.query(UserRow).one(), asset_id, only_new=True)
    assert _versions(asset_id) == [1, 2]
    content = signed_in.get(f"{API}/assets/{asset_id}").json()["content"]
    assert content["ocr_text"] == "Stack is last in first out"


def test_a_read_saves_after_another_change_of_the_same_asset(
    signed_in: TestClient, monkeypatch
) -> None:
    from src.books.assets import update_asset
    from src.models.schemas import AssetUpdate

    asset_id = _unread_picture(signed_in, monkeypatch)

    def renamed_meanwhile() -> None:
        with Session(engine) as other:
            user = other.query(UserRow).one()
            update_asset(other, user, asset_id, AssetUpdate(title="Whiteboard"))

    ocr.use_engines({"paddle": _SecondReader([_line("Heap keeps the smallest on top", 10, 10)],
                                             renamed_meanwhile)})  # fmt: skip
    res = signed_in.post(f"{API}/assets/{asset_id}/read")
    assert res.status_code == 200, res.text
    assert res.json()["version"] == 3 and res.json()["title"] == "Whiteboard"
    assert res.json()["content"]["ocr_text"] == "Heap keeps the smallest on top"
    assert _versions(asset_id) == [1, 2, 3]


def test_the_job_does_not_read_a_picture_twice(signed_in: TestClient, monkeypatch) -> None:
    asset_id = _unread_picture(signed_in, monkeypatch)

    def read_meanwhile() -> None:
        with Session(engine) as other:
            ocr.read_asset(other, other.query(UserRow).one(), asset_id)

    ocr.use_engines({"paddle": _SecondReader([_line("Graphs have nodes and edges", 10, 10)],
                                             read_meanwhile)})  # fmt: skip
    with Session(engine) as db:
        ocr.read_asset(db, db.query(UserRow).one(), asset_id, only_new=True)
    assert _versions(asset_id) == [1, 2]  # the job saw it was read and saved nothing
