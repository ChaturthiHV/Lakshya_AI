"""Calendar decision service:
Generates the 24-hour timeline (0 to 24 hrs with 1-hour intervals: 0, 1, 2, ... 23),
integrates college timetable and academic calendar dates,
and dynamically decides optimal learning slots based on student availability.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any

from calendar import monthrange

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import today_local
from app.models.planning.roadmap import CalendarEvent
from app.models.planning.task import Task
from app.models.planning.timetable import TimetableSlot


HOURS_IN_DAY = 24


def _upload_branch(user_id: uuid.UUID) -> str:
    """branch_code for events a student uploaded. Never "*" and never a real branch, so one student's
    upload cannot leak into other students' timelines or into the official exam dates in planning/public.py."""
    return f"u:{user_id.hex[:16]}"  # 18 chars, column is String(20)
SLEEP_HOURS = set(range(0, 6)) | {23}  # 11 PM to 6 AM designated as rest/sleep


def _event_payload(e: CalendarEvent) -> dict[str, Any]:
    return {
        "event_id": e.event_id,
        "title": e.description or e.event_type,
        "type": e.event_type,
        "start_date": e.start_date.isoformat(),
        "end_date": e.end_date.isoformat() if e.end_date else None,
    }


def get_24hour_day_schedule(db: Session, user_id: uuid.UUID, target_date: date | None = None) -> dict[str, Any]:
    """Builds a full 24-hour breakdown (0 to 24 with 1-hr step) for the specified date."""
    target_date = target_date or today_local()
    day_of_week = target_date.weekday()  # 0=Monday .. 6=Sunday

    # 1. Fetch recurring timetable slots for this day of week
    q_tt = select(TimetableSlot).where(
        TimetableSlot.user_id == user_id,
        TimetableSlot.day_of_week == day_of_week,
        TimetableSlot.specific_date.is_(None),
    )
    recurring_slots = list(db.scalars(q_tt).all())

    # 2. Fetch date-specific slots (e.g. custom busy blocks or overrides)
    q_spec = select(TimetableSlot).where(
        TimetableSlot.user_id == user_id,
        TimetableSlot.specific_date == target_date,
    )
    specific_slots = list(db.scalars(q_spec).all())

    # 3. Fetch academic calendar events for this date (internals, semester exams, deadlines)
    q_events = select(CalendarEvent).where(
        CalendarEvent.branch_code.in_(["*", _upload_branch(user_id)]),  # official events + this student's own upload
        CalendarEvent.start_date <= target_date,
        or_(
            (CalendarEvent.end_date.is_(None) & (CalendarEvent.start_date == target_date)),
            CalendarEvent.end_date >= target_date,
        ),
    )
    academic_events = list(db.scalars(q_events).all())

    # 4. Fetch student's planned learning tasks for this day
    q_tasks = select(Task).where(
        Task.user_id == user_id,
        Task.day == target_date,
    ).order_by(Task.priority.desc(), Task.created_at.asc())
    tasks = list(db.scalars(q_tasks).all())

    # Build the 24-hour grid: hour 0, 1, 2, ..., 23
    # Each slot represents [hour:00 to (hour+1):00]
    grid: list[dict[str, Any]] = []
    occupied_hours: set[int] = set()

    for h in range(HOURS_IN_DAY):
        label = f"{h:02d}:00 - {(h + 1):02d}:00"
        hour_tag = str(h)

        # Check for specific date override first
        override = next((s for s in specific_slots if s.start_hour <= h < s.end_hour), None)
        if override:
            occupied_hours.add(h)
            grid.append({
                "hour": h,
                "hour_tag": hour_tag,
                "label": label,
                "type": override.slot_type,  # "busy", "custom", "class"
                "title": override.title,
                "subject_code": override.subject_code,
                "room": override.room,
                "slot_id": str(override.slot_id),
                "can_clear": True,
            })
            continue

        # Check for regular college class/lab from timetable
        tt_slot = next((s for s in recurring_slots if s.start_hour <= h < s.end_hour), None)
        if tt_slot:
            occupied_hours.add(h)
            grid.append({
                "hour": h,
                "hour_tag": hour_tag,
                "label": label,
                "type": tt_slot.slot_type,  # "class", "lab"
                "title": tt_slot.title,
                "subject_code": tt_slot.subject_code,
                "room": tt_slot.room,
                "slot_id": str(tt_slot.slot_id),
                "can_clear": False,
            })
            continue

        # Otherwise initialize as free or sleep
        if h in SLEEP_HOURS:
            grid.append({
                "hour": h,
                "hour_tag": hour_tag,
                "label": label,
                "type": "sleep",
                "title": "Sleep / Rest & Recovery",
                "can_clear": False,
            })
        else:
            grid.append({
                "hour": h,
                "hour_tag": hour_tag,
                "label": label,
                "type": "free",
                "title": "Free / Available Learning Window",
                "can_clear": False,
            })

    # 5. Intelligent Learning Allocation:
    # Place student learning tasks into optimal free slots (evening 17:00-22:00, morning 06:00-08:00)
    preferred_learning_hours = [17, 18, 19, 20, 21, 6, 7, 8, 16, 22]
    free_hours = [h for h in preferred_learning_hours if grid[h]["type"] == "free"]
    # Add any remaining free hours
    free_hours += [h for h in range(HOURS_IN_DAY) if grid[h]["type"] == "free" and h not in free_hours]

    for t in tasks:
        assigned_hour = t.start_hour
        # If task has a valid assigned hour that is not occupied by college/override, place it there
        if assigned_hour is not None and 0 <= assigned_hour < 24 and grid[assigned_hour]["type"] in ("free", "sleep"):
            slot_h = assigned_hour
        elif free_hours:
            slot_h = free_hours.pop(0)
            t.start_hour = slot_h
            t.end_hour = slot_h + 1
        else:
            continue

        grid[slot_h] = {
            "hour": slot_h,
            "hour_tag": str(slot_h),
            "label": f"{slot_h:02d}:00 - {(slot_h + 1):02d}:00",
            "type": "learning",
            "title": t.title,
            "subject_name": t.subject_name,
            "kind": t.kind,
            "minutes": t.minutes,
            "status": t.status,
            "task_id": str(t.task_id),
            "link": t.link,
            "can_clear": False,
        }

    # Commit any newly auto-assigned task hour coordinates
    db.commit()

    # Calculate summary metrics for the day
    stats = {
        "college_hours": sum(1 for g in grid if g["type"] in ("class", "lab")),
        "learning_hours": sum(1 for g in grid if g["type"] == "learning"),
        "free_hours": sum(1 for g in grid if g["type"] == "free"),
        "busy_hours": sum(1 for g in grid if g["type"] == "busy"),
        "sleep_hours": sum(1 for g in grid if g["type"] == "sleep"),
    }

    calendar_notes = [_event_payload(e) for e in academic_events]

    return {
        "date": target_date.isoformat(),
        "day_of_week": day_of_week,
        "day_name": target_date.strftime("%A"),
        "stats": stats,
        "academic_events": calendar_notes,
        "timeline_24h": grid,
    }


def get_month_overview(db: Session, user_id: uuid.UUID, year: int, month: int) -> dict[str, Any]:
    """Month grid data: for every date, the academic events falling on it plus a summary of the day's
    college periods, busy hours and planned learning tasks. Date ranges (exam windows) are expanded
    to each day they cover."""
    first = date(year, month, 1)
    last = date(year, month, monthrange(year, month)[1])

    events = list(
        db.scalars(
            select(CalendarEvent)
            .where(
                CalendarEvent.branch_code.in_(["*", _upload_branch(user_id)]),
                CalendarEvent.start_date <= last,
                func.coalesce(CalendarEvent.end_date, CalendarEvent.start_date) >= first,
            )
            .order_by(CalendarEvent.start_date)
        ).all()
    )
    recurring = list(
        db.scalars(
            select(TimetableSlot).where(TimetableSlot.user_id == user_id, TimetableSlot.specific_date.is_(None))
        ).all()
    )
    specific = list(
        db.scalars(
            select(TimetableSlot).where(
                TimetableSlot.user_id == user_id,
                TimetableSlot.specific_date >= first,
                TimetableSlot.specific_date <= last,
            )
        ).all()
    )
    tasks = list(
        db.scalars(select(Task).where(Task.user_id == user_id, Task.day >= first, Task.day <= last)).all()
    )

    days: dict[str, dict[str, Any]] = {}
    for n in range(monthrange(year, month)[1]):
        d = first + timedelta(days=n)
        todays = [s for s in recurring if s.day_of_week == d.weekday()]
        days[d.isoformat()] = {
            "events": [
                _event_payload(e) for e in events if e.start_date <= d <= (e.end_date or e.start_date)
            ],
            "class_periods": len(todays),
            "class_hours": sum(s.end_hour - s.start_hour for s in todays),
            "busy_hours": sum(s.end_hour - s.start_hour for s in specific if s.specific_date == d),
            "learning_tasks": sum(1 for t in tasks if t.day == d),
            "learning_done": sum(1 for t in tasks if t.day == d and t.status == "done"),
        }

    weekly = [
        {
            "day_of_week": s.day_of_week,
            "start_hour": s.start_hour,
            "end_hour": s.end_hour,
            "title": s.title,
            "subject_code": s.subject_code,
            "slot_type": s.slot_type,
            "room": s.room,
        }
        for s in sorted(recurring, key=lambda x: (x.day_of_week, x.start_hour))
    ]
    return {
        "year": year,
        "month": month,
        "has_timetable": bool(recurring),
        "days": days,
        "weekly_timetable": weekly,
    }


def mark_slot_busy(db: Session, user_id: uuid.UUID, target_date: date, hour: int, reason: str = "") -> dict[str, Any]:
    """Marks a specific hour as 'busy with other work'. If a task was scheduled there, dynamically moves it."""
    # Check if a learning task is currently scheduled at that hour
    q = select(Task).where(Task.user_id == user_id, Task.day == target_date, Task.start_hour == hour)
    task = db.scalars(q).first()

    if task:
        # Relocate the displaced task to the next day or later hour
        task.start_hour = None
        task.end_hour = None

    # Add specific busy override
    slot = TimetableSlot(
        user_id=user_id,
        day_of_week=target_date.weekday(),
        start_hour=hour,
        end_hour=hour + 1,
        title=reason.strip() or "Busy with other work",
        slot_type="busy",
        specific_date=target_date,
    )
    db.add(slot)
    db.commit()

    return get_24hour_day_schedule(db, user_id, target_date)


def clear_busy_slot(db: Session, user_id: uuid.UUID, slot_id: uuid.UUID) -> None:
    """Removes a custom busy override or custom slot."""
    stmt = delete(TimetableSlot).where(TimetableSlot.slot_id == slot_id, TimetableSlot.user_id == user_id)
    db.execute(stmt)
    db.commit()


def move_task_hour(db: Session, user_id: uuid.UUID, task_id: uuid.UUID, target_date: date, new_hour: int) -> dict[str, Any]:
    """Moves a learning task to another date and hour chosen by the student."""
    task = db.get(Task, task_id)
    if task and task.user_id == user_id:
        task.day = target_date
        task.start_hour = max(0, min(23, new_hour))
        task.end_hour = task.start_hour + 1
        db.commit()
    return get_24hour_day_schedule(db, user_id, target_date)


def save_extracted_timetable(db: Session, user_id: uuid.UUID, data: dict[str, Any]) -> int:
    """Stores extracted weekly timetable slots and academic calendar entries.

    Each half is replaced only when the upload actually contained it, so uploading just an academic
    calendar keeps the saved timetable (and the other way round). Re-uploading never duplicates rows."""
    timetable = data.get("timetable") or []
    events_in = data.get("calendar_events") or []

    if timetable:
        db.execute(
            delete(TimetableSlot).where(
                TimetableSlot.user_id == user_id,
                TimetableSlot.specific_date.is_(None),
            )
        )

    created_count = 0
    for item in timetable:
        try:
            day = int(item["day_of_week"])
            start = int(item["start_hour"])
            end = int(item["end_hour"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (0 <= day <= 6 and 0 <= start <= 23 and start < end <= 24):
            continue  # a bad row from the image reader must not break the whole upload
        db.add(
            TimetableSlot(
                user_id=user_id,
                day_of_week=day,
                start_hour=start,
                end_hour=end,
                title=str(item.get("title") or "Class")[:200],
                subject_code=item.get("subject_code"),
                slot_type=item.get("slot_type", "class"),
                room=item.get("room"),
                specific_date=None,
            )
        )
        created_count += 1

    if events_in:
        # Same for this student's previously uploaded academic events
        db.execute(delete(CalendarEvent).where(CalendarEvent.branch_code == _upload_branch(user_id)))
        for n, evt in enumerate(events_in):
            try:
                d = date.fromisoformat(str(evt["date"])[:10])
                end_d = date.fromisoformat(str(evt["end_date"])[:10]) if evt.get("end_date") else None
                if end_d is not None and end_d <= d:
                    end_d = None
                db.merge(
                    CalendarEvent(
                        event_id=f"evt_{user_id.hex[:16]}_{d.isoformat()}_{n}",  # n keeps two events on one day apart
                        branch_code=_upload_branch(user_id),
                        semester=1,
                        event_type=str(evt.get("event_type") or "event")[:30],
                        start_date=d,
                        end_date=end_d,
                        description=str(evt.get("title") or "Academic Event")[:300],
                        source_url="timetable_upload",
                        source_name="Student Timetable Upload",
                        date_checked=today_local(),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue

    db.commit()
    return created_count
