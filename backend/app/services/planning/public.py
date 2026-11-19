"""What other modules may use from planning. Import this file, never the models or other services."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contracts.planning_contract import RiskDTO, TaskDTO
from app.models.planning.roadmap import AssessmentRule, CalendarEvent
from app.models.planning.task import Task
from app.services.planning import progress_service, reminder_service, risk_service, roadmap_service


def get_tasks_for_day(db: Session, user_id: uuid.UUID, day: date) -> list[TaskDTO]:
    rows = db.scalars(select(Task).where(Task.user_id == user_id, Task.day == day).order_by(Task.kind == "buffer", Task.priority.desc(), Task.title))
    return [TaskDTO(str(t.task_id), t.day, t.title, t.subject_name, t.kind, t.minutes, t.status, t.link) for t in rows]


def get_risk(db: Session, user_id: uuid.UUID, today: date) -> RiskDTO:
    return risk_service.compute(db, user_id, today)


def get_completion_rate(db: Session, user_id: uuid.UUID, today: date) -> float | None:
    return progress_service.completion_rate_for(db, user_id, today)


def invalidate_future_plan(db: Session, user_id: uuid.UUID) -> None:
    roadmap_service.invalidate_future_plan(db, user_id)


def set_min_plan(db: Session, user_id: uuid.UUID, enabled: bool) -> None:
    roadmap_service.get_setting(db, user_id).min_plan = enabled
    db.commit()
    roadmap_service.invalidate_future_plan(db, user_id)


def get_recent_missed(db: Session, user_id: uuid.UUID, today: date, days: int = 3) -> list[dict]:
    rows = db.scalars(
        select(Task).where(Task.user_id == user_id, Task.status == "missed", Task.kind != "buffer", Task.day >= today - timedelta(days=days), Task.day <= today)
    )
    return [{"title": t.title, "minutes": t.minutes, "day": t.day.isoformat()} for t in rows]


def get_calendar_exam_date(db: Session, branch: str, semester: int, today: date) -> date | None:
    """Earliest official semester-exam start date for the branch and semester that is not in the past."""
    rows = db.scalars(
        select(CalendarEvent.start_date).where(
            CalendarEvent.semester == semester, CalendarEvent.event_type == "semester_exam",
            CalendarEvent.branch_code.in_([branch.upper(), "*"]), CalendarEvent.start_date >= today,
        ).order_by(CalendarEvent.start_date)
    )
    return next(iter(rows), None)


def get_max_marks(db: Session, scheme_year: int, component: str) -> int | None:
    return db.scalar(select(AssessmentRule.max_marks).where(AssessmentRule.scheme_year == scheme_year, AssessmentRule.component == component).limit(1))


def create_reminder(db: Session, user_id: uuid.UUID, message: str, kind: str, dedupe_key: str) -> bool:
    return reminder_service.create(db, user_id, message, kind, dedupe_key)
