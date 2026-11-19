import uuid
from datetime import date

from sqlalchemy import Date, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SourceMixin


class Subject(Base, SourceMixin):
    __tablename__ = "subjects"

    subject_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    code: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str] = mapped_column(String(200))
    credits: Mapped[int] = mapped_column(Integer, default=0)
    type: Mapped[str] = mapped_column(String(30), default="theory")
    scheme_year: Mapped[int] = mapped_column(Integer)
    branch_code: Mapped[str] = mapped_column(String(20), index=True)
    branch_name: Mapped[str] = mapped_column(String(120), default="")
    semester: Mapped[int] = mapped_column(Integer, index=True)


class SubjectModule(Base, SourceMixin):
    __tablename__ = "subject_modules"

    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.subject_id", ondelete="CASCADE"), primary_key=True)
    module_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(300))


class SubjectInput(Base):
    """Student inputs per subject (feature 27)."""

    __tablename__ = "subject_inputs"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.subject_id", ondelete="CASCADE"), primary_key=True)
    difficulty: Mapped[int | None] = mapped_column(Integer)  # 1 easy .. 5 hard, as the student feels it
    internal_score: Mapped[float | None] = mapped_column(Float)
    assignment_score: Mapped[float | None] = mapped_column(Float)
    exam_date: Mapped[date | None] = mapped_column(Date)
    internal_date: Mapped[date | None] = mapped_column(Date)
    assignment_date: Mapped[date | None] = mapped_column(Date)
