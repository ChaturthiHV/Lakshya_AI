import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SourceMixin
from app.models.student.user import utcnow


class RoadmapSetting(Base):
    """Per-student planner switches. min_plan is feature 23."""

    __tablename__ = "roadmap_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    min_plan: Mapped[bool] = mapped_column(Boolean, default=False)
    last_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_job_date: Mapped[date | None] = mapped_column(Date)  # last day the daily job processed this student


class CalendarEvent(Base, SourceMixin):
    """Official exam and internals windows (data/calendar/exam_calendar.csv)."""

    __tablename__ = "calendar_events"

    event_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    branch_code: Mapped[str] = mapped_column(String(20), default="*")
    semester: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(30))  # internal | assignment | semester_exam
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(300), default="")


class AssessmentRule(Base, SourceMixin):
    """Maximum marks per assessment component, so a raw score can be turned into a fraction."""

    __tablename__ = "assessment_rules"

    rule_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    scheme_year: Mapped[int] = mapped_column(Integer)
    component: Mapped[str] = mapped_column(String(30))  # internal | assignment | semester_exam
    max_marks: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(300), default="")
