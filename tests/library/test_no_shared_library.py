"""ADR 0015: the shared course library (LIB-11) is dropped. Old rows with no owner are never
read, searched, offered or used for exams, and `seed --drop-shared` deletes them."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from src.ai.stub import StubClient
from src.core.config import get_settings
from src.db import SessionLocal
from src.exams.service import parse_exam_request
from src.library.service import delete_shared_files
from src.models.tables import ChunkRow, StoredFileRow, UserRow
from src.retrieval.search import index_chunks

API = "/api/v1"
SEARCH_BUTTON = "Tìm AVL tree balancing trong tài liệu của mình"


def _file(user_id: int | None, name: str = "DSA_Chapter4.md") -> int:
    """A ready, indexed file about AVL trees with its bytes on disk; no owner when user_id=None."""
    folder = get_settings().UPLOAD_DIR / (str(user_id) if user_id else "shared")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}-{user_id}.md"
    path.write_text("An AVL tree is a self-balancing binary search tree.", encoding="utf-8")
    with SessionLocal() as db:
        row = StoredFileRow(
            user_id=user_id,
            name=name,
            file_type="md",
            size_bytes=10,
            storage_path=str(path),
            status="ready",
        )
        db.add(row)
        db.flush()
        chunk = ChunkRow(file_id=row.id, page=1, chunk_index=0, text=path.read_text("utf-8"))
        db.add(chunk)
        db.flush()
        index_chunks(db, [chunk])
        db.commit()
        return row.id


def _chat(client: TestClient, body: dict) -> dict:
    res = client.post(f"{API}/chat", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def test_shared_file_is_not_offered_or_searched(signed_in: TestClient) -> None:
    """CHT-07: no "Find … in my files" button for a file the student does not own."""
    _file(None)
    body = _chat(signed_in, {"text": "Explain AVL tree balancing"})
    assert SEARCH_BUTTON not in body["quick_replies"]
    body = _chat(signed_in, {"text": SEARCH_BUTTON})
    assert body["route"] == "retrieval" and body["sources"] == []


def test_attached_shared_file_is_not_read(signed_in: TestClient) -> None:
    """CHT-07: an attached id of a file with no owner gives no passages."""
    shared = _file(None)
    body = _chat(signed_in, {"text": "tóm tắt file này", "attached_file_ids": [shared]})
    assert body["sources"] == []


def test_shared_file_is_not_an_exam_source(signed_in: TestClient) -> None:
    """EXM-15: the exam card only offers the student's own files."""
    _file(None)
    with SessionLocal() as db:
        user = db.scalar(select(UserRow))
        own = _file(user.id, name="OOP_Notes.md")
        exam, _warnings = parse_exam_request(
            db, user, "Create an exam with 10 questions from DSA_Chapter4", llm=StubClient()
        )
    assert exam is None or own in exam.source_file_ids
    assert exam is None or all(f == own for f in exam.source_file_ids)


def test_drop_shared_deletes_only_files_with_no_owner(signed_in: TestClient) -> None:
    """`seed --drop-shared`: rows, chunks, search index and bytes go; own files stay."""
    shared = _file(None)
    with SessionLocal() as db:
        own = _file(db.scalar(select(UserRow.id)), name="OOP_Notes.md")
        shared_path = Path(db.get(StoredFileRow, shared).storage_path)
        assert delete_shared_files(db) == 1
    with SessionLocal() as db:
        assert db.get(StoredFileRow, shared) is None and db.get(StoredFileRow, own) is not None
        assert db.scalars(select(ChunkRow.file_id)).all() == [own]
        hits = db.execute(text("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH 'avl'")).all()
        assert len(hits) == 1
        assert delete_shared_files(db) == 0  # running it again changes nothing
    assert not shared_path.exists() and not shared_path.parent.exists()
