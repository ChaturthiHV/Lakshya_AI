"""Automatic rescheduling (feature 20) and backlog redistribution (feature 22).

Steps for one student: mark overdue pending tasks as missed, rebuild the rest of the week, then place the
missed work into buffer time first and other free time second (planner/backlog.py). Work that does not fit
is reported in a reminder instead of being lost silently."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.planning.task import Task
from app.services.planning import reminder_service, roadmap_service
from planner import config as C
from planner.backlog import MissedWork, redistribute
from planner.models import SlackSlot
from planner.scheduler import monday_of


@dataclass
class RescheduleResult:
    marked_missed: int = 0
    moved_minutes: int = 0
    overflow_minutes: int = 0


def mark_overdue_missed(db: Session, user_id: uuid.UUID, today: date) -> int:
    rows = list(db.scalars(select(Task).where(Task.user_id == user_id, Task.status == "pending", Task.kind != "buffer", Task.day < today)))
    for t in rows:
        t.status = "missed"
    db.commit()
    return len(rows)


def _round15(m: float) -> int:
    return int(m // C.DAY_SLOT_MINUTES) * C.DAY_SLOT_MINUTES


def reschedule_user(db: Session, user_id: uuid.UUID, today: date) -> RescheduleResult:
    from app.services.student import public as student

    res = RescheduleResult()
    week_start = monday_of(today)
    res.marked_missed = mark_overdue_missed(db, user_id, today)

    todo = list(
        db.scalars(
            select(Task).where(
                Task.user_id == user_id, Task.kind != "buffer", Task.rescheduled.is_(False), Task.status.in_(("missed", "partly")),
                Task.day >= week_start, Task.day <= today,
            )
        )
    )
    roadmap_service.generate_week(db, user_id, week_start, today)
    if not todo:
        return res

    profile = student.get_profile(db, user_id)
    buffer_min, free_min = roadmap_service.slack_after(db, user_id, profile, week_start, today)
    missed = [
        MissedWork(
            title=t.title, kind=t.kind, minutes=t.minutes if t.status == "missed" else _round15(t.minutes / 2),
            subject_id=t.subject_id, subject_name=t.subject_name, skill_id=t.skill_id, link=t.link, priority=t.priority, carried_over=t.carried_over,
        )
        for t in todo
    ]
    out = redistribute(missed, [SlackSlot(d, m) for d, m in buffer_min.items()], [SlackSlot(d, m) for d, m in free_min.items()])

    for p in out.placed:
        db.add(
            Task(
                user_id=user_id, day=p.day, title=p.title, subject_id=p.subject_id, subject_name=p.subject_name, skill_id=p.skill_id,
                kind=p.kind, minutes=p.minutes, priority=p.priority, link=p.link, carried_over=p.carried_over,
                why={
                    "summary": "Moved here because it was missed or only partly done earlier.",
                    "parts": [{"label": "Moved from earlier", "value": f"{p.carried_over} time{'s' if p.carried_over != 1 else ''}"}],
                },
            )
        )
        res.moved_minutes += p.minutes
    # Take the used minutes out of each day's buffer block.
    for day, used in out.buffer_used.items():
        buf = db.scalar(select(Task).where(Task.user_id == user_id, Task.day == day, Task.kind == "buffer", Task.status == "pending"))
        if buf:
            buf.minutes -= used
            if buf.minutes <= 0:
                db.delete(buf)
    for t in todo:
        t.rescheduled = True
    db.commit()

    res.overflow_minutes = sum(o.minutes for o in out.overflow)
    if res.overflow_minutes:
        reminder_service.create(
            db, user_id,
            f"About {res.overflow_minutes} minutes of missed work did not fit in this week's free time. "
            "Consider minimum plan mode or adding study hours in your profile.",
            "backlog", f"overflow:{week_start.isoformat()}",
        )
    if out.flagged:
        names = ", ".join(sorted({m.title for m in out.flagged})[:3])
        reminder_service.create(db, user_id, f"These tasks were moved several times already: {names}. Pick a time you will really do them.", "backlog", f"flagged:{today.isoformat()}")
    return res
