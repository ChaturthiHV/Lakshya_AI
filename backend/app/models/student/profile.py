import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.student.user import utcnow


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    branch: Mapped[str | None] = mapped_column(String(20))
    semester: Mapped[int | None] = mapped_column(Integer)
    interests: Mapped[list] = mapped_column(JSON, default=list)
    weekly_hours: Mapped[float | None] = mapped_column(Float)
    career_goal_id: Mapped[str | None] = mapped_column(String(60))  # the primary goal (first of career_goal_ids); the planner uses this one
    career_goal_ids: Mapped[list] = mapped_column(JSON, default=list)  # up to 3, in the student's order of preference
    skill_ids: Mapped[list] = mapped_column(JSON, default=list)  # skills the student says they already have
    pseudonym_id: Mapped[str] = mapped_column(String(24), unique=True)  # the only id Gemini ever sees
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SkillLevel(Base):
    """Current competency level (0-4) per skill. skill_id has no foreign key: skills belong to academics."""

    __tablename__ = "skill_levels"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    level: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
