"""Shapes academics hands to other modules (planning, learning, student)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class SubjectDTO:
    subject_id: str
    code: str
    name: str
    credits: int
    type: str
    scheme_year: int
    difficulty: int | None = None
    internal_score: float | None = None
    assignment_score: float | None = None
    exam_date: date | None = None
    internal_date: date | None = None
    assignment_date: date | None = None
    skill_ids: list[str] = field(default_factory=list)


@dataclass
class AttendanceDTO:
    subject_id: str
    subject_code: str
    subject_name: str
    held: int
    attended: int
    percentage: float | None
    threshold: float
    alert: bool
    classes_needed: int


@dataclass
class GapItemDTO:
    skill_id: str
    name: str
    current_level: int
    target_level: int
    status: str  # missing | weak | ok
    high_priority: bool
    blocked_by: list[str] = field(default_factory=list)  # skill names that must be learned first
    blocked: bool = False


@dataclass
class GoalSkillDTO:
    skill_id: str
    name: str
    target_level: int
    importance: str  # must_have | good_to_have
