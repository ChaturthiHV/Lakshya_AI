"""Risk status (feature 50): gathers inputs from the database, then asks planner/risk.py."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contracts.planning_contract import RiskDTO
from app.models.planning.task import Task
from planner import config as C
from planner import risk as planner_risk

WINDOW_DAYS = 7


def _window_tasks(db: Session, user_id: uuid.UUID, start: date, end: date) -> list[Task]:
    return list(db.scalars(select(Task).where(Task.user_id == user_id, Task.kind != "buffer", Task.day >= start, Task.day <= end)))


def _due(t: Task, today: date) -> bool:
    """A task counts as due once its day has passed, or earlier if the student already checked in."""
    return t.day < today or t.status != "pending"


def missed_streak(tasks: list[Task], today: date) -> int:
    by_day: dict[date, bool] = {}
    for t in tasks:
        if t.day < today:
            by_day[t.day] = by_day.get(t.day, False) or t.status in ("missed", "pending")
    streak, d = 0, today - timedelta(days=1)
    while d in by_day and by_day[d]:
        streak += 1
        d -= timedelta(days=1)
    return streak


def compute(db: Session, user_id: uuid.UUID, today: date) -> RiskDTO:
    from app.services.academics import public as academics

    tasks = _window_tasks(db, user_id, today - timedelta(days=WINDOW_DAYS - 1), today)
    due = [t for t in tasks if _due(t, today)]
    subjects = academics.get_subjects(db, user_id)

    nearest = None
    near_subjects: set[str] = set()
    for s in subjects:
        if s.exam_date and 0 <= (s.exam_date - today).days <= C.RISK_EXAM_DAYS:
            days = (s.exam_date - today).days
            nearest = days if nearest is None else min(nearest, days)
            near_subjects.add(s.subject_id)
    prep = None
    if near_subjects:
        recent = _window_tasks(db, user_id, today - timedelta(days=13), today)
        mine = [t for t in recent if t.subject_id in near_subjects and _due(t, today)]
        planned = sum(t.minutes for t in mine)
        if planned > 0:
            prep = sum(t.minutes * (1 if t.status == "done" else 0.5 if t.status == "partly" else 0) for t in mine) / planned

    result = planner_risk.assess(
        planner_risk.RiskInputs(
            planned_tasks=len(due),
            completed_tasks=sum(1 for t in due if t.status == "done"),
            partly_tasks=sum(1 for t in due if t.status == "partly"),
            missed_streak_days=missed_streak(tasks, today),
            attendance_alerts=len(academics.get_attendance_alerts(db, user_id)),
            days_to_nearest_exam=nearest,
            exam_prep_fraction=prep,
        )
    )
    return RiskDTO(result.status, result.reasons)
