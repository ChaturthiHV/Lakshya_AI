"""In-app reminders (feature 54). One reminder per dedupe key per student, so the daily job can run twice safely."""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.planning.reminder import Reminder


def create(db: Session, user_id: uuid.UUID, message: str, kind: str, dedupe_key: str) -> bool:
    """True when a new reminder was stored, False when the same key already exists."""
    exists = db.scalar(select(Reminder.id).where(Reminder.user_id == user_id, Reminder.dedupe_key == dedupe_key))
    if exists:
        return False
    db.add(Reminder(user_id=user_id, message=message, kind=kind, dedupe_key=dedupe_key))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    return True


def list_for(db: Session, user_id: uuid.UUID, limit: int = 50) -> list[dict]:
    rows = db.scalars(select(Reminder).where(Reminder.user_id == user_id).order_by(Reminder.created_at.desc()).limit(limit))
    return [{"id": r.id, "message": r.message, "created_at": r.created_at.isoformat(), "read": r.read} for r in rows]


def mark_read(db: Session, user_id: uuid.UUID, reminder_id: uuid.UUID) -> bool:
    r = db.get(Reminder, reminder_id)
    if r is None or r.user_id != user_id:
        return False
    r.read = True
    db.commit()
    return True


def mark_all_read(db: Session, user_id: uuid.UUID) -> None:
    db.execute(update(Reminder).where(Reminder.user_id == user_id, Reminder.read.is_(False)).values(read=True))
    db.commit()


def generate_for_user(db: Session, user_id: uuid.UUID, today: date) -> int:
    """Builds today's reminders from real data. Returns how many new ones were stored."""
    from app.services.academics import public as academics
    from app.services.planning import risk_service
    from app.services.planning import public as planning

    made = 0
    week = today.isocalendar()
    for a in academics.get_attendance_alerts(db, user_id):
        msg = (
            f"Attendance in {a['subject_name']} is {a['percentage']}%, below {int(a['threshold'])}%. "
            f"Attend the next {a['classes_needed']} class{'es' if a['classes_needed'] != 1 else ''} to get back to {int(a['threshold'])}%."
        )
        made += create(db, user_id, msg, "attendance", f"attendance:{a['subject_id']}:{week.year}-{week.week}")

    for s in academics.get_subjects(db, user_id):
        for label, d in (("exam", s.exam_date), ("internal test", s.internal_date), ("assignment", s.assignment_date)):
            if d and 0 <= (d - today).days <= 7:
                days = (d - today).days
                when = "today" if days == 0 else f"in {days} day{'s' if days != 1 else ''}"
                made += create(db, user_id, f"{s.name}: {label} {when} ({d.isoformat()}).", "exam", f"date:{s.subject_id}:{label}:{d.isoformat()}")

    risk = risk_service.compute(db, user_id, today)
    if risk.status != "On Track":
        made += create(db, user_id, f"Your plan is {risk.status.lower()}. " + " ".join(risk.reasons[:2]), "risk", f"risk:{today.isoformat()}")

    tasks = [t for t in planning.get_tasks_for_day(db, user_id, today) if t.kind != "buffer" and t.status == "pending"]
    if tasks:
        made += create(db, user_id, f"Today you have {len(tasks)} task{'s' if len(tasks) != 1 else ''} planned, about {sum(t.minutes for t in tasks)} minutes.", "plan", f"plan:{today.isoformat()}")
    return made
