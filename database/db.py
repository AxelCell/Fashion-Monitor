"""
Database engine factory and session management.
All modules use get_session() — never create engines directly.

Swap to PostgreSQL by changing DB_PATH to a postgresql:// URL in .env.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from config.settings import config
from database.models import Base

# ── Engine ────────────────────────────────────────────────────────────────────

def _build_url(db_path: Path) -> str:
    """Convert a Path to a SQLAlchemy URL. Supports postgresql:// strings too."""
    path_str = str(db_path)
    if path_str.startswith(("postgresql://", "sqlite://")):
        return path_str
    return f"sqlite:///{db_path.as_posix()}"


_engine = create_engine(
    _build_url(config.DB_PATH),
    echo=False,          # set True to log all SQL (useful during dev)
    future=True,
    connect_args={"check_same_thread": False},  # SQLite only, harmless on PG
)

# Enable WAL mode for SQLite — better concurrent read performance
@event.listens_for(_engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record):
    try:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    except Exception:
        pass  # Non-SQLite backends silently ignore this


_SessionFactory = sessionmaker(bind=_engine, expire_on_commit=False)


# ── Public API ────────────────────────────────────────────────────────────────

def init_db() -> None:
    """Create all tables from ORM models (idempotent — safe to call on every startup)."""
    Base.metadata.create_all(_engine)


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """Context manager that provides a scoped session with auto-commit/rollback."""
    session: Session = _SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_engine():
    return _engine
