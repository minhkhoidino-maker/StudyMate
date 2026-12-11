from pathlib import Path

from fastapi.testclient import TestClient

from src.ai.stub import StubClient
from src.db import SessionLocal
from src.models.schemas import OcrResult
from src.models.tables import StoredFileRow
from tests.library.search_helper import search_as  # v2: GET /search removed (D25)

API = "/api/v1"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
NOTES = "Đệ quy cần trường hợp cơ sở.\nThe base case stops the recursion."


def _upload(client: TestClient, data: bytes = PNG, name: str = "notes.png") -> dict:
    res = client.post(f"{API}/files", files={"file": (name, data, "image/png")})
    assert res.status_code == 202, res.text
    return client.get(f"{API}/files/{res.json()['id']}").json()


def _reads(text: str, confidence: float) -> None:
    StubClient.register(OcrResult, lambda system, user: OcrResult(text=text, confidence=confidence))


def test_photo_is_read_indexed_and_searchable(signed_in: TestClient) -> None:
    _reads(NOTES, 0.92)
    f = _upload(signed_in)
    assert f["status"] == "ready"
    assert f["ocr_confidence"] == 0.92
    page = signed_in.get(f"{API}/files/{f['id']}/pages/1").json()
    assert "trường hợp cơ sở" in page["text"]
    hits = search_as("an@example.com", "base case")
    assert hits[0]["file_id"] == f["id"]


def test_photo_without_ai_fails_then_retry_works(signed_in: TestClient) -> None:
    f = _upload(signed_in)
    assert f["status"] == "failed"
    assert "GEMINI_API_KEY" in f["error"]
    _reads(NOTES, 0.5)
    assert signed_in.post(f"{API}/files/{f['id']}/retry").status_code == 202
    again = signed_in.get(f"{API}/files/{f['id']}").json()
    assert again["status"] == "ready"
    assert again["ocr_confidence"] == 0.5


def test_photo_with_no_text_fails(signed_in: TestClient) -> None:
    _reads("", 0.0)
    f = _upload(signed_in)
    assert f["status"] == "failed"
    assert f["error"] == "No readable text in this photo"


def test_fake_image_is_rejected(signed_in: TestClient) -> None:
    res = signed_in.post(f"{API}/files", files={"file": ("x.png", b"not an image", "image/png")})
    assert res.status_code == 415
    assert res.json()["error"]["code"] == "FILE_TYPE_NOT_ALLOWED"


def test_delete_removes_photo_and_its_text(signed_in: TestClient) -> None:
    _reads(NOTES, 0.9)
    f = _upload(signed_in)
    with SessionLocal() as db:
        path = Path(db.get(StoredFileRow, f["id"]).storage_path)
    sidecar = path.with_name(path.name + ".ocr.txt")
    assert sidecar.exists()
    assert signed_in.delete(f"{API}/files/{f['id']}").status_code == 204
    assert not path.exists() and not sidecar.exists()
