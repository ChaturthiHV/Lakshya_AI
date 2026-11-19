from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SourceMixin


class SkillPrerequisite(Base, SourceMixin):
    """Edge of the prerequisite graph: prerequisite_id must be learned before skill_id (feature 9)."""

    __tablename__ = "skill_prerequisites"

    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.skill_id", ondelete="CASCADE"), primary_key=True)
    prerequisite_id: Mapped[str] = mapped_column(ForeignKey("skills.skill_id", ondelete="CASCADE"), primary_key=True)
