"""Alembic environment configuration.

Reads DATABASE_URL from src.core.config so migrations target whatever database .env points to.
"""

import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import create_engine

from alembic import context

# Ensure the project root is on sys.path so "from src..." imports work.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.config import get_settings  # noqa: E402
from src.db import Base  # noqa: E402
from src.models import tables  # noqa: E402, F401  (registers all table models)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_url() -> str:
    return get_settings().DATABASE_URL


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL without connecting)."""
    context.configure(
        url=_get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations with an active database connection."""
    url = _get_url()
    if url.startswith("sqlite"):
        connectable = create_engine(url, connect_args={"check_same_thread": False})
    else:
        pg_args = {"prepare_threshold": None} if "pooler.supabase.com" in url else {}
        connectable = create_engine(url, connect_args=pg_args)

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
