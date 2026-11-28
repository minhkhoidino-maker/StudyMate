# FROZEN (Agent 3, approved 2026-11-28): change only with the lead's OK.
"""Chunk ids are never given out twice, also in databases made before the fix (LIB-02, LIB-07,
EXM-10, EXM-21). A question or an attempt's copy of it that still names a deleted chunk must get
404 "source no longer available", never another file's passage."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from src.db import Base
from src.models.tables import ChunkRow, ExamRow, QuestionRow, StoredFileRow, UserRow

API = "/api/v1"


def _upload(client: TestClient, name: str) -> int:
    body = f"{name}: recursion needs a base case and a smaller problem. ".encode() * 30
    res = client.post(f"{API}/files", files={"file": (name, body, "text/plain")})
    assert res.status_code == 202
    return res.json()["id"]


def _chunk_ids(file_id: int) -> list[int]:
    from src.db import SessionLocal

    with SessionLocal() as db:
        return list(db.scalars(select(ChunkRow.id).where(ChunkRow.file_id == file_id)))


@pytest.mark.xfail(strict=True, reason="chunk ids reused after delete (integration finding)")
def test_chunk_ids_of_a_deleted_file_are_never_reused(signed_in: TestClient):
    """Delete the file with the highest chunk ids, upload another: all new ids are higher."""
    first = _upload(signed_in, "a.txt")
    old = _chunk_ids(first)
    assert signed_in.delete(f"{API}/files/{first}").status_code == 204
    new = _chunk_ids(_upload(signed_in, "b.txt"))
    assert old and new and min(new) > max(old)


def _old_style_database(path: Path):
    """A database whose chunks table was made before AUTOINCREMENT (no sqlite_sequence entry)."""
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        ddl = conn.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='chunks'"
        ).scalar()
        conn.exec_driver_sql("DROP TABLE chunks")
        conn.exec_driver_sql(ddl.replace(" AUTOINCREMENT", ""))
        conn.exec_driver_sql("CREATE INDEX ix_chunks_file_id ON chunks (file_id)")
    with Session(engine) as db:
        user = UserRow(name="An", email="an@example.com", password_hash="x")
        db.add(user)
        db.flush()
        file = StoredFileRow(
            user_id=user.id, name="a.txt", file_type="txt", size_bytes=1, storage_path="a.txt"
        )
        db.add(file)
        db.flush()
        db.add_all(ChunkRow(file_id=file.id, page=1, chunk_index=i, text=f"t{i}") for i in range(3))
        exam = ExamRow(user_id=user.id, title="Rec")
        db.add(exam)
        db.flush()
        db.add(
            QuestionRow(
                exam_id=exam.id,
                position=0,
                type="true_false",
                text="Recursion needs a base case.",
                correct_answer="true",
                explanation="",
                source_chunk_id=3,
            )
        )
        db.commit()
    return engine


@pytest.mark.xfail(strict=True, reason="chunk ids reused after delete (integration finding)")
def test_an_old_database_is_upgraded_in_place(tmp_path: Path):
    """The upgrade keeps every chunk and every question link, and later ids keep growing."""
    from src.db import ensure_chunk_autoincrement

    engine = _old_style_database(tmp_path / "old.db")
    ensure_chunk_autoincrement(engine)
    ensure_chunk_autoincrement(engine)  # running it again changes nothing
    with engine.begin() as conn:
        ddl = conn.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='chunks'"
        ).scalar()
        assert "AUTOINCREMENT" in ddl
        assert conn.execute(text("SELECT id FROM chunks ORDER BY id")).scalars().all() == [1, 2, 3]
        assert conn.execute(text("SELECT source_chunk_id FROM questions")).scalar() == 3
        conn.execute(text("DELETE FROM chunks WHERE id = 3"))
        conn.execute(
            text(
                "INSERT INTO chunks (file_id, page, chunk_index, text, flagged, kind) "
                "VALUES (1, 1, 9, 'new', 0, 'text')"
            )
        )
        assert conn.execute(text("SELECT max(id) FROM chunks")).scalar() == 4
