"""Progress and velocity (feature 49). Velocity = average completed study minutes per day over the last 7 days
(a partly-done task counts for half its minutes)."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.planning.progress import ProgressSnapshot
from app.models.planning.task import Task
from planner.risk import completion_rate

CHART_DAYS = 14
VELOCITY_DAYS = 7


def _tasks(db: Session, user_id: uuid.UUID, start: date, end: date) -> list[Task]:
    return list(db.scalars(select(Task).where(Task.user_id == user_id, Task.kind != "buffer", Task.day >= start, Task.day <= end)))


def day_numbers(tasks: list[Task], day: date) -> dict:
    mine = [t for t in tasks if t.day == day]
    return {
        "planned": len(mine),
        "completed": sum(1 for t in mine if t.status == "done"),
        "planned_minutes": sum(t.minutes for t in mine),
        "completed_minutes": int(sum(t.minutes * (1 if t.status == "done" else 0.5 if t.status == "partly" else 0) for t in mine)),
    }


def completion_rate_for(db: Session, user_id: uuid.UUID, today: date, days: int = CHART_DAYS) -> float | None:
    tasks = [t for t in _tasks(db, user_id, today - timedelta(days=days - 1), today) if t.day < today or t.status != "pending"]
    return completion_rate(len(tasks), sum(1 for t in tasks if t.status == "done"), sum(1 for t in tasks if t.status == "partly"))


def get_progress(db: Session, user_id: uuid.UUID, today: date) -> dict:
    start = today - timedelta(days=CHART_DAYS - 1)
    tasks = _tasks(db, user_id, start, today)
    snapshots = []
    for i in range(CHART_DAYS):
        d = start + timedelta(days=i)
        n = day_numbers(tasks, d)
        if n["planned"]:
            snapshots.append({"date": d.isoformat(), "planned": n["planned"], "completed": n["completed"]})
    vel_days = [start + timedelta(days=i) for i in range(CHART_DAYS - VELOCITY_DAYS, CHART_DAYS)]
    mins = sum(day_numbers(tasks, d)["completed_minutes"] for d in vel_days)
    velocity = round(mins / VELOCITY_DAYS) if any(t.day in vel_days for t in tasks) else None
    return {"completion_rate": completion_rate_for(db, user_id, today), "velocity": velocity, "snapshots": snapshots}


def write_snapshot(db: Session, user_id: uuid.UUID, day: date) -> None:
    """Stored by the daily job for the day that just ended."""
    n = day_numbers(_tasks(db, user_id, day, day), day)
    row = db.get(ProgressSnapshot, (user_id, day)) or ProgressSnapshot(user_id=user_id, day=day)
    row.planned, row.completed = n["planned"], n["completed"]
    row.planned_minutes, row.completed_minutes = n["planned_minutes"], n["completed_minutes"]
    db.add(row)
    db.commit()
