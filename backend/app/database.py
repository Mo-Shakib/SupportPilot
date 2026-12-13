from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from .config import Settings
from .models import Base


@lru_cache
def get_engine() -> Engine:
    return create_engine(Settings().database_url, pool_pre_ping=True)


def init_db() -> None:
    """Install pgvector and create missing tables in a single transaction."""
    with get_engine().begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(connection)
        # Existing Phase 9 databases contain only Ollama vectors.
        connection.execute(
            text(
                "ALTER TABLE kb_articles ADD COLUMN IF NOT EXISTS "
                "embedding_model VARCHAR NOT NULL DEFAULT 'nomic-embed-text'"
            )
        )


def get_db() -> Iterator[Session]:
    """Provide one session per request. Callers commit their own writes."""
    with Session(get_engine()) as session:
        yield session
