from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SourceMixin


class Skill(Base, SourceMixin):
    __tablename__ = "skills"

    skill_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(80), default="")


class SubjectSkill(Base, SourceMixin):
    """Which skills a VTU subject builds (feature 11)."""

    __tablename__ = "subject_skills"

    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.subject_id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.skill_id", ondelete="CASCADE"), primary_key=True)
