"""SQLAlchemy engine and session management (Neon PostgreSQL pooled + SQLite dev fallback)."""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


def _build_engine():
    url = get_settings().effective_database_url
    kwargs = {"pool_pre_ping": True, "pool_recycle": 280}  # Neon closes idle connections; recycle before that
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 10
    eng = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        # SQLite ignores foreign keys by default; without this, deleting a user would leave their data orphaned.
        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _rec):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return eng


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
