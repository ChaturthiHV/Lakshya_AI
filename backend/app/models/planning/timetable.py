import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.student.user import utcnow


class TimetableSlot(Base):
    __tablename__ = "timetable_slots"

    slot_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day_of_week: Mapped[int] = mapped_column(Integer, index=True)  # 0=Monday .. 6=Sunday
    start_hour: Mapped[int] = mapped_column(Integer)  # 0..23
    end_hour: Mapped[int] = mapped_column(Integer)  # 1..24
    title: Mapped[str] = mapped_column(String(200))
    subject_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    slot_type: Mapped[str] = mapped_column(String(30), default="class")  # class | lab | busy | custom
    room: Mapped[str | None] = mapped_column(String(60), nullable=True)
    specific_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
