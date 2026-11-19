from datetime import date

from sqlalchemy import Date, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SourceMixin


class Link(Base, SourceMixin):
    """A curated study link for a VTU subject (features 39, 41, 43)."""

    __tablename__ = "links"

    link_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    subject_code: Mapped[str] = mapped_column(String(20), index=True)
    module_no: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(500))
    link_type: Mapped[str] = mapped_column(String(30), default="")
    provider_or_channel: Mapped[str] = mapped_column(String(160), default="")
    level: Mapped[str] = mapped_column(String(20), default="beginner")
    language: Mapped[str] = mapped_column(String(40), default="")
    duration_min: Mapped[int | None] = mapped_column(Integer)


class VtuLink(Base, SourceMixin):
    """Official VTU pages (feature 40)."""

    __tablename__ = "vtu_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(500), unique=True)
    resource_type: Mapped[str] = mapped_column(String(60), default="")


class LinkCheckLog(Base):
    """Audit trail of link checks: when each URL was last opened and what came back."""

    __tablename__ = "link_check_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    url: Mapped[str] = mapped_column(String(500), index=True)
    checked_on: Mapped[date] = mapped_column(Date)
    status_code: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(300), default="")
