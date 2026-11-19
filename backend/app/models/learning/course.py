from sqlalchemy import Float, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SourceMixin


class Course(Base, SourceMixin):
    """A curated course for a skill (features 77, 78)."""

    __tablename__ = "courses"

    course_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    skill_id: Mapped[str] = mapped_column(String(60), index=True)
    title: Mapped[str] = mapped_column(String(300))
    provider: Mapped[str] = mapped_column(String(160), default="")
    url: Mapped[str] = mapped_column(String(500))
    duration_hours: Mapped[float | None] = mapped_column(Float)
    cost: Mapped[str] = mapped_column(String(60), default="")
    level: Mapped[str] = mapped_column(String(20), default="beginner")
    language: Mapped[str] = mapped_column(String(40), default="")
