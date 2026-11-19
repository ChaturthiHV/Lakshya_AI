from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SourceMixin


class Project(Base, SourceMixin):
    __tablename__ = "projects"

    project_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    project_type: Mapped[str] = mapped_column(String(10))  # mini | major
    difficulty_level: Mapped[str] = mapped_column(String(20), default="beginner")
    min_semester: Mapped[int] = mapped_column(Integer, default=1)
    description: Mapped[str] = mapped_column(Text, default="")
    repo_url: Mapped[str] = mapped_column(String(500), default="")
    licence: Mapped[str] = mapped_column(String(80), default="")


class ProjectSkill(Base, SourceMixin):
    __tablename__ = "project_skills"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[str] = mapped_column(String(60), primary_key=True)
