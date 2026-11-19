import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.student.user import utcnow


class JDAnalysis(Base):
    """A job description reading. The raw text is not stored, only the skills the student confirmed."""

    __tablename__ = "jd_analyses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role_title: Mapped[str] = mapped_column(String(160), default="")
    skills: Mapped[list] = mapped_column(JSON, default=list)  # [{skill_id, name, score, importance}]
    saved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
