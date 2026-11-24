import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.student.user import utcnow


class Task(Base):
    __tablename__ = "tasks"

    task_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    title: Mapped[str] = mapped_column(String(300))
    subject_id: Mapped[str | None] = mapped_column(String(60))
    subject_name: Mapped[str] = mapped_column(String(200), default="")
    skill_id: Mapped[str | None] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(10))  # academic | career | buffer
    minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)  # pending|done|partly|missed
    priority: Mapped[float] = mapped_column(Float, default=0.0)
    link: Mapped[dict | None] = mapped_column(JSON)  # {title, url, duration_min} from learning, or null
    why: Mapped[dict | None] = mapped_column(JSON)  # {summary, parts:[{label, value}]} for feature 51
    carried_over: Mapped[int] = mapped_column(Integer, default=0)  # times this work was rescheduled
    rescheduled: Mapped[bool] = mapped_column(Boolean, default=False)  # a missed/partly task whose work was already moved
    start_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0..23 allocated timeline hour
    end_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)    # 1..24 allocated timeline hour
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
