"""Plain data classes shared by the planner modules."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class WorkItem:
    """A chunk of work the scheduler may place: one subject or one skill."""

    item_id: str
    title: str
    kind: str  # academic | career
    minutes: int  # minutes still to schedule this week
    subject_id: str | None = None
    subject_name: str = ""
    skill_id: str | None = None
    exam_date: date | None = None  # final semester exam (nothing is planned for the subject after it)
    next_date: date | None = None  # nearest exam, internal test or assignment: drives urgency and the pre-exam shift
    difficulty: int | None = None  # 1..5 as the student rated it
    score_fraction: float | None = None  # 0..1, None when unknown
    credits: int | None = None
    gap_fraction: float | None = None  # career items: (target-current)/max level
    carried_over: int = 0
    link: dict | None = None
    priority: float = 0.0
    why_parts: list[tuple[str, str]] = field(default_factory=list)
    why_summary: str = ""


@dataclass
class PlannedTask:
    day: date
    title: str
    kind: str
    minutes: int
    item_id: str | None = None
    subject_id: str | None = None
    subject_name: str = ""
    skill_id: str | None = None
    priority: float = 0.0
    link: dict | None = None
    why_parts: list[tuple[str, str]] = field(default_factory=list)
    why_summary: str = ""
    carried_over: int = 0


@dataclass
class DayCapacity:
    day: date
    minutes: int  # total minutes the student can study that day


@dataclass
class SlackSlot:
    """Free minutes left on a day after planning (including buffer blocks)."""

    day: date
    minutes: int
