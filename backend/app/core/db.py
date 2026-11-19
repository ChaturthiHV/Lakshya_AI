"""Database engine and session. Works with Neon (pooled URL) and SQLite for local tests."""
from collections.abc import Iterator
from datetime import date

from sqlalchemy import Date, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings


class Base(DeclarativeBase):
    pass


class SourceMixin:
    """Every curated row carries where it came from and when it was checked (plan rule: no made-up data)."""

    source_url: Mapped[str] = mapped_column(String(500), default="")
    source_name: Mapped[str] = mapped_column(String(200), default="")
    date_checked: Mapped[date | None] = mapped_column(Date, nullable=True)


def make_engine(url: str):
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool  # one shared in-memory database for tests
        return create_engine(url, **kwargs)
    # Neon's pooled endpoint (PgBouncer) does not support server-side prepared statements.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={"prepare_threshold": None},
    )


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
