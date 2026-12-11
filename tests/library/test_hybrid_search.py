from fastapi.testclient import TestClient

from src.db import SessionLocal
from src.models.tables import ChunkRow
from src.retrieval import search as search_module
from tests.library.search_helper import search_as  # v2: GET /search removed (D25)

API = "/api/v1"
TEXT = "A base case stops the recursion. " * 30


def test_meaning_match_finds_other_language(signed_in: TestClient, monkeypatch) -> None:
    res = signed_in.post(f"{API}/files", files={"file": ("rec.txt", TEXT.encode(), "text/plain")})
    file_id = res.json()["id"]
    with SessionLocal() as db:
        for chunk in db.query(ChunkRow).filter(ChunkRow.file_id == file_id):
            chunk.embedding = [1.0, 0.0]
        db.commit()
    monkeypatch.setattr(search_module, "_query_vector", lambda query: [1.0, 0.0])

    hits = search_as("an@example.com", "trường hợp cơ sở là gì")

    assert hits and hits[0]["file_id"] == file_id
    assert hits[0]["score"] >= 0.5  # cosine 1.0 blended with keyword coverage 0


def test_without_embeddings_search_is_keyword_only(signed_in: TestClient) -> None:
    signed_in.post(f"{API}/files", files={"file": ("rec.txt", TEXT.encode(), "text/plain")})
    assert search_as("an@example.com", "trường hợp cơ sở là gì") == []
