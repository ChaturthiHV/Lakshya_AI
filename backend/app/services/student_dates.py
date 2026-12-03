"""Academic dates come only from the student's own uploaded/added calendar, never from an admin-typed exam date."""
from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from ..models import CalendarEvent

EXAM_TYPES = {"theory exam", "practical exam", "lab exam"}
CIE_TYPES = {"internal test"}
DEADLINE_TYPES = {"submission", "project review"}
RELEVANT_TYPES = EXAM_TYPES | CIE_TYPES | DEADLINE_TYPES


def student_academic_events(db: Session, user_id: int) -> list[dict[str, Any]]:
    """Exams, CIEs, submissions and reviews from this student's own calendar."""
    rows = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.scope == "student",
            CalendarEvent.user_id == user_id,
            CalendarEvent.is_deleted == False,  # noqa: E712
            CalendarEvent.event_type.in_(RELEVANT_TYPES),
        )
        .all()
    )
    return [
        {
            "id": r.id,
            "title": r.title,
            "event_type": r.event_type,
            "date": r.start_date,
            "subject_code": r.subject_code,
        }
        for r in rows
    ]


def days_between(d: str | None, today: date) -> int | None:
    try:
        return (date.fromisoformat(str(d)[:10]) - today).days if d else None
    except ValueError:
        return None


def upcoming(events: list[dict[str, Any]], today: date, types: set[str] | None = None) -> list[dict[str, Any]]:
    out = []
    for e in events:
        if types is not None and e["event_type"] not in types:
            continue
        dl = days_between(e["date"], today)
        if dl is not None and dl >= 0:
            out.append({**e, "days_left": dl})
    out.sort(key=lambda x: x["days_left"])
    return out


def next_date_for_subject(events: list[dict[str, Any]], code: str, today: date) -> str | None:
    """Earliest upcoming exam/CIE/submission date tied to a subject code."""
    mine = [e for e in events if (e.get("subject_code") or "").strip().upper() == (code or "").strip().upper()]
    up = upcoming(mine, today)
    return up[0]["date"] if up else None
