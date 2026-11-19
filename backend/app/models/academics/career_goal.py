from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SourceMixin


class CareerGoal(Base, SourceMixin):
    __tablename__ = "career_goals"

    goal_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    branches: Mapped[str] = mapped_column(String(300), default="*")  # pipe-separated branch codes, or *


class CareerGoalSkill(Base, SourceMixin):
    __tablename__ = "career_goal_skills"

    goal_id: Mapped[str] = mapped_column(ForeignKey("career_goals.goal_id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.skill_id", ondelete="CASCADE"), primary_key=True)
    target_level: Mapped[int] = mapped_column(Integer, default=3)  # 0-4
    importance: Mapped[str] = mapped_column(String(16), default="must_have")  # must_have | good_to_have
