"""Database engine, session and base class (SQLite or PostgreSQL via SQLAlchemy 2.0)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from src.core.config import get_settings


class Base(DeclarativeBase):
    pass


class UTCDateTime(TypeDecorator):
    """Stores aware datetimes as UTC; SQLite drops the timezone, so it is re-attached on read."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime given; use datetime.now(timezone.utc)")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None else None


def utcnow() -> datetime:
    """Current time, timezone-aware UTC."""
    return datetime.now(UTC)


_settings = get_settings()
_is_sqlite = _settings.DATABASE_URL.startswith("sqlite")

if _is_sqlite:
    Path(_settings.DATABASE_URL.removeprefix("sqlite:///")).parent.mkdir(
        parents=True, exist_ok=True
    )
    engine = create_engine(
        _settings.DATABASE_URL,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute(
            "PRAGMA busy_timeout=30000"
        )  # wait for another writer, not "database is locked"
        cursor.close()
else:
    engine = create_engine(
        _settings.DATABASE_URL,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables and search infrastructure if they do not exist."""
    from src.models import tables  # noqa: F401  (registers the models)

    Base.metadata.create_all(engine)

    if _is_sqlite:
        _add_missing_columns()
        ensure_chunk_autoincrement(engine)
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5("
                "text, content='chunks', content_rowid='id', "
                "tokenize='unicode61 remove_diacritics 2')"
            )
    else:
        _init_postgres_search()


def _init_postgres_search() -> None:
    """Create tsvector column, GIN index and maintenance trigger for Postgres FTS."""
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
        conn.execute(
            text(
                "DO $$ BEGIN "
                "ALTER TABLE chunks ADD COLUMN search_vector tsvector; "
                "EXCEPTION WHEN duplicate_column THEN NULL; "
                "END $$"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_chunks_search_vector "
                "ON chunks USING GIN (search_vector)"
            )
        )
        conn.execute(
            text(
                "CREATE OR REPLACE FUNCTION chunks_search_vector_update() RETURNS trigger AS $$ "
                "BEGIN "
                "NEW.search_vector := to_tsvector('simple', unaccent(coalesce(NEW.text, ''))); "
                "RETURN NEW; "
                "END $$ LANGUAGE plpgsql"
            )
        )
        conn.execute(text("DROP TRIGGER IF EXISTS chunks_search_vector_trigger ON chunks"))
        conn.execute(
            text(
                "CREATE TRIGGER chunks_search_vector_trigger "
                "BEFORE INSERT OR UPDATE OF text ON chunks "
                "FOR EACH ROW EXECUTE FUNCTION chunks_search_vector_update()"
            )
        )
        conn.execute(
            text(
                "UPDATE chunks SET search_vector = "
                "to_tsvector('simple', unaccent(coalesce(text, ''))) "
                "WHERE search_vector IS NULL"
            )
        )


# --- SQLite-only helpers (kept for local/test databases) ---


def _add_missing_columns() -> None:
    """Add columns that new schema versions introduced to an existing local database.

    create_all() only creates missing tables, so a teammate's old data/studymate.db would lack
    new columns. Only additive changes are handled; the new column gets its Python default.
    """
    from sqlalchemy import inspect

    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                continue
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing:
                    continue
                default = column.default.arg if column.default is not None else None
                literal = ""
                if isinstance(default, bool):
                    literal = f" DEFAULT {int(default)}"
                elif isinstance(default, int | float):
                    literal = f" DEFAULT {default}"
                elif isinstance(default, str):
                    literal = " DEFAULT '" + default.replace("'", "''") + "'"
                col_type = column.type.compile(dialect=engine.dialect)
                conn.exec_driver_sql(
                    f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {col_type}{literal}'
                )


def ensure_chunk_autoincrement(target=None) -> None:
    """Make `chunks` an AUTOINCREMENT table in a database created before it was one.

    SQLite gives a new row the highest id + 1, so the ids of deleted chunks came back for new
    files, and a question or an attempt's copy that still named a deleted chunk showed another
    file's passage. The table is rebuilt once with the same rows and ids: foreign keys are off
    meanwhile (questions keep their links) and the FTS index, keyed by chunk id, stays valid.
    """
    from sqlalchemy.schema import CreateIndex, CreateTable

    target = target or engine
    table = Base.metadata.tables["chunks"]
    raw = target.raw_connection()
    try:
        conn = raw.driver_connection
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='chunks'"
        ).fetchone()
        if row is None or "AUTOINCREMENT" in row[0].upper():
            return
        old_columns = [r[1] for r in conn.execute('PRAGMA table_info("chunks")')]
        columns = ", ".join(f'"{c.name}"' for c in table.columns if c.name in old_columns)
        isolation, conn.isolation_level = conn.isolation_level, None  # explicit BEGIN/COMMIT
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("PRAGMA legacy_alter_table=ON")  # do not repoint questions to chunks_old
        try:
            conn.execute("BEGIN")
            conn.execute('ALTER TABLE "chunks" RENAME TO "chunks_old"')
            for index in table.indexes:
                conn.execute(f'DROP INDEX IF EXISTS "{index.name}"')
            conn.execute(str(CreateTable(table).compile(dialect=target.dialect)))
            for index in table.indexes:
                conn.execute(str(CreateIndex(index).compile(dialect=target.dialect)))
            conn.execute(f'INSERT INTO "chunks" ({columns}) SELECT {columns} FROM "chunks_old"')
            conn.execute('DROP TABLE "chunks_old"')
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.execute("PRAGMA legacy_alter_table=OFF")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.isolation_level = isolation
    finally:
        raw.close()
