"""An old local database still marking file_id NOT NULL accepts v2 asset chunks after init."""

import sqlite3

from sqlalchemy import create_engine

from src.db import relax_not_null
from src.models import tables  # noqa: F401  (registers the models)

OLD_CHUNKS = """CREATE TABLE chunks (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    file_id INTEGER NOT NULL,
    page INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    flagged BOOLEAN NOT NULL,
    embedding JSON,
    kind VARCHAR(20) NOT NULL,
    line_start INTEGER,
    line_end INTEGER,
    "asset_id" INTEGER)"""


def test_relax_not_null_keeps_rows_and_allows_asset_chunks(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute(OLD_CHUNKS)
        conn.execute(
            "INSERT INTO chunks (id, file_id, page, chunk_index, text, flagged, kind) "
            "VALUES (7, 3, 1, 0, 'old text', 0, 'text')"
        )
    engine = create_engine(f"sqlite:///{path}")

    assert relax_not_null(engine) == ["chunks"]
    assert relax_not_null(engine) == []  # once only

    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT id, file_id, text FROM chunks").fetchall() == [
            (7, 3, "old text")
        ]
        conn.execute(
            "INSERT INTO chunks (file_id, asset_id, page, chunk_index, text, flagged, kind) "
            "VALUES (NULL, 1, 1, 0, 'asset text', 0, 'text')"
        )
        assert conn.execute("SELECT count(*) FROM chunks").fetchone() == (2,)
    engine.dispose()
