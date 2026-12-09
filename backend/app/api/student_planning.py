"""Student Planning, Calendar, 7-Layer Daily Timetable, Rescheduling, Dashboard & Copilot (B1-B12, X1-X7, CL1-CL13, DP1-DP27)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from ..core.config import EVENT_TYPES, get_settings
from ..core.database import get_db
from ..core.security import get_current_user
from ..models import (
    AIInteractionHistory,
    CalendarEvent,
    CareerGoal,
    Course,
    DailyRoutineProfile,
    Drive,
    GoalSkillReq,
    InAppNotice,
    LearningTarget,
    LifeEvent,
    Module,
    PerDayOverride,
    Project,
    RescheduleLog,
    Skill,
    StudentDriveRegistration,
    StudentProfile,
    StudentSkillState,
    StudentSubjectState,
    StudyPreference,
    Subject,
    TaskItem,
    TimetableException,
    TimetableSlot,
    User,
)
from ..services.ai_service import (
    AI_LABEL,
    copilot_answer,
    extract_calendar_events_with_ai,
    quick_add_sentence_parse,
)
from ..services.parsers import (
    build_ics_export,
    extract_text_from_pdf_bytes,
    parse_calendar_csv_bytes,
    parse_ics_bytes,
    parse_timetable_csv_bytes,
    validate_calendar_row,
)
from ..services.calendar_window import class_period, finalize_calendar_rows
from ..services.doc_reader import UnsupportedDocument
from ..services.timetable_parse import normalize_slots
from ..services.upload_pipeline import calendar_rows_from_upload, timetable_from_upload
from ..services.planner_nlu import interpret as planner_interpret_text, parse_new_task, split_task_commands
from ..services import auto_planner
from ..services.day_filler import fill_day
from ..services.topic_key import topic_key
from ..services.day_flow import _backward, _forward, fit
from ..services.student_dates import (
    CIE_TYPES, EXAM_TYPES, next_date_for_subject, student_academic_events, upcoming,
)
from ..services.scheduler import (
    IST,
    PlannerConfig,
    TimeBlock,
    build_day_layers,
    compute_balance_and_clash,
    compute_estimate_correction,
    compute_time_budget_feasibility,
    days_until,
    PEAK_WINDOWS,
    AFTER_MEAL_REST,
    WIND_DOWN,
    fill_free_slots_with_tasks,
    merge_intervals,
    min_to_hhmm,
    preview_reschedule,
    subtract_intervals,
    routine_kind_for,
    today_ist,
    usable_study_minutes,
)

router = APIRouter(prefix="/api/student/planning", tags=["student-planning"])


def _cfg() -> PlannerConfig:
    s = get_settings()
    return PlannerConfig(
        w_urgency=s.w_urgency,
        w_difficulty=s.w_difficulty,
        w_weakness=s.w_weakness,
        w_pending=s.w_pending,
        career_urgency_weight=s.career_urgency_weight,
        normal_academic_pct=s.normal_academic_pct,
        normal_career_pct=s.normal_career_pct,
        exam_academic_pct=s.exam_academic_pct,
        exam_career_pct=s.exam_career_pct,
        drive_academic_pct=s.drive_academic_pct,
        drive_career_pct=s.drive_career_pct,
        exam_shift_days=s.exam_shift_days,
        drive_shift_days=s.drive_shift_days,
        default_buffer_minutes=s.default_buffer_minutes,
        min_study_block_minutes=s.min_study_block_minutes,
    )


def _get_profile(db: Session, user: User) -> StudentProfile:
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Profile not found")
    prof.ai_enabled = True  # AI is built into the app and always on
    return prof


_ROUTINE_FIELDS = (
    "wake_time", "sleep_time", "bath_get_ready_start", "bath_get_ready_mins", "breakfast_time", "breakfast_mins",
    "leave_home_time", "travel_to_mins", "lunch_time", "lunch_mins", "travel_from_mins", "snacks_time", "snacks_mins",
    "dinner_time", "dinner_mins", "back_home_time", "free_time_start", "free_time_mins",
)

_COLLEGE_DEFAULTS: dict[str, Any] = {
    "wake_time": "06:30", "sleep_time": "22:30", "bath_get_ready_start": "06:40", "bath_get_ready_mins": 35,
    "breakfast_time": "07:15", "breakfast_mins": 20, "leave_home_time": "08:00", "travel_to_mins": 45,
    "lunch_time": "13:00", "lunch_mins": 45, "travel_from_mins": 45, "snacks_time": "17:30", "snacks_mins": 20,
    "dinner_time": "19:30", "dinner_mins": 45, "back_home_time": None, "free_time_start": "21:00", "free_time_mins": 30,
}
# Weekends and holidays: a later start, lunch at home, no commute
_OFFDAY_DEFAULTS: dict[str, Any] = {
    **_COLLEGE_DEFAULTS, "wake_time": "07:30", "sleep_time": "23:00", "bath_get_ready_start": "07:45",
    "bath_get_ready_mins": 30, "breakfast_time": "08:30", "breakfast_mins": 25, "travel_to_mins": 0,
    "travel_from_mins": 0, "lunch_time": "13:30", "dinner_time": "20:00",
}


def _routine_dict(db: Session, user_id: int, kind: str = "college_day") -> dict[str, Any]:
    """The student's routine for this kind of day. A routine saved once is the default for every other kind of day too
    (inherited_from says which); until anything is saved, sensible defaults with saved=False."""
    rows = {r.profile_kind: r for r in db.query(DailyRoutineProfile).filter(DailyRoutineProfile.user_id == user_id).all()}
    r = rows.get(kind) or next((rows[k] for k in ("college_day", "weekend", "holiday") if k in rows), None)
    if not r:
        base = _COLLEGE_DEFAULTS if kind == "college_day" else _OFFDAY_DEFAULTS
        return {"profile_kind": kind, "saved": False, **base}
    inherited = {} if r.profile_kind == kind else {"inherited_from": r.profile_kind}
    return {"profile_kind": kind, "saved": True, **inherited, **{f: getattr(r, f) for f in _ROUTINE_FIELDS}}


def _study_pref(db: Session, user_id: int) -> StudyPreference:
    sp = db.query(StudyPreference).filter(StudyPreference.user_id == user_id).first()
    if not sp:
        sp = StudyPreference(user_id=user_id)
        db.add(sp)
        db.commit()
        db.refresh(sp)
    return sp


def _all_calendar_events(db: Session, user_id: int, prof: StudentProfile) -> list[dict[str, Any]]:
    rows = db.query(CalendarEvent).filter(CalendarEvent.is_deleted == False, CalendarEvent.status == "Published").all()
    out = []
    for ev in rows:
        if ev.scope == "student" and ev.user_id == user_id:
            pass
        elif ev.scope == "college" and (prof.college_id is None or ev.college_id == prof.college_id):
            pass
        else:
            continue
        out.append({
            "id": ev.id,
            "scope": ev.scope,
            "title": ev.title,
            "event_type": ev.event_type,
            "start_date": ev.start_date,
            "end_date": ev.end_date,
            "subject_code": ev.subject_code,
            "confidence": ev.confidence,
        })
    return out


def _all_class_slots(db: Session, user_id: int, prof: StudentProfile) -> list[dict[str, Any]]:
    stu_slots = db.query(TimetableSlot).filter(
        TimetableSlot.scope == "student", TimetableSlot.user_id == user_id, TimetableSlot.is_deleted == False
    ).all()
    if stu_slots:
        rows = stu_slots
    else:
        rows = db.query(TimetableSlot).filter(
            TimetableSlot.scope == "section",
            TimetableSlot.is_deleted == False,
            TimetableSlot.status == "Published",
            (TimetableSlot.college_id == prof.college_id) if prof.college_id else True,
        ).all()
    return [
        {
            "id": s.id,
            "day_of_week": s.day_of_week,
            "start_time": s.start_time,
            "end_time": s.end_time,
            "label": s.label,
            "lab_batch": s.lab_batch,
            "own": s.scope == "student",
        }
        for s in rows
    ]


def _ensure_personal_timetable(db: Session, user: User, prof: StudentProfile) -> None:
    """A student's own slots replace the shared section timetable, so before the first edit copy the shared one over.
    That way adding or removing one class never makes the rest disappear."""
    has_own = db.query(TimetableSlot).filter(
        TimetableSlot.scope == "student", TimetableSlot.user_id == user.id, TimetableSlot.is_deleted == False  # noqa: E712
    ).first()
    if has_own:
        return
    for sl in _all_class_slots(db, user.id, prof):
        db.add(TimetableSlot(
            scope="student", user_id=user.id, day_of_week=sl["day_of_week"], start_time=sl["start_time"],
            end_time=sl["end_time"], label=sl["label"], lab_batch=sl["lab_batch"], status="Published",
        ))
    db.flush()


def _when(days: int) -> str:
    return "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"


def _deadline_alerts(my_events: list[dict[str, Any]], upcoming_drives: list[dict[str, Any]], regs: set[int]) -> list[dict[str, Any]]:
    """Live alerts for exams, internal tests, submissions and placement drives that are coming up soon."""
    today = today_ist()
    out: list[dict[str, Any]] = []
    for e in upcoming(my_events, today):
        dl = e["days_left"]
        et = e["event_type"]
        if et in EXAM_TYPES and dl <= 7:
            label, route = "Exam", "/calendar"
        elif et in CIE_TYPES and dl <= 5:
            label, route = "Internal test", "/calendar"
        elif et not in EXAM_TYPES and et not in CIE_TYPES and dl <= 3:
            label, route = "Submission" if et == "submission" else "Deadline", "/calendar"
        else:
            continue
        out.append({
            "id": f"due_{et}_{e['date']}_{e['title']}"[:120],
            "title": f"{label} {_when(dl)}: {e['title']}",
            "message": f"{e['date']}" + (f" · {e['subject_code']}" if e.get("subject_code") else ""),
            "kind": "deadline", "is_read": False, "derived": True,
            "severity": "high" if dl <= 2 else "medium", "route": "/calendar", "days_left": dl,
        })
    for d in upcoming_drives:
        dl = d["days_left"]
        if dl <= 7:
            out.append({
                "id": f"due_drive_{d['id']}_{d['drive_date']}",
                "title": f"Placement drive {_when(dl)}: {d['company']}",
                "message": f"{d['role']} · {d['drive_date']}" + ("" if d["id"] in regs else " · you have not registered yet"),
                "kind": "deadline", "is_read": False, "derived": True,
                "severity": "high" if dl <= 2 else "medium", "route": "/jobs", "days_left": dl,
            })
    out.sort(key=lambda x: x["days_left"])
    return out


def _dashboard_context(db: Session, user: User) -> dict[str, Any]:
    prof = _get_profile(db, user)
    today = today_ist()
    cfg = _cfg()

    subjects = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published").all()
    states = {st.subject_id: st for st in db.query(StudentSubjectState).filter(StudentSubjectState.user_id == user.id).all()}

    my_events = student_academic_events(db, user.id)
    exam_dates = [e["date"] for e in my_events if e["event_type"] in (EXAM_TYPES | CIE_TYPES)]
    subject_cards = [
        {"id": sub.id, "name": sub.name, "code": sub.code, "priority": int(sub.priority)}
        for sub in subjects
    ]

    drives = db.query(Drive).filter(Drive.is_deleted == False, Drive.status == "Published").all()
    regs = {r.drive_id for r in db.query(StudentDriveRegistration).filter(StudentDriveRegistration.user_id == user.id).all()}
    drive_dates = [d.drive_date for d in drives if d.drive_date and (not regs or d.id in regs)]

    balance = compute_balance_and_clash(exam_dates, drive_dates, ref_date=today, cfg=cfg)

    upcoming_exams = [{**e, "name": e["title"], "code": e["subject_code"]} for e in upcoming(my_events, today, EXAM_TYPES)]
    upcoming_cies = upcoming(my_events, today, CIE_TYPES)
    upcoming_deadlines = upcoming(my_events, today)[:6]

    upcoming_drives = [
        {"id": d.id, "company": d.company_name, "role": d.role, "drive_date": d.drive_date, "days_left": days_until(d.drive_date, today)}
        for d in drives
        if d.drive_date and (days_until(d.drive_date, today) or -1) >= 0
    ]
    upcoming_drives.sort(key=lambda x: x["days_left"])

    all_tasks = db.query(TaskItem).filter(TaskItem.user_id == user.id).order_by(TaskItem.scheduled_date, TaskItem.start_time).all()
    today_iso = today.isoformat()
    today_tasks = [t for t in all_tasks if t.scheduled_date == today_iso]

    done_count = sum(1 for t in all_tasks if t.status == "done")
    missed_count = sum(1 for t in all_tasks if t.status == "missed")
    total_count = len(all_tasks)
    if total_count:
        completion_pct = round(done_count / total_count * 100)
        risk_status = "On track" if completion_pct >= 65 and missed_count <= 2 else ("At risk" if completion_pct >= 40 else "Behind")
    else:  # nothing planned yet: don't invent a score
        completion_pct, risk_status = None, None

    # Week strip (M..S)
    week_start = today - timedelta(days=today.weekday())
    week_days = []
    for i in range(7):
        d_str = (week_start + timedelta(days=i)).isoformat()
        day_done = any(t.scheduled_date == d_str and t.status == "done" for t in all_tasks)
        week_days.append({"label": ["M", "T", "W", "T", "F", "S", "S"][i], "date": d_str, "active": day_done, "is_today": d_str == today_iso})

    notices = db.query(InAppNotice).filter(
        (InAppNotice.user_id == user.id) | (InAppNotice.college_id == prof.college_id)
    ).order_by(InAppNotice.created_at.desc()).limit(10).all()

    subject_cards.sort(key=lambda x: (-x["priority"], x["code"]))

    # Real progress numbers (counts the student actually did; nothing estimated)
    # Only the student's own semester + branch (+ chosen electives) count, not every subject in the database.
    my_subs = _my_subjects(db, prof)
    chapters_total = chapters_done = 0
    for sub in my_subs:
        mod_ids = {m.id for m in db.query(Module).filter(Module.subject_id == sub.id, Module.is_deleted == False, Module.status == "Published").all()}  # noqa: E712
        st = states.get(sub.id)
        chapters_total += len(mod_ids)
        chapters_done += len(mod_ids & set(st.completed_module_ids if st else []))
    week_ids = {(week_start + timedelta(days=i)).isoformat() for i in range(7)}
    week_tasks = [t for t in all_tasks if t.scheduled_date in week_ids]

    return {
        "progress": {
            "chapters_done": chapters_done,
            "chapters_total": chapters_total,
            "semester": prof.semester,
            "subjects_count": len(my_subs),
            "week_tasks_done": sum(1 for t in week_tasks if t.status == "done"),
            "week_tasks_total": len(week_tasks),
        },
        "balance": balance,
        "risk_status": risk_status,
        "completion_pct": completion_pct,
        "next_exam": upcoming_exams[0] if upcoming_exams else None,
        "next_cie": upcoming_cies[0] if upcoming_cies else None,
        "upcoming_deadlines": upcoming_deadlines,
        "has_calendar": bool(my_events),
        "next_drive": upcoming_drives[0] if upcoming_drives else None,
        "top_subject": subject_cards[0] if subject_cards else None,
        "priority_subjects": subject_cards[:5],
        "today_tasks": [
            {
                "id": t.id,
                "title": t.title,
                "kind": t.kind,
                "scheduled_date": t.scheduled_date,
                "start_time": t.start_time,
                "end_time": t.end_time,
                "duration_minutes": t.duration_minutes,
                "status": t.status,
                "pinned": t.pinned,
                "priority_score": t.priority_score,
                "hard_deadline": t.hard_deadline,
            }
            for t in today_tasks
        ],
        "week_streak": week_days,
        "notices": _deadline_alerts(my_events, upcoming_drives, regs) + [
            {"id": n.id, "title": n.title, "message": n.message, "kind": n.kind, "is_read": n.is_read} for n in notices
        ],
    }


@router.get("/dashboard")
def get_home_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _dashboard_context(db, user)


@router.get("/notices")
def get_notices(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Light version of the dashboard's notices (a handful of queries) for the alerts bell and the alarms."""
    prof = _get_profile(db, user)
    my_events = student_academic_events(db, user.id)
    today = today_ist()
    drives = db.query(Drive).filter(Drive.is_deleted == False, Drive.status == "Published").all()  # noqa: E712
    regs = {r.drive_id for r in db.query(StudentDriveRegistration).filter(StudentDriveRegistration.user_id == user.id).all()}
    upcoming_drives = [
        {"id": d.id, "company": d.company_name, "role": d.role, "drive_date": d.drive_date, "days_left": days_until(d.drive_date, today)}
        for d in drives
        if d.drive_date and (days_until(d.drive_date, today) or -1) >= 0
    ]
    upcoming_drives.sort(key=lambda x: x["days_left"])
    rows = db.query(InAppNotice).filter(
        (InAppNotice.user_id == user.id) | (InAppNotice.college_id == prof.college_id)
    ).order_by(InAppNotice.created_at.desc()).limit(10).all()
    return {"notices": _deadline_alerts(my_events, upcoming_drives, regs) + [
        {"id": n.id, "title": n.title, "message": n.message, "kind": n.kind, "is_read": n.is_read} for n in rows
    ]}


@router.post("/notices/read-all")
def mark_all_notices_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    updated = (
        db.query(InAppNotice)
        .filter(InAppNotice.user_id == user.id, InAppNotice.is_read == False)  # noqa: E712
        .update({"is_read": True}, synchronize_session=False)
    )
    db.commit()
    return {"marked_read": int(updated)}


@router.post("/notices/{notice_id}/read")
def mark_notice_read(notice_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(InAppNotice).filter(InAppNotice.id == notice_id, InAppNotice.user_id == user.id).first()
    if n:
        n.is_read = True
        db.commit()
    return {"id": notice_id, "is_read": True}


# --- Calendar & Upload Pipeline (CL1-CL13) ---

class CalendarEventReq(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    event_type: str = "other"
    start_date: str
    end_date: Optional[str] = None
    subject_code: Optional[str] = None


class ConfirmCalendarReq(BaseModel):
    events: list[CalendarEventReq]


@router.get("/calendar")
def get_calendar(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_profile(db, user)
    events = _all_calendar_events(db, user.id, prof)
    subjects = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published").all()
    drives = db.query(Drive).filter(Drive.is_deleted == False, Drive.status == "Published").all()
    tasks = db.query(TaskItem).filter(TaskItem.user_id == user.id).all()

    return {
        "events": events,
        "exams": [],
        "drives": [{"id": d.id, "title": f"{d.company_name} drive ({d.role})", "event_type": "drive", "start_date": d.drive_date, "end_date": d.drive_date} for d in drives if d.drive_date],
        "tasks": [{"id": t.id, "title": t.title, "kind": t.kind, "scheduled_date": t.scheduled_date, "status": t.status} for t in tasks],
        "event_types": EVENT_TYPES,
    }


@router.post("/calendar/events")
def add_student_calendar_event(req: CalendarEventReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    validated = validate_calendar_row(req.model_dump())
    if not validated["valid"]:
        raise HTTPException(status_code=400, detail="; ".join(validated["errors"]))
    ev = CalendarEvent(
        scope="student",
        user_id=user.id,
        title=validated["title"],
        event_type=validated["event_type"],
        start_date=validated["start_date"],
        end_date=validated["end_date"],
        subject_code=validated["subject_code"],
        status="Published",
    )
    db.add(ev)
    # CL6: Link exam event to subject automatically if subject_code matches
    if validated["subject_code"] and "exam" in validated["event_type"]:
        sub = db.query(Subject).filter(Subject.code == validated["subject_code"], Subject.is_deleted == False).first()
        if sub:
            st = db.query(StudentSubjectState).filter(StudentSubjectState.user_id == user.id, StudentSubjectState.subject_id == sub.id).first()
            if not st:
                st = StudentSubjectState(user_id=user.id, subject_id=sub.id)
                db.add(st)
            st.exam_date = validated["start_date"]
    db.commit()
    db.refresh(ev)
    return {"id": ev.id, **validated}


@router.put("/calendar/events/{event_id}")
def update_student_calendar_event(event_id: int, req: CalendarEventReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Edit a saved calendar event (title, type, start date, optional end date, subject code). Only the student's own events."""
    ev = db.query(CalendarEvent).filter(CalendarEvent.id == event_id, CalendarEvent.user_id == user.id, CalendarEvent.scope == "student", CalendarEvent.is_deleted == False).first()  # noqa: E712
    if not ev:
        raise HTTPException(status_code=404, detail="Only events you saved yourself can be edited")
    v = validate_calendar_row(req.model_dump())
    if not v["valid"]:
        raise HTTPException(status_code=400, detail="; ".join(v["errors"]))
    ev.title = v["title"]
    ev.event_type = v["event_type"]
    ev.start_date = v["start_date"]
    ev.end_date = v["end_date"]
    ev.subject_code = v["subject_code"]
    ev.confidence = "high"  # the student has checked it
    db.commit()
    return {"updated": True, "why_changed": "Event updated and planner blockers refreshed."}


@router.delete("/calendar/events/{event_id}")
def delete_student_calendar_event(event_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ev = db.query(CalendarEvent).filter(CalendarEvent.id == event_id, CalendarEvent.user_id == user.id, CalendarEvent.scope == "student").first()
    if not ev:
        raise HTTPException(status_code=404, detail="Student event not found")
    db.delete(ev)
    db.commit()
    return {"deleted": True}


@router.post("/calendar/upload-preview")
async def upload_calendar_preview(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """CL3-CL4: Parse PDF, image, ICS, or CSV in memory, validate in code, discard file, return review rows."""
    prof = _get_profile(db, user)
    data = await file.read()
    fname = (file.filename or "").lower()
    if len(data) > 12 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File exceeds 12 MB limit")

    try:
        rows, raw_text, notes = await calendar_rows_from_upload(data, fname, prof.ai_enabled)
    except UnsupportedDocument as ex:
        raise HTTPException(status_code=400, detail=str(ex))

    # Keep only the class period: commencement of classes (*) to the last working day
    result = finalize_calendar_rows(rows, raw_text)
    return {
        **result,
        "notes": notes,
        "privacy_note": "Uploaded file processed in memory and discarded. Review dates carefully before saving.",
    }


@router.post("/calendar/confirm")
def confirm_calendar_rows(req: ConfirmCalendarReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    saved = 0
    existing = {
        (e.title.strip().lower(), e.start_date, e.event_type)
        for e in db.query(CalendarEvent).filter(CalendarEvent.scope == "student", CalendarEvent.user_id == user.id, CalendarEvent.is_deleted == False).all()  # noqa: E712
    }
    for r in req.events:
        v = validate_calendar_row(r.model_dump())
        if not v["valid"]:
            continue
        key = (v["title"].strip().lower(), v["start_date"], v["event_type"])
        if key in existing:
            continue  # re-uploading the same calendar must not create duplicates
        existing.add(key)
        db.add(
            CalendarEvent(
                scope="student",
                user_id=user.id,
                title=v["title"],
                event_type=v["event_type"],
                start_date=v["start_date"],
                end_date=v["end_date"],
                subject_code=v["subject_code"],
                confidence=v["confidence"],
                status="Published",
            )
        )
        saved += 1
    db.commit()
    return {"saved": saved, "why_changed": f"Saved {saved} calendar event(s) and updated planner blockers."}


@router.get("/calendar/export.ics")
def export_ics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """CL12: Export calendar & study tasks as an .ics file."""
    prof = _get_profile(db, user)
    events = _all_calendar_events(db, user.id, prof)
    tasks = [{"title": t.title, "kind": t.kind, "scheduled_date": t.scheduled_date} for t in db.query(TaskItem).filter(TaskItem.user_id == user.id).all()]
    ics_bytes = build_ics_export(events, tasks)
    return Response(content=ics_bytes, media_type="text/calendar", headers={"Content-Disposition": "attachment; filename=lakshya_plan.ics"})


# --- Daily Routine, Timetable, Study Prefs, Feasibility, Timeline & Reschedule (DP1-DP27) ---

class RoutineUpdateReq(BaseModel):
    profile_kind: str = "college_day"
    wake_time: str = "06:30"
    sleep_time: str = "22:30"
    bath_get_ready_start: str = "06:40"
    bath_get_ready_mins: int = Field(35, ge=0, le=180)
    breakfast_time: str = "07:15"
    breakfast_mins: int = Field(20, ge=0, le=120)
    leave_home_time: str = "08:00"
    travel_to_mins: int = Field(45, ge=0, le=240)
    lunch_time: str = "13:00"
    lunch_mins: int = Field(45, ge=0, le=180)
    travel_from_mins: int = Field(45, ge=0, le=240)
    snacks_time: str = "17:30"
    snacks_mins: int = Field(20, ge=0, le=120)
    dinner_time: str = "19:30"
    dinner_mins: int = Field(45, ge=0, le=180)
    back_home_time: Optional[str] = None  # when the student reaches home on a college day; empty = worked out from the last class
    free_time_start: str = "21:00"  # the student's own relax / free time: protected, study is never planned into it
    free_time_mins: int = Field(30, ge=0, le=300)

    @field_validator("back_home_time", mode="before")
    @classmethod
    def _blank_home(cls, v):
        return None if v in ("", None) else v

    @field_validator("back_home_time")
    @classmethod
    def _home_ok(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        try:
            h, m = v.split(":")
            if not (0 <= int(h) <= 23 and 0 <= int(m) <= 59 and len(m) == 2):
                raise ValueError
        except Exception:
            raise ValueError("Times must look like 07:30 (24-hour)")
        return f"{int(h):02d}:{m}"

    @field_validator("profile_kind")
    @classmethod
    def _kind_ok(cls, v: str) -> str:
        if v not in ("college_day", "weekend", "holiday"):
            raise ValueError("profile_kind must be college_day, weekend or holiday")
        return v

    @field_validator(
        "wake_time", "sleep_time", "bath_get_ready_start", "breakfast_time", "leave_home_time",
        "lunch_time", "snacks_time", "dinner_time", "free_time_start",
    )
    @classmethod
    def _hhmm_ok(cls, v: str) -> str:
        try:
            h, m = v.split(":")
            if not (0 <= int(h) <= 23 and 0 <= int(m) <= 59 and len(m) == 2):
                raise ValueError
        except Exception:
            raise ValueError("Times must look like 07:30 (24-hour)")
        return f"{int(h):02d}:{m}"

    @field_validator("sleep_time")
    @classmethod
    def _sleep_after_wake(cls, v: str, info) -> str:
        wake = info.data.get("wake_time")
        if v < "04:00":  # 00:00-03:59 means after midnight (late bedtime)
            return v
        if wake and v <= wake:
            raise ValueError("Sleep time must be later than your wake-up time (or between 12:00 am and 3:59 am for a late bedtime)")
        return v


class PerDayOverrideReq(BaseModel):
    date_str: str
    overrides: dict[str, Any]


class StudyPrefReq(BaseModel):
    best_study_time: str = "evening"
    max_study_hours_per_day: float = Field(default=4.5, ge=1, le=14)
    session_minutes: int = Field(default=60, ge=25, le=180)
    break_minutes: int = Field(default=15, ge=5, le=60)
    buffer_minutes: int = Field(default=30, ge=15, le=120)
    commute_revision: bool = True
    holidays_extra_study: bool = True
    minimum_plan_mode: bool = False


class TimetableSlotReq(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    start_time: str
    end_time: str
    label: str
    lab_batch: Optional[str] = None


class TimetableExceptionReq(BaseModel):
    date_str: str
    action: str  # cancelled | extra | swapped
    start_time: str
    end_time: str
    label: str


class LearningTargetReq(BaseModel):
    target_type: str = "skill"
    ref_id: Optional[int] = None
    title: str
    mode: str = "finish_in_days"  # finish_in_days | hours_per_week | hours_per_day
    value: float = 14.0
    hours_per_day: Optional[float] = Field(default=None, ge=0.25, le=12.0)
    total_hours_needed: float = 18.0
    hard_deadline: Optional[str] = None
    deadline_time: Optional[str] = None  # HH:MM
    prepare_plan: bool = False


class CreateTaskReq(BaseModel):
    title: str = Field(min_length=1, max_length=220)
    kind: str = "academic"
    scheduled_date: Optional[str] = None
    duration_minutes: int = Field(60, ge=5, le=720)
    hard_deadline: Optional[str] = None
    start_time: Optional[str] = None  # with end_time: place it at exactly this time on the day wheel
    end_time: Optional[str] = None


TASK_KINDS = ("academic", "career", "learning")


class EditTaskReq(BaseModel):
    title: Optional[str] = Field(default=None, max_length=220)
    kind: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=720)
    scheduled_date: Optional[str] = None  # move the task to another day (it is placed automatically there)

    @field_validator("kind")
    @classmethod
    def _kind_ok(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in TASK_KINDS:
            raise ValueError("kind must be academic, career or learning")
        return v


class AutoPlanReq(BaseModel):
    days: int = Field(7, ge=1, le=14)


class TaskWindowReq(BaseModel):
    start_time: str
    end_time: str


class UnfixReq(BaseModel):
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=720)


class CheckinReq(BaseModel):
    status: str  # done | partial | missed | skipped
    actual_minutes: Optional[int] = None


class ExtendTaskReq(BaseModel):
    # positive = give more time, negative = take time away (works for default and added tasks alike)
    extra_minutes: int = Field(30, ge=-240, le=240)
    side: str = "end"  # which edge moves: "end" (finishes later/earlier) or "start" (starts earlier/later)

    @field_validator("side")
    @classmethod
    def _side_ok(cls, v: str) -> str:
        if v not in ("start", "end"):
            raise ValueError("side must be start or end")
        return v

    @field_validator("extra_minutes")
    @classmethod
    def _not_zero(cls, v: int) -> int:
        if abs(v) < 5:
            raise ValueError("Change a task by at least 5 minutes")
        return v


class MoveTaskReq(BaseModel):
    to_date: str
    to_start_time: Optional[str] = None


class LifeEventReq(BaseModel):
    title: str
    kind: str = "function"
    start_date: str
    end_date: Optional[str] = None
    start_time: str = "10:00"
    end_time: str = "18:00"


class CopilotReq(BaseModel):
    question: str = Field(min_length=2, max_length=400)


class QuickAddReq(BaseModel):
    sentence: str = Field(min_length=3, max_length=250)


@router.get("/routine")
def get_routine_and_prefs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_profile(db, user)
    profiles = {k: _routine_dict(db, user.id, k) for k in ("college_day", "holiday", "weekend")}
    sp = _study_pref(db, user.id)
    slots = _all_class_slots(db, user.id, prof)
    return {
        "profiles": profiles,
        "study_preferences": {
            "best_study_time": sp.best_study_time,
            "max_study_hours_per_day": sp.max_study_hours_per_day,
            "session_minutes": sp.session_minutes,
            "break_minutes": sp.break_minutes,
            "buffer_minutes": sp.buffer_minutes,
            "commute_revision": sp.commute_revision,
            "holidays_extra_study": sp.holidays_extra_study,
            "minimum_plan_mode": sp.minimum_plan_mode,
        },
        "timetable_slots": slots,
    }


@router.put("/routine")
def save_routine_profile(req: RoutineUpdateReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(DailyRoutineProfile).filter(
        DailyRoutineProfile.user_id == user.id, DailyRoutineProfile.profile_kind == req.profile_kind
    ).first()
    if not r:
        r = DailyRoutineProfile(user_id=user.id, profile_kind=req.profile_kind)
        db.add(r)
    for k, v in req.model_dump().items():
        setattr(r, k, v)
    db.commit()
    return {"saved": True}


@router.put("/day-override")
def save_per_day_override(req: PerDayOverrideReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == req.date_str).first()
    if not row:
        row = PerDayOverride(user_id=user.id, date_str=req.date_str, overrides=req.overrides)
        db.add(row)
    else:
        row.overrides = req.overrides
    db.commit()
    return {"saved": True}


_ROUTINE_ITEMS = {  # block title -> (start key, minutes key, default minutes)
    "Bath & get ready": ("bath_get_ready_start", "bath_get_ready_mins", 35),
    "Breakfast": ("breakfast_time", "breakfast_mins", 20),
    "Lunch": ("lunch_time", "lunch_mins", 45),
    "Evening snacks": ("snacks_time", "snacks_mins", 20),
    "Dinner": ("dinner_time", "dinner_mins", 45),
}


class RoutineExtendReq(BaseModel):
    date_str: str
    title: str
    extra_minutes: int = Field(..., ge=-120, le=240)


@router.post("/routine-item/extend")
def extend_routine_item(req: RoutineExtendReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Make bath, a meal or sleep longer (or shorter) for ONE day only. Study tasks flow around the new length."""
    if req.extra_minutes == 0:
        raise HTTPException(status_code=400, detail="Pick how many minutes to add or remove.")
    try:
        target = date.fromisoformat(req.date_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Bad date")
    events = _all_calendar_events(db, user.id, _get_profile(db, user))
    cur = _routine_dict(db, user.id, routine_kind_for(target, events))
    row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == req.date_str).first()
    ov = dict(row.overrides) if row else {}
    cur = {**cur, **ov}

    def hm(s: str) -> int:
        h, m = str(s).split(":")
        return int(h) * 60 + int(m)

    if req.title in _ROUTINE_ITEMS:
        _, mins_key, default = _ROUTINE_ITEMS[req.title]
        new = int(cur.get(mins_key, default)) + req.extra_minutes
        if new < 5:
            raise HTTPException(status_code=400, detail="That would make it shorter than 5 minutes.")
        ov[mins_key] = min(300, new)
        note = f"{req.title} is now {ov[mins_key]} min today."
    elif req.title.startswith("Sleep (morning)") or (req.title.startswith("Sleep (night)") and hm(cur.get("sleep_time", "22:30")) < 240):
        # sleeping in: wake up later. (Someone who goes to bed after midnight has a single sleep block, which ends at wake-up.)
        wake = hm(cur.get("wake_time", "06:30")) + req.extra_minutes
        if wake < 120 or wake > 12 * 60:
            raise HTTPException(status_code=400, detail="Wake-up time has to stay between 02:00 and 12:00.")
        ov["wake_time"] = f"{wake // 60:02d}:{wake % 60:02d}"
        note = f"You wake up at {ov['wake_time']} today."
    elif req.title.startswith("Sleep (night)"):  # going to bed earlier
        bed = hm(cur.get("sleep_time", "22:30"))
        if bed < 240:
            raise HTTPException(status_code=400, detail="Your bedtime is after midnight. Change it in Settings.")
        bed -= req.extra_minutes
        if bed < 16 * 60 or bed >= 1440:
            raise HTTPException(status_code=400, detail="Bedtime has to stay between 16:00 and 24:00.")
        ov["sleep_time"] = f"{bed // 60:02d}:{bed % 60:02d}"
        note = f"Bedtime is {ov['sleep_time']} today."
    else:
        raise HTTPException(status_code=400, detail="This block cannot be extended here. Tell Lakshya what changed instead.")
    if row:
        row.overrides = ov
    else:
        db.add(PerDayOverride(user_id=user.id, date_str=req.date_str, overrides=ov))
    db.commit()
    return {"saved": True, "note": note + " Other tasks moved around it."}


class RoutineResizeReq(BaseModel):
    date_str: str
    title: str
    start_min: int = Field(..., ge=0, le=1440)
    end_min: int = Field(..., ge=0, le=1440)
    layer: Optional[str] = None  # L4_classes for a class of the timetable
    old_start_min: Optional[int] = Field(None, ge=0, le=1440)  # the class as it stands now (needed to change a class)
    old_end_min: Optional[int] = Field(None, ge=0, le=1440)


@router.post("/routine-item/resize")
def resize_routine_item(req: RoutineResizeReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Set the new start and end of bath, a meal, free time or sleep, for ONE day (the wheel's two end handles).
    Study tasks flow around the new time."""
    try:
        target = date.fromisoformat(req.date_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Bad date")
    if req.end_min - req.start_min < 1 and not req.title.startswith("Sleep"):
        raise HTTPException(status_code=400, detail="The end has to be after the start.")
    if req.title.startswith("Sleep"):
        morning = req.title.startswith("Sleep (morning)")
        edge = req.end_min if morning else req.start_min
        moves = [b for b in get_day_timeline(req.date_str, user=user, db=db)["blocks"] if (b["layer"] == "L2_routine" and b["title"] != "Wake up") or b["layer"] == "L3_travel"]
        if morning and 120 <= edge <= 720:
            hit = min((b for b in moves if b["start_min"] < edge), key=lambda b: b["start_min"], default=None)
            if hit:
                _flow_day(db, user, req.date_str, hit["title"], edge, edge + hit["duration_min"])
        elif not morning and edge >= 960:
            hit = max((b for b in moves if b["end_min"] > edge), key=lambda b: b["end_min"], default=None)
            if hit:
                _flow_day(db, user, req.date_str, hit["title"], edge - hit["duration_min"], edge)
        db.flush()
    row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == req.date_str).first()
    ov = dict(row.overrides) if row else {}

    def hm(m: int) -> str:
        return f"{m // 60:02d}:{m % 60:02d}"

    s_min, e_min, title = req.start_min, req.end_min, req.title
    if title in _ROUTINE_ITEMS or title in ("Free time", "Travel to college", "Travel home"):
        if e_min - s_min > 300:
            raise HTTPException(status_code=400, detail="That is longer than 5 hours.")
        extra = _flow_day(db, user, req.date_str, title, s_min, e_min)
        db.commit()
        return {"saved": True, "note": f"{title} is now {e_min - s_min} min. Everything around it moved to match.{extra}"}
    if title.startswith("Sleep (morning)"):
        if e_min < 120 or e_min > 12 * 60:
            raise HTTPException(status_code=400, detail="Wake-up time has to stay between 02:00 and 12:00.")
        ov["wake_time"] = hm(e_min)
        note = f"You wake up at {ov['wake_time']} today."
    elif title.startswith("Sleep (night)"):
        if e_min >= 1440:  # evening bedtime: only the start moves
            if s_min < 16 * 60 or s_min >= 1440:
                raise HTTPException(status_code=400, detail="Bedtime has to stay between 16:00 and 24:00.")
            ov["sleep_time"] = hm(s_min)
            note = f"Bedtime is {ov['sleep_time']} today."
        else:  # bedtime after midnight: one sleep block, both ends move
            if s_min >= 240:
                raise HTTPException(status_code=400, detail="A bedtime after midnight has to stay before 04:00.")
            if e_min < 120 or e_min > 12 * 60:
                raise HTTPException(status_code=400, detail="Wake-up time has to stay between 02:00 and 12:00.")
            ov["sleep_time"] = hm(s_min)
            ov["wake_time"] = hm(e_min)
            note = f"Bedtime {ov['sleep_time']}, wake-up {ov['wake_time']} today."
    elif title == "Still awake (late night)":
        if e_min < 5 or e_min >= 240:
            raise HTTPException(status_code=400, detail="A bedtime after midnight has to stay between 00:05 and 03:59.")
        ov["sleep_time"] = hm(e_min)
        note = f"Bedtime is {ov['sleep_time']} today."
    elif req.layer == "L6_life" and req.old_start_min is not None and req.old_end_min is not None:
        if e_min - s_min < 5 or e_min >= 1440:
            raise HTTPException(status_code=400, detail="A busy block has to be at least 5 minutes and end before midnight.")
        clean_title = title.replace("Life event: ", "").replace("Low-energy / Unwell: ", "")
        le = (
            db.query(LifeEvent)
            .filter(LifeEvent.user_id == user.id, LifeEvent.start_date <= req.date_str, LifeEvent.end_date >= req.date_str, LifeEvent.title == clean_title)
            .first()
        )
        if not le:
            raise HTTPException(status_code=404, detail="Busy block not found.")
        le.start_time, le.end_time = hm(s_min), hm(e_min)
        db.commit()
        return {"saved": True, "note": f"{le.title} is now {le.start_time} to {le.end_time}. Other tasks moved around it."}
    elif req.layer == "L4_classes":
        if req.old_start_min is None or req.old_end_min is None:
            raise HTTPException(status_code=400, detail="Could not tell which class this is.")
        if e_min - s_min < 5 or e_min >= 1440:
            raise HTTPException(status_code=400, detail="A class has to be at least 5 minutes and end before midnight.")

        def to_min(t: str) -> int:
            h, m = str(t).split(":")
            return int(h) * 60 + int(m)

        label = title[:150]
        mine = db.query(TimetableException).filter(TimetableException.user_id == user.id, TimetableException.date_str == req.date_str).all()
        again = next((x for x in mine if x.action in ("extra", "swapped") and x.label == label and to_min(x.start_time) == req.old_start_min and to_min(x.end_time) == req.old_end_min), None)
        if again:  # this class was already changed for the day: change it again
            again.start_time, again.end_time = hm(s_min), hm(e_min)
        else:  # a class from the weekly timetable: skip it today and put it back at the new time
            db.add(TimetableException(user_id=user.id, date_str=req.date_str, action="cancelled", start_time=hm(req.old_start_min), end_time=hm(req.old_end_min), label=label))
            db.add(TimetableException(user_id=user.id, date_str=req.date_str, action="swapped", start_time=hm(s_min), end_time=hm(e_min), label=label))
        db.commit()
        return {"saved": True, "note": f"{label} is now {hm(s_min)} to {hm(e_min)} today (your weekly timetable is unchanged). Other tasks moved around it."}
    else:
        raise HTTPException(status_code=400, detail="This block cannot be changed here.")
    if row:
        row.overrides = ov
    else:
        db.add(PerDayOverride(user_id=user.id, date_str=req.date_str, overrides=ov))
    db.commit()
    return {"saved": True, "note": note + " Other tasks moved around it."}


_REMOVABLE_ROUTINE = {
    "Wake up", "Bath & get ready", "Breakfast", "Lunch", "Evening snacks", "Dinner", "Free time",
    "Sleep (morning)", "Sleep (night)", "Still awake (late night)", "Travel to college", "Travel home",
}
_ALWAYS_OFF = {  # item -> the minutes field that, set to 0, takes it out of every day of this kind
    "Bath & get ready": "bath_get_ready_mins", "Breakfast": "breakfast_mins", "Lunch": "lunch_mins",
    "Evening snacks": "snacks_mins", "Dinner": "dinner_mins", "Free time": "free_time_mins",
}


class RoutineRemoveReq(BaseModel):
    date_str: str
    title: str
    scope: str = "day"  # day: only this date | always: every day that uses this routine (meals, bath, free time)


@router.post("/routine-item/remove")
def remove_routine_item(req: RoutineRemoveReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete sleep, a meal, bath, free time, wake-up or travel from the wheel: for this day only, or from the routine itself."""
    try:
        target = date.fromisoformat(req.date_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Bad date")
    title = "Sleep (night)" if req.title.startswith("Sleep (night)") else "Sleep (morning)" if req.title.startswith("Sleep (morning)") else req.title
    if title not in _REMOVABLE_ROUTINE:
        raise HTTPException(status_code=400, detail="This block cannot be removed here.")
    if req.scope == "always":
        field = _ALWAYS_OFF.get(title)
        if not field:
            raise HTTPException(status_code=400, detail="Sleep, wake-up and travel can only be removed for one day. Change them in your routine instead.")
        events = _all_calendar_events(db, user.id, _get_profile(db, user))
        kind = routine_kind_for(target, events)
        prof_row = db.query(DailyRoutineProfile).filter(DailyRoutineProfile.user_id == user.id, DailyRoutineProfile.profile_kind == kind).first()
        if not prof_row:
            cur = _routine_dict(db, user.id, kind)
            if not cur["saved"]:
                raise HTTPException(status_code=400, detail="Save your daily routine first.")
            prof_row = DailyRoutineProfile(user_id=user.id, profile_kind=kind, **{f: cur[f] for f in _ROUTINE_FIELDS})
            db.add(prof_row)
        setattr(prof_row, field, 0)
        db.commit()
        return {"removed": True, "scope": "always", "note": f"{title} is removed from your routine on every {kind.replace('_', ' ')}."}
    row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == req.date_str).first()
    ov = dict(row.overrides) if row else {}
    hidden = list(ov.get("hidden_items") or [])
    if title not in hidden:
        hidden.append(title)
    ov["hidden_items"] = hidden
    if row:
        row.overrides = ov
    else:
        db.add(PerDayOverride(user_id=user.id, date_str=req.date_str, overrides=ov))
    db.commit()
    return {"removed": True, "scope": "day", "note": f"{title} is removed for {req.date_str}. You can put it back from the list below the wheel."}


@router.post("/routine-item/restore")
def restore_routine_item(req: RoutineRemoveReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Put back something removed for one day."""
    row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == req.date_str).first()
    ov = dict(row.overrides) if row else {}
    hidden = [h for h in (ov.get("hidden_items") or []) if h != req.title]
    if hidden:
        ov["hidden_items"] = hidden
    else:
        ov.pop("hidden_items", None)
    if row:
        row.overrides = ov
        db.commit()
    return {"restored": True, "note": f"{req.title} is back."}


class LifeEventEditReq(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    start_time: Optional[str] = None
    end_time: Optional[str] = None


@router.put("/life-events/{event_id}")
def edit_life_event(event_id: int, req: LifeEventEditReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Rename a busy block (trip, function, unwell...) or change its hours."""
    le = db.query(LifeEvent).filter(LifeEvent.id == event_id, LifeEvent.user_id == user.id).first()
    if not le:
        raise HTTPException(status_code=404, detail="Not found")
    s_m = _hm(req.start_time) if req.start_time else _hm(le.start_time)
    e_m = _hm(req.end_time) if req.end_time else _hm(le.end_time)
    if e_m <= s_m:
        raise HTTPException(status_code=400, detail="The end has to be after the start.")
    if req.title:
        le.title = req.title.strip()
    le.start_time, le.end_time = _hhmm(s_m), _hhmm(e_m)
    db.commit()
    return {"updated": True, "note": f"{le.title} is now {le.start_time}-{le.end_time}."}


@router.delete("/life-events/{event_id}")
def delete_life_event(event_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    le = db.query(LifeEvent).filter(LifeEvent.id == event_id, LifeEvent.user_id == user.id).first()
    if not le:
        raise HTTPException(status_code=404, detail="Not found")
    title = le.title
    db.delete(le)
    db.commit()
    return {"deleted": True, "note": f"{title} removed."}


@router.put("/study-preferences")
def save_study_preferences(req: StudyPrefReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sp = _study_pref(db, user.id)
    for k, v in req.model_dump().items():
        setattr(sp, k, v)
    db.commit()
    return {"saved": True}


@router.get("/timetable/slots")
def list_timetable_slots(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_profile(db, user)
    slots = _all_class_slots(db, user.id, prof)
    return sorted(slots, key=lambda s: (s["day_of_week"], s["start_time"]))


@router.post("/timetable/slots")
def add_timetable_slot(req: TimetableSlotReq, keep_shared: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """keep_shared=true: first copy the college timetable into the student's own, so one added class does not hide the rest.
    (Onboarding leaves it off: classes the student types there replace the shared timetable.)"""
    if keep_shared:
        _ensure_personal_timetable(db, user, _get_profile(db, user))
    slot = TimetableSlot(
        scope="student",
        user_id=user.id,
        day_of_week=req.day_of_week,
        start_time=req.start_time,
        end_time=req.end_time,
        label=req.label,
        lab_batch=req.lab_batch,
        status="Published",
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return {"id": slot.id}


@router.delete("/timetable/slots/{slot_id}")
def delete_timetable_slot(slot_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_profile(db, user)
    slot = (
        db.query(TimetableSlot)
        .filter(TimetableSlot.id == slot_id, TimetableSlot.user_id == user.id, TimetableSlot.scope == "student")
        .first()
    )
    if not slot:
        # a shared (section) class: make the timetable the student's own, then remove that class from it
        shared = next((x for x in _all_class_slots(db, user.id, prof) if x["id"] == slot_id and not x["own"]), None)
        if not shared:
            raise HTTPException(status_code=404, detail="Timetable slot not found")
        _ensure_personal_timetable(db, user, prof)
        slot = (
            db.query(TimetableSlot)
            .filter(
                TimetableSlot.scope == "student", TimetableSlot.user_id == user.id,
                TimetableSlot.day_of_week == shared["day_of_week"], TimetableSlot.start_time == shared["start_time"],
                TimetableSlot.end_time == shared["end_time"], TimetableSlot.label == shared["label"],
            )
            .first()
        )
        if not slot:
            raise HTTPException(status_code=404, detail="Timetable slot not found")
    db.delete(slot)
    db.commit()
    return {"deleted": True}


class TimetableConfirmSlot(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    start_time: str
    end_time: str
    label: str = Field(min_length=1, max_length=150)
    lab_batch: Optional[str] = None


class TimetableConfirmReq(BaseModel):
    slots: list[TimetableConfirmSlot]
    replace: bool = False


@router.post("/timetable/upload-preview")
async def upload_timetable_preview(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Read a timetable from PDF, Word, Excel, CSV or a photo (printed or handwritten). Nothing is saved until /timetable/confirm."""
    prof = _get_profile(db, user)
    data = await file.read()
    try:
        res = await timetable_from_upload(data, file.filename or "", prof.ai_enabled)
    except UnsupportedDocument as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    return {**res, "privacy_note": "Uploaded file processed in memory and discarded. Check every row before saving."}


@router.post("/timetable/confirm")
def confirm_timetable_slots(req: TimetableConfirmReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    clean = normalize_slots([s.model_dump() for s in req.slots])
    good = [s for s in clean if s["valid"]]
    if not good:
        raise HTTPException(status_code=400, detail="No valid class slots to save")
    if req.replace:
        db.query(TimetableSlot).filter(TimetableSlot.scope == "student", TimetableSlot.user_id == user.id).delete(synchronize_session=False)
    else:
        _ensure_personal_timetable(db, user, _get_profile(db, user))  # keep the college timetable's other classes
    have = {
        (t.day_of_week, t.start_time, t.end_time, (t.label or "").strip().lower(), t.lab_batch or None)
        for t in db.query(TimetableSlot).filter(TimetableSlot.scope == "student", TimetableSlot.user_id == user.id, TimetableSlot.is_deleted == False).all()  # noqa: E712
    }
    saved = 0
    for s in good:
        key = (s["day_of_week"], s["start_time"], s["end_time"], s["label"].lower(), s["lab_batch"])
        if key in have:
            continue
        have.add(key)
        db.add(TimetableSlot(scope="student", user_id=user.id, day_of_week=s["day_of_week"], start_time=s["start_time"], end_time=s["end_time"], label=s["label"], lab_batch=s["lab_batch"], status="Published"))
        saved += 1
    db.commit()
    return {"saved": saved, "skipped_duplicates": len(good) - saved}


@router.post("/timetable/upload-csv")
async def upload_timetable_csv(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = await file.read()
    slots = parse_timetable_csv_bytes(data)
    for s in slots:
        db.add(
            TimetableSlot(
                scope="student",
                user_id=user.id,
                day_of_week=s["day_of_week"],
                start_time=s["start_time"],
                end_time=s["end_time"],
                label=s["label"],
                lab_batch=s["lab_batch"],
                status="Published",
            )
        )
    db.commit()
    return {"imported": len(slots), "slots": slots}


@router.post("/timetable/exceptions")
def add_timetable_exception(req: TimetableExceptionReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ex = TimetableException(user_id=user.id, **req.model_dump())
    db.add(ex)
    db.commit()
    return {"saved": True}


def _is_free_time_event(title: Optional[str]) -> bool:
    """'Free time' used to be saved as a busy life event. It is not a thing the student does, so it is never shown."""
    return (title or "").strip().lower().startswith("free time")


def _day_load(day_info: dict[str, Any], events: list[dict[str, Any]], target: date, cap_hours: float) -> tuple[float, list[str]]:
    """Scale the day's study cap by how busy the day is and how close the next exam is."""
    notes: list[str] = []
    class_mins = sum(b.end_min - b.start_min for b in day_info["fixed_blocks"] if b.layer == "L4_classes")
    if class_mins >= 480:
        cap_hours *= 0.65
        notes.append(f"Long college day ({class_mins // 60} h of classes), so study is kept light.")
    elif class_mins >= 360:
        cap_hours *= 0.8
        notes.append(f"Busy college day ({class_mins // 60} h of classes), so the study load is reduced.")
    exam_types = ("theory exam", "practical exam", "lab exam", "internal test")
    d_str = target.isoformat()
    nearest: Optional[tuple[int, str]] = None
    for ev in events:
        if ev.get("event_type") not in exam_types:
            continue
        gap = (date.fromisoformat(ev["start_date"]) - target).days
        if gap == 0:
            cap_hours *= 0.6
            notes.append(f"{ev['title']} is today, so study is kept short.")
            nearest = None
            break
        if 0 < gap <= 3 and (nearest is None or gap < nearest[0]):
            nearest = (gap, ev["title"])
    if nearest:
        cap_hours = min(cap_hours * 1.25, 8.0)
        notes.append(f"{nearest[1]} is in {nearest[0]} day{'s' if nearest[0] > 1 else ''}, so more revision time is made available.")
    return round(cap_hours, 2), notes


def _plan_notes(day_info: dict[str, Any], filled: dict[str, Any], best_time: str, load_notes: list[str]) -> list[str]:
    notes: list[str] = []
    pk_s, pk_e = PEAK_WINDOWS.get(best_time, PEAK_WINDOWS["evening"])
    study = [b for b in filled["blocks"] if b.layer.startswith("L7_study")]
    in_peak = [b for b in study if min(b.end_min, pk_e) - max(b.start_min, pk_s) > 0]
    if in_peak:
        top = max(in_peak, key=lambda b: float((b.meta.get("task") or {}).get("priority_score", 0)))
        notes.append(f"{top.title} is placed at {min_to_hhmm(top.start_min)} to {min_to_hhmm(top.end_min)}, inside your {best_time} focus window.")
    elif study:
        notes.append(f"Your {best_time} focus window is taken today, so study uses the longest free gaps instead.")
    if study and not day_info.get("bare"):
        notes.append(f"No study in the {AFTER_MEAL_REST} minutes after a meal or the last {WIND_DOWN} minutes before bed.")
    notes.extend(load_notes)
    return notes


@router.get("/day/{date_str}")
def get_day_view(date_str: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """What the day wheel shows: the timeline plus a suggestion for every slot that would otherwise be empty."""
    tl = get_day_timeline(date_str, user=user, db=db)
    tl["fill_blocks"] = _fill_blocks(db, user, tl)
    return tl


@router.post("/day/{date_str}/reschedule")
def reschedule_day(date_str: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The refresh button: meals and travel go back to their usual times and every unfinished task is laid out again,
    one after another, in the current order."""
    target = date.fromisoformat(date_str)
    if target < today_ist():
        raise HTTPException(status_code=400, detail="That day is already over.")
    shown = get_day_timeline(date_str, user=user, db=db)
    order: dict[int, int] = {}
    for b in shown["blocks"]:
        if b.get("task_id"):
            order.setdefault(b["task_id"], b["start_min"])
    tasks = [
        t for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == date_str).all()
        if t.status not in ("done", "skipped") and not (t.fixed and t.start_time == "00:00")  # carried over from last night
    ]
    tasks.sort(key=lambda t: (order.get(t.id, 1440), t.id))
    # the planner never gives one subject or skill twice in a day: older plans that did are merged into one task
    seen: dict[str, TaskItem] = {}
    merged = 0
    for t in list(tasks):
        key = topic_key(t.title)
        first = seen.get(key)
        if first is not None and t.source == "ai" and first.source == "ai":
            first.duration_minutes = min(150, int(first.duration_minutes) + int(t.duration_minutes))
            tasks.remove(t)
            db.delete(t)
            merged += 1
        else:
            seen.setdefault(key, t)
    row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == date_str).first()
    if row:  # lengths you chose are kept; only the shifted clock times are reset
        moved = {v[0] for v in _ROUTINE_ITEMS.values()} | {"free_time_start", "leave_home_time", "back_home_time", "wake_time", "sleep_time"}
        row.overrides = {k: v for k, v in row.overrides.items() if k not in moved}
    for t in tasks:
        t.fixed, t.start_time, t.end_time = False, None, None
    db.flush()

    tl = get_day_timeline(date_str, user=user, db=db)
    walls = sorted(
        (b["start_min"], b["end_min"]) for b in tl["blocks"]
        if (not b.get("task_id") or b.get("task_status") == "done" or b.get("fixed"))
        and b["layer"] != "L2_latenight" and not b["title"].startswith("Holiday:")
    )
    sleep = [b for b in tl["blocks"] if b["layer"] == "L1_sleep"]
    cursor = max((b["end_min"] for b in sleep if b["start_min"] < 720), default=360)
    day_end = min((b["start_min"] for b in sleep if b["start_min"] >= 720), default=1440 if sleep else 1320)
    if tl["now_minutes"] is not None:
        cursor = max(cursor, -(-tl["now_minutes"] // 5) * 5)
    rest = _study_pref(db, user.id).break_minutes
    left = 0
    tomorrow = (target + timedelta(days=1)).isoformat()
    full = False
    for t in tasks:
        dur = t.duration_minutes
        at = _forward(cursor, dur, walls)
        if full or at + dur > day_end:
            full = True  # whatever does not fit before bedtime goes to tomorrow, in the same order
            left += 1
            t.scheduled_date, t.fixed, t.start_time, t.end_time = tomorrow, False, None, None
            continue
        t.fixed, t.start_time, t.end_time = True, _hhmm(at), _hhmm(at + dur)
        cursor = at + dur + rest
    db.commit()
    note = f"Day rescheduled: {len(tasks) - left} task(s) laid out again."
    if merged:
        note += f" {merged} repeated subject(s) were merged into one task."
    if left:
        note += f" {left} task(s) did not fit before bedtime and moved to tomorrow."
    return {"note": note}


def _topic_pools(db: Session, user: User, prof: Any) -> tuple[list[str], list[str]]:
    """(next chapter or revision of each subject, skill goals): what a free slot can be used for."""
    academics: list[str] = []
    states = {st.subject_id: st for st in db.query(StudentSubjectState).filter(StudentSubjectState.user_id == user.id).all()}
    for sub in sorted(_my_subjects(db, prof), key=lambda x: -int(x.priority or 5)):
        done = set((states[sub.id].completed_module_ids or []) if sub.id in states else [])
        mods = db.query(Module).filter(Module.subject_id == sub.id, Module.is_deleted == False, Module.status == "Published").order_by(Module.module_number).all()  # noqa: E712
        nxt = next((m for m in mods if m.id not in done), None)
        academics.append((f"{sub.name}: Module {nxt.module_number}" if nxt else f"Revise {sub.name}")[:200])
    skills = [k.title[:200] for k in _planning_skills(db, prof, user, today_ist())]
    return academics, skills


def _fill_blocks(db: Session, user: User, tl: dict[str, Any]) -> list[dict[str, Any]]:
    if not tl["routine_saved"] or not any(b["layer"] == "L1_sleep" for b in tl["blocks"]):
        return []  # without the student's sleep and meal times, filling would put study into the night
    prof = _get_profile(db, user)
    sp = _study_pref(db, user.id)
    target = date.fromisoformat(tl["date"])
    academics, skills = _topic_pools(db, user, prof)
    # a subject or skill the day already has a task for is not suggested again
    have = [b["title"] for b in tl["blocks"] if b.get("task_id")] + [u["title"] for u in tl["unplaced_tasks"] if u.get("title")]

    spans = [TimeBlock(b["start_min"], b["end_min"], b["title"], b["layer"], {"non_blocking": b["layer"] == "L5_calendar" and b["title"].startswith("Holiday:")}) for b in tl["blocks"]]
    unwell = any(l["kind"] == "unwell" and l["start_date"] <= tl["date"] <= (l["end_date"] or l["start_date"]) for l in tl["life_events"])
    pieces = fill_day(spans, academics, skills, target.toordinal(), sp.session_minutes, sp.break_minutes, unwell, avoid=have)
    layers = {"academic": "L7_fill_academic", "skill": "L7_fill_skill", "break": "L7_fill_break"}
    return [
        {
            **p, "layer": layers[p["fill_kind"]], "filler": True,
            "start_hhmm": min_to_hhmm(p["start_min"]), "end_hhmm": "24:00" if p["end_min"] >= 1440 else min_to_hhmm(p["end_min"]),
            "duration_min": p["end_min"] - p["start_min"],
        }
        for p in pieces
    ]


def get_day_timeline(date_str: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """DP11, DP13, DP26: Build 7-layer day timeline in IST with NOW marker and health guard."""
    prof = _get_profile(db, user)
    target = date.fromisoformat(date_str)
    sp = _study_pref(db, user.id)
    events = _all_calendar_events(db, user.id, prof)
    classes = _all_class_slots(db, user.id, prof)
    exceptions = [
        {"date_str": x.date_str, "action": x.action, "start_time": x.start_time, "end_time": x.end_time, "label": x.label}
        for x in db.query(TimetableException).filter(TimetableException.user_id == user.id, TimetableException.date_str == date_str).all()
    ]
    life_events = [
        {
            "id": l.id,
            "title": l.title,
            "kind": l.kind,
            "start_date": l.start_date,
            "end_date": l.end_date,
            "start_time": l.start_time,
            "end_time": l.end_time,
        }
        for l in db.query(LifeEvent).filter(LifeEvent.user_id == user.id).all()
        if not _is_free_time_event(l.title)
    ]
    override_row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == date_str).first()

    kind = routine_kind_for(target, events)
    routine = _routine_dict(db, user.id, kind)

    # If today's routine wasn't explicitly saved (or lacks a late bedtime override), check if the student's
    # late bedtime from yesterday's routine applies to this morning's small hours (e.g. sleeping at 00:30 AM).
    effective_routine = dict(routine)
    prev_day = target - timedelta(days=1)
    prev_iso = prev_day.isoformat()
    next_iso = (target + timedelta(days=1)).isoformat()
    late_today = _late_bedtime_min(db, user, target)
    late_next = _late_bedtime_min(db, user, target + timedelta(days=1))
    ov_dict = dict(override_row.overrides) if override_row else {}
    if not routine["saved"] and late_today > 0:
        # Preserve bare mode only if neither today nor yesterday saved a routine
        prev_rt = _routine_dict(db, user.id, routine_kind_for(prev_day, events))
        if prev_rt.get("saved"):
            effective_routine = {**prev_rt, "saved": True, "sleep_time": _hhmm(late_today)}
    elif routine["saved"] and "sleep_time" not in ov_dict and late_today > 0 and _hm(str(routine.get("sleep_time", "22:30"))) >= 240:
        ov_dict["sleep_time"] = _hhmm(late_today)

    day_info = build_day_layers(
        target_date=target,
        routine=effective_routine,
        classes=classes,
        calendar_events=events,
        life_events=life_events,
        timetable_exceptions=exceptions,
        per_day_override=ov_dict or None,
        commute_revision=sp.commute_revision,
        bare=not effective_routine["saved"],  # once the student has answered the routine questions, sleep, meals and travel are real fixed blocks
    )

    day_tasks = [
        {
            "id": t.id,
            "title": t.title,
            "kind": t.kind,
            "scheduled_date": t.scheduled_date,
            "start_time": t.start_time,
            "end_time": t.end_time,
            "duration_minutes": t.duration_minutes,
            "status": t.status,
            "pinned": t.pinned,
            "fixed": bool(t.fixed),
            "source": t.source or "manual",
            "priority_score": t.priority_score,
            "hard_deadline": t.hard_deadline,
        }
        for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == date_str).all()
    ]

    # Detect midnight continuations linking yesterday <-> today <-> tomorrow
    prev_midnight_titles = {
        t.title
        for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == prev_iso, TaskItem.end_time >= "23:59").all()
    }
    next_midnight_cont = {
        t.title: t.end_time
        for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == next_iso, TaskItem.start_time == "00:00", TaskItem.status != "done").all()
    }

    now_ist = datetime.now(IST)
    now_minutes = now_ist.hour * 60 + now_ist.minute if now_ist.date().isoformat() == date_str else None

    cap_hours, load_notes = _day_load(day_info, events, target, sp.max_study_hours_per_day)
    filled = fill_free_slots_with_tasks(
        day_info,
        day_tasks,
        best_time=sp.best_study_time,
        max_study_hours=cap_hours,
        buffer_minutes=sp.buffer_minutes,
        session_minutes=sp.session_minutes,
        break_minutes=sp.break_minutes,
        minimum_plan_mode=sp.minimum_plan_mode,
        now_min=now_minutes,
    )
    all_blocks = sorted(filled["blocks"], key=lambda b: (b.start_min, b.end_min))  # only the timetable and the student's own tasks
    plan_notes = _plan_notes(day_info, filled, sp.best_study_time, load_notes)

    return {
        "plan_notes": plan_notes,
        "routine_saved": day_info["routine_saved"],
        "break_minutes": sp.break_minutes,
        "late_bedtime_min": late_today,
        "next_day_late_bedtime_min": late_next,
        "hidden_items": list((override_row.overrides if override_row else {}).get("hidden_items") or []),
        "date": date_str,
        "now_minutes": now_minutes,
        "now_hhmm": now_ist.strftime("%H:%M") if now_minutes is not None else None,
        "total_free_minutes": day_info["total_free_minutes"],
        "used_study_minutes": filled["used_study_minutes"],
        "reserved_buffer_minutes": filled["reserved_buffer_minutes"],
        "overload_warning": filled["overload_warning"],
        "blocks": [
            {
                "start_min": b.start_min,
                "end_min": b.end_min,
                "start_hhmm": min_to_hhmm(b.start_min),
                "end_hhmm": min_to_hhmm(b.end_min),
                "duration_min": b.end_min - b.start_min,
                "title": b.title,
                "layer": b.layer,
                "task_id": b.meta.get("task", {}).get("id") if b.meta else None,
                "task_status": b.meta.get("task", {}).get("status") if b.meta else None,
                "task_kind": b.meta.get("task", {}).get("kind") if b.meta else None,
                "task_source": b.meta.get("task", {}).get("source") if b.meta else None,
                "life_event_id": b.meta.get("life_event_id") if b.meta else None,
                "event_id": b.meta.get("event_id") if b.meta else None,
                "event_scope": b.meta.get("event_scope") if b.meta else None,
                "pinned": b.meta.get("task", {}).get("pinned") if b.meta else False,
                "fixed": bool(b.meta.get("task", {}).get("fixed")) if b.meta else False,
                "continued_from_prev_day": bool(b.meta.get("task") and b.start_min == 0 and b.meta["task"].get("title") in prev_midnight_titles),
                "continues_past_midnight": bool(b.meta.get("task") and b.end_min >= 1439 and b.meta["task"].get("title") in next_midnight_cont),
                "continues_until_hhmm": next_midnight_cont.get(b.meta["task"].get("title")) if (b.meta and b.meta.get("task") and b.end_min >= 1439) else None,
            }
            for b in all_blocks
        ],
        "unplaced_tasks": filled["unplaced_tasks"],
        "lunch_is_break": any(
            x.title == "Lunch" and x.layer == "L2_routine"
            and any(c.layer == "L4_classes" and c.end_min <= x.start_min + 15 for c in all_blocks)
            and any(c.layer == "L4_classes" and c.start_min >= x.end_min - 15 for c in all_blocks)
            for x in all_blocks
        ),
        "routine_kind": kind,
        "life_events": life_events,
        "weekday": target.strftime("%A"),
        "is_holiday": day_info["is_holiday"],
        "is_weekend": day_info["is_weekend"],
        "has_classes": day_info["has_classes"],
        "in_class_period": day_info["in_class_period"],
        "class_period": day_info["class_period"],
        "day_marks": [
            {"title": ev["title"], "event_type": ev["event_type"]}
            for ev in events
            if ev["start_date"] <= date_str <= (ev.get("end_date") or ev["start_date"])
            and ev["event_type"] not in ("other",)
        ],
    }


@router.post("/roadmap/generate")
def generate_weekly_roadmap(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Retired: Lakshya no longer fills the plan with ready-made tasks. The day plan holds only what the student adds."""
    return {"generated_tasks": 0, "note": "Lakshya does not add tasks for you any more. Add your own from the Daily plan."}


HARD_LAYERS = {
    "L3_travel": "travel", "L4_classes": "class", "L5_calendar": "a calendar event", "L6_life": "something you marked busy",
    "L1_sleep": "your sleep time", "L2_routine": "your daily routine (meals, bath, free time)",
}


def _hm(s: str) -> int:
    try:
        h, m = s.split(":")
        v = int(h) * 60 + int(m)
    except Exception:
        raise HTTPException(status_code=400, detail="Times must look like 09:30")
    if not 0 <= v <= 1440:
        raise HTTPException(status_code=400, detail="Time must be between 00:00 and 24:00")
    return v


def _check_window(db: Session, user: User, date_str: str, s_m: int, e_m: int, task_id: Optional[int]) -> None:
    if e_m - s_m < 5:
        raise HTTPException(status_code=400, detail="A task needs at least 5 minutes")
    tl = get_day_timeline(date_str, user=user, db=db)
    for b in tl["blocks"]:
        if b.get("task_id") == task_id and task_id is not None:
            continue
        what = HARD_LAYERS.get(b["layer"]) if b["layer"] in EXTEND_STOPS | {"L1_sleep"} else None
        if what and b["start_min"] < e_m and s_m < b["end_min"]:
            raise HTTPException(status_code=400, detail=f"That overlaps {what} ({b['title']}, {b['start_hhmm']}-{b['end_hhmm']}). Pick a free time.")


def _plan_snapshot(user: User, db: Session, date_str: str) -> tuple[dict[int, int], set[int]]:
    tl = get_day_timeline(date_str, user=user, db=db)
    first: dict[int, int] = {}
    for b in tl["blocks"]:
        if b.get("task_id") and b.get("task_status") != "done":
            first.setdefault(b["task_id"], b["start_min"])
    return first, {u["id"] for u in tl["unplaced_tasks"] if u.get("id")}


def _ripple_note(task_id: int, before: tuple[dict[int, int], set[int]], after: tuple[dict[int, int], set[int]], lead: str) -> tuple[str, dict[str, Any]]:
    later = [k for k, v in after[0].items() if k != task_id and k in before[0] and v > before[0][k]]
    earlier = [k for k, v in after[0].items() if k != task_id and k in before[0] and v < before[0][k]]
    out = [k for k in after[1] - before[1] if k != task_id]
    back = [k for k in before[1] - after[1] if k != task_id]
    parts = [lead]
    if later:
        parts.append(f"{len(later)} task(s) pushed later.")
    if earlier:
        parts.append(f"{len(earlier)} task(s) pulled earlier.")
    if back:
        parts.append(f"{len(back)} task(s) that did not fit now fit.")
    if out:
        parts.append(f"{len(out)} task(s) no longer fit today. Move them to tomorrow if needed.")
    return " ".join(parts), {"later": later, "earlier": earlier, "no_longer_fit": out, "now_fit": back}


EXTEND_STOPS = {"L4_classes", "L5_calendar", "L6_life"}  # meals, bath, travel and sleep move out of the way


def _task_span(tl: dict[str, Any], task_id: int) -> Optional[tuple[int, int, int, int]]:
    """(first start, last end, number of chunks, minutes actually studied) of a not-done task as the timeline shows it."""
    bs = [b for b in tl["blocks"] if b.get("task_id") == task_id and b.get("task_status") != "done"]
    if not bs:
        return None
    return min(b["start_min"] for b in bs), max(b["end_min"] for b in bs), len(bs), sum(b["end_min"] - b["start_min"] for b in bs)


def _flow_day(db: Session, user: User, date_str: str, key: Any, s_m: int, e_m: int) -> str:
    """Put one block (a task id, or a routine / travel title) at s_m-e_m and postpone or prepone all the others."""
    if e_m - s_m < 5:
        raise HTTPException(status_code=400, detail="A block needs at least 5 minutes")
    tl = get_day_timeline(date_str, user=user, db=db)
    now = tl["now_minutes"]
    items: dict[Any, tuple[int, int]] = {}
    mins: dict[int, int] = {}
    walls: list[tuple[int, int]] = []
    for b in tl["blocks"]:
        tid, span = b.get("task_id"), (b["start_min"], b["end_min"])
        if span[1] == 1439:  # midnight is saved as 23:59
            span = (span[0], 1440)
        name = tid or b["title"]
        movable = (tid and b.get("task_status") != "done") or (b["layer"] == "L2_routine" and b["title"] != "Wake up") or b["layer"] == "L3_travel"
        if movable and (name == key or now is None or span[1] > now):
            if tid:  # a task split around a meal is joined back into one piece
                mins[tid] = mins.get(tid, 0) + span[1] - span[0]
                start = min(span[0], items[tid][0]) if tid in items else span[0]
                items[tid] = (start, start + mins[tid])
            else:
                items[name] = span
        elif tid or b["layer"] in ("L4_classes", "L6_life") or (b["layer"] == "L5_calendar" and not b["title"].startswith("Holiday:")):
            walls.append(span)
    old = items.get(key, (s_m, e_m))
    items[key] = old
    # a lunch that is already inside class hours is a break there: leave it where it is
    for name in [n for n, (a, z) in items.items() if n != key and not isinstance(n, int) and any(a < v and u < z for u, v in walls)]:
        del items[name]
    for a, b in walls:  # dropping a block onto a class is refused; stretching into one slides the block the other way
        if s_m >= a and e_m <= b:
            raise HTTPException(status_code=400, detail="That time is taken by a class, exam, busy event or finished task.")
    floor = 0 if now is None else min(now, old[0], s_m)
    # An edit is never refused for lack of room: the day's last tasks go to tomorrow. Only when the block itself
    # cannot be that long (classes on both sides, midnight) is it made as long as fits.
    dur = e_m - s_m
    while dur > 5 and fit({key: old}, key, s_m, s_m + dur, walls, floor) is None:
        dur -= 5
    extra = "" if dur == e_m - s_m else f" Only {dur} min fits there."
    e_m = s_m + dur
    bumped: list[int] = []
    out = fit(items, key, s_m, e_m, walls, floor)
    while out is None:
        later = [k for k in items if isinstance(k, int) and k != key]
        if not later:
            raise HTTPException(status_code=400, detail="Meals and travel already fill the rest of this day. Shorten one of them first.")
        last = max(later, key=lambda k: items[k])
        del items[last]
        bumped.append(last)
        out = fit(items, key, s_m, e_m, walls, floor)
    for tid in bumped:
        t = db.query(TaskItem).filter(TaskItem.id == tid, TaskItem.user_id == user.id).first()
        t.scheduled_date = (date.fromisoformat(date_str) + timedelta(days=1)).isoformat()
        t.fixed, t.start_time, t.end_time = False, None, None
        extra += f" {t.title} moved to tomorrow."

    row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == date_str).first()
    ov = dict(row.overrides) if row else {}
    changed = {k: v for k, v in out.items() if k == key or v != items[k]}
    for name, (a, b) in changed.items():
        if isinstance(name, int):
            continue
        if name in _ROUTINE_ITEMS or name == "Free time":
            start_key, mins_key = _ROUTINE_ITEMS[name][:2] if name in _ROUTINE_ITEMS else ("free_time_start", "free_time_mins")
            ov[start_key], ov[mins_key] = _hhmm(a), b - a
        elif name == "Travel to college":
            ov["leave_home_time"], ov["travel_to_mins"] = _hhmm(a), b - a
        elif name == "Travel home":
            ov["back_home_time"], ov["travel_from_mins"] = _hhmm(b), b - a
    for b in tl["blocks"]:  # sleep gives way
        if b["layer"] != "L1_sleep":
            continue
        first = min(a for a, _ in out.values())
        last = max(z for _, z in out.values())
        if b["start_min"] < 720 and first < b["end_min"]:
            ov["wake_time"] = _hhmm(first)
        if b["start_min"] >= 720 and last > b["start_min"]:
            ov["sleep_time"] = _hhmm(min(last, 1439))
    if ov:
        if row:
            row.overrides = ov
        else:
            db.add(PerDayOverride(user_id=user.id, date_str=date_str, overrides=ov))

    def put(tid: int) -> None:
        t = db.query(TaskItem).filter(TaskItem.id == tid, TaskItem.user_id == user.id).first()
        a, b = out[tid]
        t.fixed, t.start_time, t.end_time, t.duration_minutes = True, _hhmm(a), _hhmm(b), b - a

    for name in changed:
        if isinstance(name, int):
            put(name)
    db.flush()
    # automatic tasks must not drift elsewhere because of this edit
    for _ in range(2):
        now_tl = get_day_timeline(date_str, user=user, db=db)
        for tid in [k for k in out if isinstance(k, int)]:
            span = _task_span(now_tl, tid)
            if not span or (span[0], span[1]) != (out[tid][0], min(out[tid][1], span[1] if out[tid][1] == 1440 else out[tid][1])):
                put(tid)
        db.flush()
    return extra


SOFT_LAYERS = {"L2_routine", "L3_travel", "L1_sleep"}  # meals, bath, travel and bedtime give way to a task stretched into them


def _free_gaps(lo: int, hi: int, taken: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out, cur = [], lo
    for a, b in sorted(taken):
        if b <= cur or a >= hi:
            continue
        if a > cur:
            out.append((cur, a))
        cur = max(cur, b)
    if cur < hi:
        out.append((cur, hi))
    return [(a, b) for a, b in out if b > a]


def _extra_tasks_for(db: Session, user: User, date_str: str, gaps: list[tuple[int, int]], have: set[str], rest: int) -> list[str]:
    """Time that a shortened task gave back is not left empty: a task waiting for tomorrow comes forward if it fits,
    otherwise a new study task is made, always on a subject or skill that the day does not have yet."""
    notes: list[str] = []
    prof = _get_profile(db, user)
    academics, skills = _topic_pools(db, user, prof)
    pool: list[tuple[str, str]] = []
    for i in range(max(len(academics), len(skills))):  # a subject, then a skill, then the next subject...
        if i < len(academics):
            pool.append(("academic", academics[i]))
        if i < len(skills):
            pool.append(("learning", skills[i]))
    nxt = (date.fromisoformat(date_str) + timedelta(days=1)).isoformat()
    waiting = sorted(
        db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == nxt, TaskItem.status == "pending", TaskItem.fixed == False, TaskItem.source == "ai").all(),  # noqa: E712
        key=lambda x: (-float(x.priority_score or 0), x.id),
    )
    for a, b in gaps:
        pos = a
        while b - pos >= auto_planner.MIN_SESSION:
            room = b - pos
            pull = next((x for x in waiting if topic_key(x.title) not in have and int(x.duration_minutes) <= room), None)
            if pull:
                waiting.remove(pull)
                dur = int(pull.duration_minutes)
                pull.scheduled_date, pull.fixed, pull.start_time, pull.end_time = date_str, True, _hhmm(pos), _hhmm(pos + dur)
                have.add(topic_key(pull.title))
                notes.append(f"{pull.title} came forward from tomorrow.")
            else:
                pick = next(((k, x) for k, x in pool if topic_key(x) not in have), None)
                if not pick:
                    break
                kind, title = pick
                dur = min(room, 90) // 5 * 5
                db.add(TaskItem(
                    user_id=user.id, title=title, kind=kind, scheduled_date=date_str, duration_minutes=dur, fixed=True,
                    start_time=_hhmm(pos), end_time=_hhmm(pos + dur), source="ai", priority_score=auto_planner.AI_PRIORITY["academic" if kind == "academic" else "skill"],
                ))
                have.add(topic_key(title))
                notes.append(f"{title} ({dur} min) was added in the time that became free.")
            pos += dur + rest
    return notes


def _resize_day(db: Session, user: User, t: TaskItem, ns: int, ne: int) -> Optional[str]:
    """Stretch or shrink one task, and nothing else moves by surprise.

    * Longer: tasks after it are pushed later, only as far as they must be. Whatever no longer fits before bedtime
      goes to the start of tomorrow, in the same order.
    * Shorter: nothing after it is pulled forward. The time it gave back is filled with extra study (see _extra_tasks_for).
    * Every task is saved at an exact time, so reopening or refreshing the day shows exactly what was just done.
    Returns the note, or None when the new window needs a meal or travel to move (the older flow handles that)."""
    date_str = t.scheduled_date
    tl = get_day_timeline(date_str, user=user, db=db)
    now = tl["now_minutes"]
    rows = [x for x in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == date_str).all() if x.status not in ("done", "skipped")]
    cont = {x.id for x in rows if x.fixed and x.start_time == "00:00" and x.id != t.id}  # carried over from last night: a wall
    by_id = {x.id: x for x in rows}
    walls: list[tuple[int, int, str]] = []
    for b in tl["blocks"]:
        tid = b.get("task_id")
        if (tid and tid not in cont and b.get("task_status") != "done") or b["layer"] == "L2_latenight" or b["title"].startswith("Holiday:"):
            continue
        walls.append((b["start_min"], b["end_min"], b["layer"]))
    walls.sort()
    spans = {k: sp for k in by_id if k not in cont and (sp := _task_span(tl, k))}
    if t.id not in spans:
        return None
    s0, e0, chunks, mins = spans[t.id]
    if chunks > 1 and not t.fixed:
        e0 = s0 + mins

    for a, b, layer in walls:  # classes, exams, busy events, sleep and finished tasks are hard stops
        if layer not in SOFT_LAYERS and a < ne and ns < b:
            if a <= ns:
                ns = b
            else:
                ne = a
    if ne - ns < 5:
        raise HTTPException(status_code=400, detail="There is no free time there: a class, event or finished task is in the way.")
    if any(a < ne and ns < b for a, b, layer in walls if layer in SOFT_LAYERS):
        return None
    all_walls = [(a, b) for a, b, _ in walls]
    sleeps = [b for b in tl["blocks"] if b["layer"] == "L1_sleep"]
    day_end = min((b["start_min"] for b in sleeps if b["start_min"] >= 720), default=1440 if sleeps else 1320)
    rest = _study_pref(db, user.id).break_minutes

    order = sorted((k for k in spans if k != t.id), key=lambda k: spans[k][0])
    before = [k for k in order if spans[k][0] < s0]
    after = [k for k in order if spans[k][0] >= s0]
    new_span: dict[int, tuple[int, int]] = {t.id: (ns, ne)}

    def put(task: TaskItem, a: int, b: int) -> None:
        task.fixed, task.start_time, task.end_time, task.duration_minutes = True, _hhmm(a), _hhmm(b), b - a

    wake = max((b["end_min"] for b in sleeps if b["start_min"] < 720), default=0)
    floor = max(wake, ((now + 4) // 5) * 5) if now is not None else wake
    limit, prev_start = ns, s0
    for k in reversed(before):  # starting earlier: the tasks before it are preponed, only as far as they must be
        a, b, ch, _m = spans[k]
        dur = (b - a) if ch == 1 else int(by_id[k].duration_minutes)
        gap = prev_start - b
        end = min(b, limit - (rest if gap >= rest else 0))
        prev_start = a
        if end >= b and ch == 1:
            new_span[k] = (a, b)
            by_id[k].fixed, by_id[k].start_time, by_id[k].end_time = True, _hhmm(a), _hhmm(b)
            limit = a
            continue
        if end >= b:
            new_span[k] = (a, b)
            limit = a
            continue
        end = _backward(end, dur, all_walls)
        if end - dur < floor:
            return None  # no room above it: the older flow decides what gives way
        put(by_id[k], end - dur, end)
        new_span[k] = (end - dur, end)
        limit = end - dur
    put(t, ns, ne)

    cursor, prev_old_end, overflow = ne, e0, False
    tomorrow = (date.fromisoformat(date_str) + timedelta(days=1)).isoformat()
    bumped: list[str] = []
    for k in after:
        a, b, ch, m = spans[k]
        task = by_id[k]
        dur = (b - a) if ch == 1 else int(task.duration_minutes)
        gap = a - prev_old_end
        prev_old_end = b
        want = max(a, cursor + (rest if gap >= rest else 0))
        if ch > 1 and want == a and not overflow:  # a task split around a meal that nothing pushes is left alone
            new_span[k] = (a, b)
            cursor = b
            continue
        at = _forward(want, dur, all_walls)
        if overflow or at + dur > day_end:
            overflow = True
            task.scheduled_date, task.fixed, task.start_time, task.end_time = tomorrow, False, None, None
            bumped.append(task.title)
            continue
        put(task, at, at + dur)
        new_span[k] = (at, at + dur)
        cursor = at + dur

    parts: list[str] = []
    if bumped:
        parts.append(f"Moved to tomorrow because today ran out of time: {', '.join(bumped[:3])}" + (f" and {len(bumped) - 3} more." if len(bumped) > 3 else "."))
    freed = _free_gaps(s0, e0, [(a, b) for a, b, _ in walls] + list(new_span.values()))
    freed = [(max(a, ((now + 4) // 5) * 5) if now is not None else a, b) for a, b in freed]
    freed = [(a, b) for a, b in freed if b - a >= auto_planner.MIN_SESSION]
    db.flush()
    if freed:
        have = {topic_key(x.title) for x in by_id.values() if x.scheduled_date == date_str}
        parts += _extra_tasks_for(db, user, date_str, freed, have, rest)
    db.flush()
    return " ".join(parts)


def _apply_window(db: Session, user: User, t: TaskItem, s_m: int, e_m: int, lead: str) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Put t at s_m-e_m and make every other task follow: fixed ones are pushed or pulled, the rest flow by themselves."""
    if e_m - s_m < 5:
        raise HTTPException(status_code=400, detail="A task needs at least 5 minutes")
    tl0 = get_day_timeline(t.scheduled_date, user=user, db=db)
    span = _task_span(tl0, t.id)
    before = _plan_snapshot(user, db, t.scheduled_date)
    prev = {"start_time": t.start_time if t.fixed else None, "end_time": t.end_time if t.fixed else None, "fixed": bool(t.fixed), "duration_minutes": t.duration_minutes}
    cur_len = (span[3] if span[2] > 1 and not t.fixed else span[1] - span[0]) if span else None
    extra = None
    if cur_len is not None and e_m - s_m != cur_len:  # stretched or shrunk: only the tasks after it are postponed, nothing else jumps around
        extra = _resize_day(db, user, t, s_m, e_m)
        if extra is not None:
            extra = " " + extra if extra else ""
    if extra is None:
        extra = _flow_day(db, user, t.scheduled_date, t.id, s_m, e_m)
    lead = f"{t.title} is now {t.start_time}-{t.end_time} ({t.duration_minutes} min).{extra}"
    note, shifts = _ripple_note(t.id, before, _plan_snapshot(user, db, t.scheduled_date), lead)
    return note, shifts, prev


@router.post("/tasks")
def create_task(req: CreateTaskReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    date_str = req.scheduled_date or today_ist().isoformat()
    fixed = bool(req.start_time and req.end_time)
    dur = req.duration_minutes
    before = _plan_snapshot(user, db, date_str)
    over = 0
    if fixed:
        s_m, e_m = _hm(req.start_time), _hm(req.end_time)
        if 0 < e_m <= s_m:  # e.g. 23:00 to 00:30: the part after midnight goes to the next day (up to bedtime)
            over, e_m = e_m, 1440
        _check_window(db, user, date_str, s_m, e_m, None)
        dur = e_m - s_m
    t = TaskItem(
        user_id=user.id,
        title=req.title.strip(),
        kind=req.kind,
        scheduled_date=date_str,
        duration_minutes=dur,
        hard_deadline=req.hard_deadline,
        priority_score=7.0,
        fixed=fixed,
        start_time=_hhmm(s_m) if fixed else None,
        end_time=_hhmm(e_m) if fixed else None,
    )
    db.add(t)
    db.flush()
    note = "Task added."
    shifts: dict[str, Any] = {}
    if fixed:
        extra = _flow_day(db, user, date_str, t.id, s_m, e_m)
        note, shifts = _ripple_note(t.id, before, _plan_snapshot(user, db, date_str), f"Added at {t.start_time}-{t.end_time}.{extra}")
        if over > 0:
            note += _carry_task_past_midnight(db, user, t, over, incremental=False)
    else:
        note, shifts = _ripple_note(t.id, before, _plan_snapshot(user, db, date_str), "Task added.")
    db.commit()
    db.refresh(t)
    prompt = _build_adaptive_prompt(db, user, date_str, changed_task_id=t.id)
    return {"id": t.id, "title": t.title, "note": note, **shifts, "adaptive_prompt": prompt}


@router.delete("/tasks")
def clear_my_tasks(date_str: Optional[str] = None, include_done: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove every task (one day, or all days). Finished tasks stay as history unless include_done is set. The college timetable is never touched."""
    q = db.query(TaskItem).filter(TaskItem.user_id == user.id)
    if not include_done:
        q = q.filter(TaskItem.status != "done")
    if date_str:
        q = q.filter(TaskItem.scheduled_date == date_str)
    n = q.delete(synchronize_session=False)
    db.commit()
    return {"removed": n}


@router.put("/tasks/{task_id}")
def edit_task(task_id: int, req: EditTaskReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Rename a task or change what kind it is. A task the AI planner made becomes the student's own, so a re-plan keeps it."""
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    old_title = t.title
    old_date = t.scheduled_date
    if req.title is not None:
        title = req.title.strip()
        if not title:
            raise HTTPException(status_code=400, detail="A task needs a name")
        t.title = title
    if req.kind is not None:
        t.kind = req.kind
    if req.duration_minutes is not None and req.duration_minutes != t.duration_minutes:
        t.duration_minutes = req.duration_minutes
        if t.fixed and t.start_time:
            t.end_time = _hhmm(min(1439, _hm(t.start_time) + t.duration_minutes))
            if _hm(t.start_time) + t.duration_minutes < 1439:
                _remove_midnight_continuation(db, user, old_date, old_title)
    if req.scheduled_date and req.scheduled_date != t.scheduled_date:
        try:
            date.fromisoformat(req.scheduled_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Bad date")
        _remove_midnight_continuation(db, user, old_date, old_title)
        t.scheduled_date = req.scheduled_date
        t.fixed, t.start_time, t.end_time = False, None, None  # a new day: Lakshya finds the time again
    t.source = "manual"
    db.commit()
    prompt = _build_adaptive_prompt(db, user, t.scheduled_date, changed_task_id=t.id)
    return {"id": t.id, "title": t.title, "kind": t.kind, "duration_minutes": t.duration_minutes, "scheduled_date": t.scheduled_date, "note": "Task updated.", "adaptive_prompt": prompt}


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove one task. Tasks that were pushed later because of it flow back earlier by themselves."""
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    date_str, title = t.scheduled_date, t.title
    before = _plan_snapshot(user, db, date_str)
    _remove_midnight_continuation(db, user, date_str, title)
    db.delete(t)
    db.flush()
    note, shifts = _ripple_note(task_id, before, _plan_snapshot(user, db, date_str), f"{title} removed.")
    db.commit()
    return {"removed": 1, "title": title, "note": note, **shifts}


@router.put("/tasks/{task_id}/window")
def set_task_window(task_id: int, req: TaskWindowReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Move or resize a task on the day wheel. It stays exactly there; later tasks are pushed later (or pulled earlier) around it."""
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    if t.status == "done":
        raise HTTPException(status_code=400, detail="This task is already done. Undo it first to move it.")
    s_m, e_m = _hm(req.start_time), _hm(req.end_time)
    over = 0
    if 0 < e_m <= s_m:  # runs past midnight: the rest carries on the next day, up to bedtime
        over, e_m = e_m, 1440
    note, shifts, prev = _apply_window(db, user, t, s_m, e_m, f"{t.title} now {_hhmm(s_m)}-{_hhmm(e_m)}.")
    if over > 0 and t.end_time >= "23:59":
        note += _carry_task_past_midnight(db, user, t, over, incremental=False)
    elif e_m < 1439:
        _remove_midnight_continuation(db, user, t.scheduled_date, t.title)
    db.commit()
    prompt = _build_adaptive_prompt(db, user, t.scheduled_date, changed_task_id=t.id)
    return {"id": t.id, "note": note, "previous": prev, **shifts, "adaptive_prompt": prompt}


@router.put("/tasks/{task_id}/unfix")
def unfix_task_window(task_id: int, req: UnfixReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Let Lakshya place the task automatically again (optionally restoring its earlier length)."""
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    before = _plan_snapshot(user, db, t.scheduled_date)
    _remove_midnight_continuation(db, user, t.scheduled_date, t.title)
    t.fixed = False
    if t.status != "done":
        t.start_time = t.end_time = None
    if req.duration_minutes:
        t.duration_minutes = req.duration_minutes
    db.flush()
    note, shifts = _ripple_note(t.id, before, _plan_snapshot(user, db, t.scheduled_date), f"{t.title} is placed automatically again.")
    db.commit()
    return {"id": t.id, "note": note, **shifts}


def _hhmm(m: int) -> str:
    m = max(0, min(1439, int(m)))
    return f"{m // 60:02d}:{m % 60:02d}"


@router.put("/tasks/{task_id}/checkin")
def checkin_task(task_id: int, req: CheckinReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Check in Done, Partial, Missed, Skipped or back to pending.

    Done records when the task really ran (start = its slot start, end = now if finished early). The day is then
    rebuilt around it, so the next task starts right after instead of waiting for its old slot."""
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    moved_note = None
    if req.status == "done":
        tl = get_day_timeline(t.scheduled_date, user=user, db=db)
        mine = [b for b in tl["blocks"] if b.get("task_id") == t.id]
        now_m = tl["now_minutes"]
        if mine:
            s_m, planned_end = mine[0]["start_min"], mine[-1]["end_min"]
            if req.actual_minutes:
                e_m = s_m + req.actual_minutes
            elif now_m is None:
                e_m = planned_end  # a past or future day: keep the plan as it was
            elif now_m < s_m:  # done ahead of its slot: it took the time just before now
                dur = mine[-1]["end_min"] - s_m
                s_m, e_m = max(0, now_m - dur), now_m
            else:  # finished early: the slot ends now; an overrun is capped at the plan
                e_m = min(now_m, planned_end)
            e_m = max(e_m, s_m + 5)
            t.start_time, t.end_time = _hhmm(s_m), _hhmm(min(e_m, 1439))
            t.actual_minutes = req.actual_minutes or (e_m - s_m)
            saved = planned_end - e_m
            if saved >= 5:
                moved_note = f"Finished {saved} min early. The next task now starts earlier."
                _remove_midnight_continuation(db, user, t.scheduled_date, t.title)
        t.status = "done"
    elif req.status == "pending":  # undo a mistaken Done
        t.status, t.start_time, t.end_time, t.actual_minutes, t.fixed = "pending", None, None, None, False
    else:
        t.status = req.status
        if req.status == "skipped":
            _remove_midnight_continuation(db, user, t.scheduled_date, t.title)
        if req.actual_minutes is not None:
            t.actual_minutes = req.actual_minutes
        if req.status == "missed":
            next_day = (date.fromisoformat(t.scheduled_date) + timedelta(days=1)).isoformat()
            if t.hard_deadline and next_day > t.hard_deadline:
                moved_note = f"Warning: cannot push past hard deadline {t.hard_deadline}."
            else:
                t.scheduled_date = next_day
                t.fixed, t.start_time, t.end_time = False, None, None
                t.status = "pending"
                moved_note = f"Moved to {next_day} by priority."
    db.commit()
    return {"id": t.id, "status": t.status, "scheduled_date": t.scheduled_date, "start_time": t.start_time, "end_time": t.end_time, "note": moved_note}


@router.put("/tasks/{task_id}/pin")
def toggle_pin_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    t.pinned = not t.pinned
    db.commit()
    return {"id": t.id, "pinned": t.pinned}


def _late_bedtime_min(db: Session, user: User, d: date) -> int:
    """Minutes after midnight at which the student goes to bed on the night that ends on date d (0 = bedtime is before midnight)."""
    events = _all_calendar_events(db, user.id, _get_profile(db, user))
    row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == d.isoformat()).first()
    r = _routine_dict(db, user.id, routine_kind_for(d, events))
    if row and (row.overrides or {}).get("sleep_time"):
        merged = {**r, **row.overrides}
        sleep, wake = _hm(str(merged.get("sleep_time", "22:30"))), _hm(str(merged.get("wake_time", "06:30")))
        return sleep if 0 < sleep < 240 and sleep < wake else 0
    if r.get("saved"):
        merged = {**r, **(row.overrides if row else {})}
        sleep, wake = _hm(str(merged.get("sleep_time", "22:30"))), _hm(str(merged.get("wake_time", "06:30")))
        if 0 < sleep < 240 and sleep < wake:
            return sleep
        return 0
    # Fallback: if d's routine kind (e.g. weekend) wasn't saved yet, check yesterday's bedtime (e.g. college night -> Saturday morning 00:30 AM)
    prev = d - timedelta(days=1)
    prev_row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == prev.isoformat()).first()
    prev_r = _routine_dict(db, user.id, routine_kind_for(prev, events))
    if prev_row and (prev_row.overrides or {}).get("sleep_time"):
        merged = {**prev_r, **prev_row.overrides}
        sleep, wake = _hm(str(merged.get("sleep_time", "22:30"))), _hm(str(merged.get("wake_time", "06:30")))
        return sleep if 0 < sleep < 240 and sleep < wake else 0
    if prev_r.get("saved"):
        sleep, wake = _hm(str(prev_r.get("sleep_time", "22:30"))), _hm(str(prev_r.get("wake_time", "06:30")))
        return sleep if 0 < sleep < 240 and sleep < wake else 0
    return 0


def _remove_midnight_continuation(db: Session, user: User, date_str: str, title: str) -> None:
    nxt = (date.fromisoformat(date_str) + timedelta(days=1)).isoformat()
    cont = db.query(TaskItem).filter(
        TaskItem.user_id == user.id, TaskItem.scheduled_date == nxt, TaskItem.title == title,
        TaskItem.start_time == "00:00", TaskItem.status != "done",
    ).first()
    if cont:
        db.delete(cont)
        db.flush()


def _carry_task_past_midnight(db: Session, user: User, t: TaskItem, over: int, incremental: bool = True) -> str:
    """A task that reaches 24:00 carries on after midnight, up to a late bedtime (e.g. 00:30). The rest of it becomes the
    first part of the next day, so the student can finish what they started the evening before."""
    nxt = date.fromisoformat(t.scheduled_date) + timedelta(days=1)
    late = _late_bedtime_min(db, user, nxt)
    if late <= 0:
        return " It stops at midnight because your bedtime is before 24:00."
    cont = db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == nxt.isoformat(), TaskItem.title == t.title, TaskItem.start_time == "00:00", TaskItem.status != "done").first()
    already = int(cont.duration_minutes or 0) if cont else 0  # the student keeps pressing extend: the carried part grows
    if incremental:
        over += already
    mins = min(over, late)
    if mins < 5:
        return f" Your bedtime is {_hhmm(late)}, so there is no time left after midnight."
    try:
        _check_window(db, user, nxt.isoformat(), 0, mins, cont.id if cont else None)
    except HTTPException as e:
        return f" It stops at midnight: {e.detail}"
    if cont:
        cont.duration_minutes, cont.end_time, cont.fixed = mins, _hhmm(mins), True
    else:
        db.add(TaskItem(user_id=user.id, title=t.title, kind=t.kind, scheduled_date=nxt.isoformat(), duration_minutes=mins, hard_deadline=t.hard_deadline,
                        priority_score=t.priority_score, fixed=True, start_time="00:00", end_time=_hhmm(mins), source=t.source or "manual"))
    left = over - mins
    tail = f" {left} min did not fit before bedtime." if left > 0 else ""
    return f" It carries on after midnight until {_hhmm(mins)} (your bedtime is {_hhmm(late)}).{tail}"


@router.post("/tasks/{task_id}/extend")
def extend_task_time(task_id: int, req: ExtendTaskReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Give a task more time from either start or end. Later/earlier tasks slide cleanly; overflow triggers adaptive prompt."""
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    if t.status == "done":
        raise HTTPException(status_code=400, detail="This task is already done. Undo it first to give it more time.")

    tl_now = get_day_timeline(t.scheduled_date, user=user, db=db)
    span = _task_span(tl_now, t.id)
    if span:
        s0, e0, chunks, mins = span
        if req.side == "end" and req.extra_minutes > 0 and e0 >= 1439:
            e0 = 1440  # a task saved as ending 23:59 reaches midnight
        x = req.extra_minutes
        if chunks > 1 and not t.fixed:
            e0 = s0 + mins
        ns, ne = (s0 - x, e0) if req.side == "start" else (s0, e0 + x)
        limit = ""
        over = (ne - 1440) if (req.side == "end" and x > 0 and not limit) else 0  # time that runs past midnight
        ns, ne = max(0, ns), min(1440, ne)
        if ne - ns < 5:
            ns, ne = (e0 - 5, e0) if req.side == "start" else (s0, s0 + 5)
        if ne - ns > 480:
            ns, ne = (ne - 480, ne) if req.side == "start" else (ns, ns + 480)
        if (ns, ne) == (s0, e0) and not (chunks > 1 and not t.fixed) and over <= 0:
            return {"id": t.id, "duration_minutes": e0 - s0, "shifted": 0, "no_longer_fit": [], "note": f"No change: {'it already stops at ' + limit if limit else 'a task is between 5 minutes and 8 hours'}."}
        what = "start" if req.side == "start" else "end"
        lead = f"{t.title}: {what} moved to {_hhmm(ns) if what == 'start' else _hhmm(ne)} ({ne - ns} min now)."
        if limit:
            lead += f" It stops at {limit}."
        if (ns, ne) == (s0, e0):  # already at 24:00: nothing to move today, only the carry-over below
            note, shifts = lead, {"later": [], "earlier": [], "no_longer_fit": []}
        else:
            note, shifts, _prev = _apply_window(db, user, t, ns, ne, lead)
            ns, ne = (_hm(t.start_time), _hm(t.end_time)) if t.start_time and t.end_time else (ns, ne)
        if over > 0 and (not t.fixed or t.end_time >= "23:59"):
            note += _carry_task_past_midnight(db, user, t, over, incremental=True)
        elif ne < 1439:
            _remove_midnight_continuation(db, user, t.scheduled_date, t.title)
        db.commit()
        prompt = _build_adaptive_prompt(db, user, t.scheduled_date, changed_task_id=t.id)
        return {"id": t.id, "duration_minutes": ne - ns, "shifted": len(shifts["later"]) + len(shifts["earlier"]), "no_longer_fit": shifts["no_longer_fit"], "note": note, "adaptive_prompt": prompt}

    def starts() -> tuple[dict[int, str], set[int]]:
        tl = get_day_timeline(t.scheduled_date, user=user, db=db)
        first: dict[int, str] = {}
        for b in tl["blocks"]:
            if b.get("task_id") and b.get("task_status") != "done":
                first.setdefault(b["task_id"], b["start_hhmm"])
        return first, {u["id"] for u in tl["unplaced_tasks"] if u.get("id")}

    before, before_unplaced = starts()
    old_dur = t.duration_minutes
    t.duration_minutes = max(5, min(480, t.duration_minutes + req.extra_minutes))
    if t.fixed and t.start_time:
        t.end_time = _hhmm(min(1439, _hm(t.start_time) + t.duration_minutes))
    db.flush()
    after, after_unplaced = starts()
    db.commit()
    shifted = sum(1 for k, v in after.items() if k != t.id and before.get(k) not in (None, v))
    newly_out = [u for u in after_unplaced - before_unplaced if u != t.id]
    change = t.duration_minutes - old_dur
    if change == 0:
        note = "No change: a task needs at least 5 minutes." if req.extra_minutes < 0 else "No change: a task can be at most 8 hours."
    elif change > 0:
        note = f"Added {change} min."
    else:
        note = f"Reduced by {-change} min."
    if shifted:
        note += f" {shifted} later task(s) moved."
    if newly_out:
        note += f" {len(newly_out)} task(s) no longer fit today. Choose which tasks to keep or reschedule."
    prompt = _build_adaptive_prompt(db, user, t.scheduled_date, changed_task_id=t.id)
    return {"id": t.id, "duration_minutes": t.duration_minutes, "shifted": shifted, "no_longer_fit": newly_out, "note": note, "adaptive_prompt": prompt}


@router.post("/tasks/{task_id}/move")
def move_task_slot(task_id: int, req: MoveTaskReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    if req.to_date != t.scheduled_date:
        t.fixed, t.start_time, t.end_time = False, None, None  # a new day: let the planner place it
    t.scheduled_date = req.to_date
    if req.to_start_time:
        t.start_time = req.to_start_time
    db.commit()
    return {"id": t.id, "scheduled_date": t.scheduled_date}


# --- Life Events, Preview & Confirm Reschedule, Undo (DP16, DP17, DP22, DP23, DP27) ---

def _exception_dicts(db: Session, user_id: int) -> list[dict[str, Any]]:
    return [
        {"date_str": x.date_str, "action": x.action, "start_time": x.start_time, "end_time": x.end_time, "label": x.label}
        for x in db.query(TimetableException).filter(TimetableException.user_id == user_id).all()
    ]


def _life_event_dicts(db: Session, user_id: int) -> list[dict[str, Any]]:
    return [
        {"id": l.id, "title": l.title, "kind": l.kind, "start_date": l.start_date, "end_date": l.end_date, "start_time": l.start_time, "end_time": l.end_time}
        for l in db.query(LifeEvent).filter(LifeEvent.user_id == user_id).all()
        if not _is_free_time_event(l.title)
    ]


def _build_adaptive_prompt(
    db: Session,
    user: User,
    date_str: str,
    changed_task_id: Optional[int] = None,
    horizon: int = 7,
) -> dict[str, Any]:
    """Check if `date_str` has unplaced tasks or overload after a task add/change/resize.
    If so, find candidate slots across the next `horizon` days and ask the student WHICH tasks to keep vs move/shorten/skip."""
    tl = get_day_timeline(date_str, user=user, db=db)
    unplaced_ids = {u["id"] for u in tl.get("unplaced_tasks", []) if u.get("id")}
    if not unplaced_ids and not tl.get("overload_warning"):
        return {"needed": False, "date_str": date_str, "tasks": []}

    prof = _get_profile(db, user)
    sp = _study_pref(db, user.id)
    events = _all_calendar_events(db, user.id, prof)
    classes = _all_class_slots(db, user.id, prof)
    life = _life_event_dicts(db, user.id)
    exc = _exception_dicts(db, user.id)

    day_tasks = (
        db.query(TaskItem)
        .filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == date_str, TaskItem.status.in_(["pending", "partial"]))
        .order_by(TaskItem.priority_score.desc(), TaskItem.id)
        .all()
    )
    if not day_tasks:
        return {"needed": False, "date_str": date_str, "tasks": []}

    # Find the earliest upcoming day with room for a moved task
    start_d = date.fromisoformat(date_str)
    future_info: list[tuple[str, dict[str, Any], int]] = []
    for i in range(1, horizon + 1):
        d = start_d + timedelta(days=i)
        ds = d.isoformat()
        kind = routine_kind_for(d, events)
        rt = _routine_dict(db, user.id, kind)
        ov_row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == ds).first()
        di = build_day_layers(d, rt, classes, events, life, [x for x in exc if x["date_str"] == ds], ov_row.overrides if ov_row else None, sp.commute_revision, bare=not rt["saved"])
        existing = [
            {
                "id": t.id, "title": t.title, "kind": t.kind, "scheduled_date": t.scheduled_date,
                "start_time": t.start_time, "end_time": t.end_time, "duration_minutes": t.duration_minutes,
                "status": t.status, "pinned": t.pinned, "fixed": bool(t.fixed), "priority_score": t.priority_score,
            }
            for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == ds, TaskItem.status != "skipped").all()
        ]
        cap_hours, _ = _day_load(di, events, d, sp.max_study_hours_per_day)
        filled = fill_free_slots_with_tasks(
            di, existing, max_study_hours=cap_hours, buffer_minutes=sp.buffer_minutes,
            session_minutes=sp.session_minutes, break_minutes=sp.break_minutes,
            minimum_plan_mode=sp.minimum_plan_mode, best_time=sp.best_study_time,
        )
        room = max(0, int(cap_hours * 60) - filled["used_study_minutes"])
        room = min(room, max(0, di["total_free_minutes"] - sp.buffer_minutes - filled["used_study_minutes"]))
        future_info.append((ds, di, room))

    placed_map = {b["task_id"]: (b["start_hhmm"], b["end_hhmm"]) for b in tl["blocks"] if b.get("task_id")}
    rows: list[dict[str, Any]] = []
    for t in day_tasks:
        fits = t.id not in unplaced_ids and t.id in placed_map
        sug_date: Optional[str] = None
        for ds, _, room in future_info:
            if t.hard_deadline and ds > t.hard_deadline:
                continue
            if room >= t.duration_minutes:
                sug_date = ds
                break
        if not sug_date and future_info:
            ds0 = future_info[0][0]
            if not t.hard_deadline or ds0 <= t.hard_deadline:
                sug_date = ds0

        rec = "keep" if (fits and (t.id == changed_task_id or t.fixed or t.pinned)) else ("move_best_day" if sug_date else "shorten")
        rows.append({
            "id": t.id,
            "title": t.title,
            "kind": t.kind,
            "duration_minutes": t.duration_minutes,
            "priority_score": t.priority_score,
            "hard_deadline": t.hard_deadline,
            "fixed": bool(t.fixed),
            "pinned": bool(t.pinned),
            "fits_today": fits,
            "current_slot": f"{placed_map[t.id][0]}-{placed_map[t.id][1]}" if t.id in placed_map else None,
            "is_newly_changed": t.id == changed_task_id,
            "recommended_action": rec,
            "suggested_date": sug_date,
        })

    if unplaced_ids:
        reason = f"{len(unplaced_ids)} task(s) did not fit on {date_str}. Choose which tasks to keep today and which to move or adjust."
    else:
        reason = f"{date_str} is tight around your routine and study limit. Choose which tasks to keep today or shift."
    return {
        "needed": True,
        "date_str": date_str,
        "unplaced_count": len(unplaced_ids),
        "overload_warning": bool(tl.get("overload_warning")),
        "reason": reason,
        "tasks": rows,
    }


def _build_reschedule_preview_for_user(
    db: Session,
    user: User,
    event_title: str,
    start_date_str: str,
    extra_life_event: Optional[dict[str, Any]] = None,
    extra_life_events: Optional[list[dict[str, Any]]] = None,
    extra_calendar_events: Optional[list[dict[str, Any]]] = None,
    extra_exceptions: Optional[list[dict[str, Any]]] = None,
    horizon: int = 5,
    keep_task_ids: Optional[set[int]] = None,
    move_task_ids: Optional[set[int]] = None,
    skip_task_ids: Optional[set[int]] = None,
) -> dict[str, Any]:
    """Adaptively re-pack the pending tasks of the next `horizon` days around changes (preserving fixed non-colliding tasks & user choices)."""
    prof = _get_profile(db, user)
    sp = _study_pref(db, user.id)
    start_d = date.fromisoformat(start_date_str)
    base_events = _all_calendar_events(db, user.id, prof)
    classes = _all_class_slots(db, user.id, prof)
    base_life = _life_event_dicts(db, user.id)
    base_exc = _exception_dicts(db, user.id)

    new_life = list(extra_life_events or []) + ([extra_life_event] if extra_life_event else [])
    events = base_events + list(extra_calendar_events or [])
    life_events = base_life + new_life
    exceptions = base_exc + list(extra_exceptions or [])

    builders: dict[str, dict[str, Any]] = {}
    day_impacts: list[dict[str, Any]] = []
    for i in range(horizon):
        d = start_d + timedelta(days=i)
        kind = routine_kind_for(d, events)
        routine = _routine_dict(db, user.id, kind)
        override = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == d.isoformat()).first()
        ov = override.overrides if override else None
        after = build_day_layers(d, routine, classes, events, life_events, exceptions, ov, sp.commute_revision, bare=not routine["saved"])
        builders[d.isoformat()] = after
        if new_life or extra_calendar_events or extra_exceptions:
            before = build_day_layers(d, routine, classes, base_events, base_life, base_exc, ov, sp.commute_revision, bare=not routine["saved"])
            if before["total_free_minutes"] != after["total_free_minutes"] or before["has_classes"] != after["has_classes"]:
                day_impacts.append({
                    "date": d.isoformat(),
                    "free_before": before["total_free_minutes"],
                    "free_after": after["total_free_minutes"],
                    "classes_before": before["has_classes"],
                    "classes_after": after["has_classes"],
                })

    horizon_dates = list(builders.keys())
    tasks = [
        {
            "id": t.id,
            "title": t.title,
            "kind": t.kind,
            "scheduled_date": t.scheduled_date,
            "start_time": t.start_time,
            "end_time": t.end_time,
            "duration_minutes": t.duration_minutes,
            "status": t.status,
            "pinned": t.pinned,
            "fixed": bool(t.fixed),
            "priority_score": t.priority_score,
            "hard_deadline": t.hard_deadline,
        }
        for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date.in_(horizon_dates)).all()
    ]
    now_ist = datetime.now(IST)
    today_iso = now_ist.date().isoformat()
    now_min_today = now_ist.hour * 60 + now_ist.minute

    res = preview_reschedule(
        event_title=event_title,
        start_date=start_d,
        days_horizon=horizon,
        day_builders=builders,
        existing_tasks=tasks,
        max_study_hours=sp.max_study_hours_per_day,
        buffer_minutes=sp.buffer_minutes,
        best_time=sp.best_study_time,
        session_minutes=sp.session_minutes,
        break_minutes=sp.break_minutes,
        minimum_plan_mode=sp.minimum_plan_mode,
        today_str=today_iso,
        now_min_today=now_min_today,
        keep_task_ids=keep_task_ids,
        move_task_ids=move_task_ids,
        skip_task_ids=skip_task_ids,
    )
    res["day_impacts"] = day_impacts
    res["candidate_tasks"] = [
        {
            "id": t["id"],
            "title": t["title"],
            "kind": t["kind"],
            "scheduled_date": t["scheduled_date"],
            "duration_minutes": t["duration_minutes"],
            "priority_score": t["priority_score"],
            "hard_deadline": t["hard_deadline"],
            "fixed": t["fixed"],
            "pinned": t["pinned"],
        }
        for t in tasks
        if t.get("status") not in ("done", "skipped")
    ]
    return res


@router.post("/life-events/preview")
def preview_life_event_reschedule(req: LifeEventReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    extra = {
        "title": req.title,
        "kind": req.kind,
        "start_date": req.start_date,
        "end_date": req.end_date or req.start_date,
        "start_time": req.start_time,
        "end_time": req.end_time,
    }
    return _build_reschedule_preview_for_user(db, user, req.title, req.start_date, extra_life_event=extra)


@router.post("/life-events/confirm")
def confirm_life_event_reschedule(req: LifeEventReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    le = LifeEvent(
        user_id=user.id,
        title=req.title,
        kind=req.kind,
        start_date=req.start_date,
        end_date=req.end_date or req.start_date,
        start_time=req.start_time,
        end_time=req.end_time,
    )
    db.add(le)
    db.flush()

    preview = _build_reschedule_preview_for_user(db, user, req.title, req.start_date)
    before_snap = []
    after_snap = [{"entity": "life_event", "id": le.id}]
    for mt in preview["moved_tasks"]:
        t = db.get(TaskItem, mt["id"])
        if t and t.user_id == user.id:
            before_snap.append({
                "id": t.id, "scheduled_date": t.scheduled_date, "start_time": t.start_time,
                "end_time": t.end_time, "fixed": bool(t.fixed), "duration_minutes": t.duration_minutes,
                "status": t.status, "pinned": bool(t.pinned),
            })
            t.scheduled_date = mt["to_date"]
            t.start_time = mt.get("start_time")
            t.end_time = mt.get("end_time")
            if mt.get("moved"):
                t.fixed = False
            after_snap.append({"id": t.id, "scheduled_date": t.scheduled_date, "start_time": t.start_time})

    log = RescheduleLog(
        user_id=user.id,
        reason=preview["why_changed"],
        snapshot_before=before_snap,
        snapshot_after=after_snap,
    )
    db.add(log)
    db.commit()
    return {"applied": True, "life_event_id": le.id, "reschedule_log_id": log.id, "why_changed": preview["why_changed"]}


@router.post("/reschedule/undo")
def undo_last_reschedule(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log = db.query(RescheduleLog).filter(RescheduleLog.user_id == user.id, RescheduleLog.undone == False).order_by(RescheduleLog.created_at.desc()).first()
    if not log:
        return {"undone": False, "message": "Nothing to undo"}
    for snap in log.snapshot_before:
        t = db.get(TaskItem, snap["id"])
        if t and t.user_id == user.id:
            t.scheduled_date = snap["scheduled_date"]
            t.start_time = snap.get("start_time")
            if "end_time" in snap:
                t.end_time = snap.get("end_time")
            if "fixed" in snap:
                t.fixed = bool(snap.get("fixed"))
            if "duration_minutes" in snap and snap.get("duration_minutes"):
                t.duration_minutes = int(snap["duration_minutes"])
            if "status" in snap and snap.get("status"):
                t.status = snap["status"]
            if "pinned" in snap:
                t.pinned = bool(snap.get("pinned"))
    # things the planner added (busy blocks, holidays, class changes) are removed too
    entity_models = {"life_event": LifeEvent, "calendar_event": CalendarEvent, "exception": TimetableException}
    removed = 0
    for snap in log.snapshot_after:
        model = entity_models.get(snap.get("entity"))
        row = db.get(model, snap["id"]) if model else None
        if row is not None and getattr(row, "user_id", None) == user.id:
            db.delete(row)
            removed += 1
    log.undone = True
    db.commit()
    return {"undone": True, "restored_tasks": len(log.snapshot_before), "removed_changes": removed, "reason_undone": log.reason}


# --- Learning Targets & Time Budget Feasibility (DP8, DP9) ---

@router.get("/targets")
def list_targets_with_feasibility(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_profile(db, user)
    sp = _study_pref(db, user.id)
    events = _all_calendar_events(db, user.id, prof)
    classes = _all_class_slots(db, user.id, prof)
    life_events = [
        {"id": l.id, "title": l.title, "kind": l.kind, "start_date": l.start_date, "end_date": l.end_date, "start_time": l.start_time, "end_time": l.end_time}
        for l in db.query(LifeEvent).filter(LifeEvent.user_id == user.id).all()
    ]
    today = today_ist()

    targets = db.query(LearningTarget).filter(LearningTarget.user_id == user.id).all()
    out = []
    for tg in targets:
        if tg.hard_deadline:
            days = max(1, (date.fromisoformat(tg.hard_deadline) - today).days)
        elif tg.mode == "finish_in_days":
            days = max(1, int(tg.value))
        else:
            days = 14
        days = min(days, 30)
        free_mins = []
        for i in range(days):
            d = today + timedelta(days=i)
            kind = routine_kind_for(d, events)
            rt = _routine_dict(db, user.id, kind)
            dl = build_day_layers(d, rt, classes, events, life_events, bare=not rt["saved"])
            free_mins.append(dl["total_free_minutes"])
        feas = compute_time_budget_feasibility(
            hours_needed=tg.total_hours_needed,
            free_minutes_per_day=free_mins,
            max_study_hours_per_day=sp.max_study_hours_per_day,
            buffer_minutes=sp.buffer_minutes,
            mode=tg.mode,
            target_value=tg.value,
        )
        out.append({
            "id": tg.id,
            "target_type": tg.target_type,
            "ref_id": tg.ref_id,
            "title": tg.title,
            "mode": tg.mode,
            "value": tg.value,
            "hours_per_day": round(tg.value, 2) if tg.mode == "hours_per_day" else round(feas.get("hours_per_day_needed") or 0, 2),
            "total_hours_needed": tg.total_hours_needed,
            "hard_deadline": tg.hard_deadline,
            "deadline_time": tg.deadline_time,
            "priority_rank": tg.priority_rank,
            "feasibility": feas,
        })
    return out


@router.post("/targets")
def create_learning_target(req: LearningTargetReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    mode = req.mode
    value = float(req.value)
    if req.hours_per_day is not None:
        mode = "hours_per_day"
        value = float(req.hours_per_day)
    elif mode == "hours_per_day" and value <= 0:
        value = 1.0
    d_time = req.deadline_time.strip() if req.deadline_time and ":" in req.deadline_time else None
    existing = (
        db.query(LearningTarget)
        .filter(LearningTarget.user_id == user.id, LearningTarget.target_type == req.target_type, LearningTarget.title == req.title.strip())
        .first()
    )
    if existing:
        existing.ref_id = req.ref_id if req.ref_id is not None else existing.ref_id
        existing.mode = mode
        existing.value = value
        existing.total_hours_needed = req.total_hours_needed
        existing.hard_deadline = req.hard_deadline
        existing.deadline_time = d_time
        db.commit()
        db.refresh(existing)
        tg = existing
    else:
        tg = LearningTarget(
            user_id=user.id,
            target_type=req.target_type,
            ref_id=req.ref_id,
            title=req.title.strip(),
            mode=mode,
            value=value,
            total_hours_needed=req.total_hours_needed,
            hard_deadline=req.hard_deadline,
            deadline_time=d_time,
        )
        db.add(tg)
        db.commit()
        db.refresh(tg)

    if not req.prepare_plan:
        return {"id": tg.id, "mode": tg.mode, "value": tg.value, "hard_deadline": tg.hard_deadline, "deadline_time": tg.deadline_time, "plan_prepared": False}

    today = today_ist()
    dl_days = max(1, days_until(tg.hard_deadline, today)) if tg.hard_deadline else 7
    horizon = max(7, min(dl_days, 14))
    plan_res = auto_plan_apply(AutoPlanReq(days=horizon), user=user, db=db)
    adaptive_prompt = _build_adaptive_prompt(db, user, today.isoformat(), horizon=7)
    return {
        "id": tg.id,
        "mode": tg.mode,
        "value": tg.value,
        "hard_deadline": tg.hard_deadline,
        "deadline_time": tg.deadline_time,
        "plan_prepared": True,
        "plan_summary": plan_res.get("summary"),
        "why_changed": plan_res.get("why_changed"),
        "alerts": plan_res.get("alerts", []),
        "created": plan_res.get("created", 0),
        "adaptive_prompt": adaptive_prompt if adaptive_prompt.get("needed") else None,
    }


@router.delete("/targets/{target_id}")
def delete_learning_target(target_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tg = db.query(LearningTarget).filter(LearningTarget.id == target_id, LearningTarget.user_id == user.id).first()
    if tg:
        db.delete(tg)
        db.commit()
    return {"deleted": True}


# --- Copilot, Quick-Add, Estimate Correction ---

@router.get("/copilot/history")
def get_copilot_history(limit: int = 30, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(AIInteractionHistory)
        .filter(AIInteractionHistory.user_id == user.id, AIInteractionHistory.feature == "copilot")
        .order_by(AIInteractionHistory.created_at.desc())
        .limit(max(1, min(100, limit)))
        .all()
    )
    rows.reverse()
    return [
        {
            "id": r.id,
            "question": r.prompt_text,
            "answer": r.response_text,
            "ai_used": r.ai_used,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/copilot")
async def ask_copilot(req: CopilotReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """X6: Copilot answers using pseudonym ID and saved student numbers only, and stores history."""
    prof = _get_profile(db, user)
    ctx = _dashboard_context(db, user)
    res = await copilot_answer(prof.ai_enabled, user.pseudonym_id, req.question, ctx)
    db.add(
        AIInteractionHistory(
            user_id=user.id,
            feature="copilot",
            title=f"Copilot: {req.question[:120]}",
            prompt_text=req.question,
            response_text=res.get("answer", ""),
            source="Lakshya AI Copilot",
            ai_used=bool(res.get("ai_used", False)),
        )
    )
    db.commit()
    return res


@router.post("/quick-add")
async def quick_add_life_event(req: QuickAddReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_profile(db, user)
    return await quick_add_sentence_parse(prof.ai_enabled, req.sentence, today_ist().isoformat())


@router.get("/estimate-correction")
def get_estimate_correction(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tasks = db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.actual_minutes != None).all()
    planned = [t.duration_minutes for t in tasks]
    actual = [t.actual_minutes or t.duration_minutes for t in tasks]
    factor = compute_estimate_correction(planned, actual, _cfg())
    return {"sample_size": len(tasks), "correction_factor": factor, "note": f"Your tasks take ~{factor}x planned time."}


# --- Tell Lakshya: speech / text -> AI -> reschedule (busy, holiday, class extended ...) ---

class PlannerChangeReq(BaseModel):
    type: str
    title: str = Field(min_length=1, max_length=120)
    start_date: str
    end_date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    reason: str = ""


class PlannerInterpretReq(BaseModel):
    text: str = Field(min_length=3, max_length=800)


class PlannerApplyReq(BaseModel):
    changes: list[PlannerChangeReq] = Field(min_length=1, max_length=8)
    keep_task_ids: list[int] = []
    move_task_ids: list[int] = []
    skip_task_ids: list[int] = []


class TaskDecisionReq(BaseModel):
    task_id: int
    action: str  # keep | move_date | move_best_day | shorten | skip
    to_date: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, ge=10, le=720)

    @field_validator("action")
    @classmethod
    def _dec_ok(cls, v: str) -> str:
        if v not in ("keep", "move_date", "move_best_day", "shorten", "skip"):
            raise ValueError("action must be keep, move_date, move_best_day, shorten or skip")
        return v


class AdaptiveRescheduleReq(BaseModel):
    date_str: str
    decisions: list[TaskDecisionReq]
    horizon_days: int = Field(default=7, ge=1, le=14)


class ApplyCalendarSuggestionReq(BaseModel):
    action_type: str
    action_payload: dict[str, Any] = {}


def _class_ends_by_weekday(classes: list[dict[str, Any]]) -> dict[int, str]:
    ends: dict[int, str] = {}
    for c in classes:
        d = c["day_of_week"]
        if d not in ends or c["end_time"] > ends[d]:
            ends[d] = c["end_time"]
    return ends


def _daterange(start: str, end: str) -> list[date]:
    d, e = date.fromisoformat(start), date.fromisoformat(end)
    return [d + timedelta(days=i) for i in range((e - d).days + 1)]


def _changes_to_effects(
    changes: list[PlannerChangeReq], classes: list[dict[str, Any]]
) -> dict[str, list[dict[str, Any]]]:
    """Turn what the student said into concrete schedule records (not saved yet)."""
    life: list[dict[str, Any]] = []
    cal: list[dict[str, Any]] = []
    exc: list[dict[str, Any]] = []
    ends = _class_ends_by_weekday(classes)
    for ch in changes:
        end_date = ch.end_date or ch.start_date
        for d in _daterange(ch.start_date, end_date):
            ds = d.isoformat()
            if ch.type in ("busy", "unwell"):
                life.append({"title": ch.title, "kind": "unwell" if ch.type == "unwell" else "custom", "start_date": ds, "end_date": ds,
                             "start_time": ch.start_time or "09:00", "end_time": ch.end_time or "20:00"})
            elif ch.type == "holiday":
                cal.append({"scope": "student", "title": ch.title, "event_type": "holiday", "start_date": ds, "end_date": ds})
            elif ch.type == "class_cancelled":
                for c in classes:
                    if c["day_of_week"] != d.weekday():
                        continue
                    if ch.start_time and ch.end_time and not (c["start_time"] < ch.end_time and c["end_time"] > ch.start_time):
                        continue  # only cancel classes inside the time range the student gave
                    exc.append({"date_str": ds, "action": "cancelled", "start_time": c["start_time"], "end_time": c["end_time"], "label": c.get("label", "Class")})
            elif ch.type in ("class_extended", "extra_class"):
                st = ch.start_time or ends.get(d.weekday()) or "16:00"
                en = ch.end_time or "17:00"
                if en <= st:
                    en = st
                if en > st:
                    exc.append({"date_str": ds, "action": "extra", "start_time": st, "end_time": en,
                                "label": "Class extended" if ch.type == "class_extended" else "Extra class"})
    return {"life": life, "calendar": cal, "exceptions": exc}


class TaskCommandReq(BaseModel):
    action: str
    task_id: int
    minutes: Optional[int] = Field(None, ge=5, le=240)
    to_date: Optional[str] = None

    @field_validator("action")
    @classmethod
    def _action_ok(cls, v: str) -> str:
        if v not in ("done", "extend", "postpone", "skip"):
            raise ValueError("action must be done, extend, postpone or skip")
        return v


class TaskCommandsApplyReq(BaseModel):
    commands: list[TaskCommandReq] = Field(min_length=1, max_length=8)


@router.post("/planner/interpret")
async def planner_interpret(req: PlannerInterpretReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Read the student's message (typed or from speech). Task commands (done / more time / move / skip) and
    schedule changes (busy, holiday, class changes) are listed separately. Nothing is saved."""
    prof = _get_profile(db, user)
    today = today_ist()
    ends = _class_ends_by_weekday(_all_class_slots(db, user.id, prof))

    open_tasks = [
        {"id": t.id, "title": t.title}
        for t in db.query(TaskItem).filter(
            TaskItem.user_id == user.id, TaskItem.status.in_(["pending", "partial"]),
            TaskItem.scheduled_date >= today.isoformat(),
        ).order_by(TaskItem.scheduled_date).limit(60).all()
    ]
    tl = get_day_timeline(today.isoformat(), user=user, db=db)
    now_m = tl["now_minutes"]
    running = None
    if now_m is not None:
        run = next((b for b in tl["blocks"] if b.get("task_id") and b.get("task_status") != "done" and b["start_min"] <= now_m < b["end_min"]), None)
        if run:
            running = {"id": run["task_id"], "title": run["title"].replace(" (cont.)", "")}

    commands, rest = split_task_commands(req.text, open_tasks, running, today)
    if len(rest.strip()) >= 3:
        res = await planner_interpret_text(rest, today, ends)
    else:
        res = {"changes": [], "source": "rules"}
    return {**res, "commands": commands, "label": AI_LABEL}


class AddTaskTextReq(BaseModel):
    text: str = Field(min_length=2, max_length=400)


@router.post("/planner/add-task/parse")
async def planner_add_task_parse(req: AddTaskTextReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Read ONE task from typed or spoken text (English, Hindi, Kannada, Tamil, Telugu, Malayalam). Nothing is saved:
    the student checks and edits the result, then adds it with POST /tasks."""
    return await parse_new_task(req.text, today_ist())


@router.post("/planner/commands/apply")
def planner_commands_apply(req: TaskCommandsApplyReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Carry out confirmed task commands. The day is rebuilt after each one, so later tasks move up or down."""
    notes: list[str] = []
    for c in req.commands:
        t = db.query(TaskItem).filter(TaskItem.id == c.task_id, TaskItem.user_id == user.id).first()
        if not t:
            raise HTTPException(status_code=404, detail="Task not found")
        if c.action == "done":
            r = checkin_task(t.id, CheckinReq(status="done"), user=user, db=db)
            notes.append(f"{t.title}: done." + (f" {r['note']}" if r.get("note") else ""))
        elif c.action == "skip":
            checkin_task(t.id, CheckinReq(status="skipped"), user=user, db=db)
            notes.append(f"{t.title}: skipped.")
        elif c.action == "extend":
            r = extend_task_time(t.id, ExtendTaskReq(extra_minutes=c.minutes or 15), user=user, db=db)
            notes.append(f"{t.title}: {r['note']}")
        else:
            to = c.to_date or (today_ist() + timedelta(days=1)).isoformat()
            move_task_slot(t.id, MoveTaskReq(to_date=to), user=user, db=db)
            notes.append(f"{t.title}: moved to {to}.")
    return {"applied": len(req.commands), "notes": notes}


@router.post("/planner/preview")
def planner_preview(req: PlannerApplyReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_profile(db, user)
    classes = _all_class_slots(db, user.id, prof)
    eff = _changes_to_effects(req.changes, classes)
    start = min(c.start_date for c in req.changes)
    end = max((c.end_date or c.start_date) for c in req.changes)
    horizon = min(14, max(7, (date.fromisoformat(end) - date.fromisoformat(start)).days + 4))
    prev = _build_reschedule_preview_for_user(
        db, user, "Your update", start, extra_life_events=eff["life"], extra_calendar_events=eff["calendar"],
        extra_exceptions=eff["exceptions"], horizon=horizon,
        keep_task_ids=set(req.keep_task_ids), move_task_ids=set(req.move_task_ids), skip_task_ids=set(req.skip_task_ids),
    )
    prev["effects"] = {"busy_blocks": len(eff["life"]), "holidays": len(eff["calendar"]), "class_changes": len(eff["exceptions"])}
    return prev


@router.post("/planner/apply")
def planner_apply(req: PlannerApplyReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Save the changes, then adaptively move study tasks around them respecting user choices. Undo restores everything."""
    prof = _get_profile(db, user)
    classes = _all_class_slots(db, user.id, prof)
    eff = _changes_to_effects(req.changes, classes)
    start = min(c.start_date for c in req.changes)
    end = max((c.end_date or c.start_date) for c in req.changes)
    horizon = min(14, max(7, (date.fromisoformat(end) - date.fromisoformat(start)).days + 4))

    keep_ids = set(req.keep_task_ids)
    move_ids = set(req.move_task_ids)
    skip_ids = set(req.skip_task_ids)

    # Plan against the new situation first, then save everything together
    prev = _build_reschedule_preview_for_user(
        db, user, "Your update", start, extra_life_events=eff["life"], extra_calendar_events=eff["calendar"],
        extra_exceptions=eff["exceptions"], horizon=horizon,
        keep_task_ids=keep_ids, move_task_ids=move_ids, skip_task_ids=skip_ids,
    )

    created: list[dict[str, Any]] = []
    for l in eff["life"]:
        row = LifeEvent(user_id=user.id, **l)
        db.add(row)
        db.flush()
        created.append({"entity": "life_event", "id": row.id})
    for c in eff["calendar"]:
        row = CalendarEvent(scope="student", user_id=user.id, title=c["title"], event_type="holiday", start_date=c["start_date"], end_date=c["end_date"], confidence="high", status="Published")
        db.add(row)
        db.flush()
        created.append({"entity": "calendar_event", "id": row.id})
    for e in eff["exceptions"]:
        row = TimetableException(user_id=user.id, **e)
        db.add(row)
        db.flush()
        created.append({"entity": "exception", "id": row.id})

    before_snap, moved = [], 0
    seen_snap: set[int] = set()
    for tid in skip_ids:
        t = db.get(TaskItem, tid)
        if t and t.user_id == user.id:
            before_snap.append({
                "id": t.id, "scheduled_date": t.scheduled_date, "start_time": t.start_time,
                "end_time": t.end_time, "fixed": bool(t.fixed), "duration_minutes": t.duration_minutes,
                "status": t.status, "pinned": bool(t.pinned),
            })
            seen_snap.add(t.id)
            t.status = "skipped"
    for tid in keep_ids:
        t = db.get(TaskItem, tid)
        if t and t.user_id == user.id and t.id not in seen_snap:
            before_snap.append({
                "id": t.id, "scheduled_date": t.scheduled_date, "start_time": t.start_time,
                "end_time": t.end_time, "fixed": bool(t.fixed), "duration_minutes": t.duration_minutes,
                "status": t.status, "pinned": bool(t.pinned),
            })
            seen_snap.add(t.id)
            t.pinned = True

    for mt in prev["moved_tasks"]:
        t = db.get(TaskItem, mt["id"]) if mt.get("id") else None
        if t and t.user_id == user.id:
            if t.id not in seen_snap:
                before_snap.append({
                    "id": t.id, "scheduled_date": t.scheduled_date, "start_time": t.start_time,
                    "end_time": t.end_time, "fixed": bool(t.fixed), "duration_minutes": t.duration_minutes,
                    "status": t.status, "pinned": bool(t.pinned),
                })
                seen_snap.add(t.id)
            if t.scheduled_date != mt["to_date"]:
                moved += 1
            t.scheduled_date, t.start_time, t.end_time = mt["to_date"], mt.get("start_time"), mt.get("end_time")
            if mt.get("moved"):
                t.fixed = False

    summary = "; ".join(c.title for c in req.changes)
    why = f"{summary}. Moved {moved} study task(s)." + (f" {len(prev['unfit_tasks'])} could not fit." if prev["unfit_tasks"] else "")
    db.add(RescheduleLog(user_id=user.id, reason=why, snapshot_before=before_snap, snapshot_after=created))
    db.commit()
    return {"applied": True, "moved": moved, "unfit": len(prev["unfit_tasks"]), "why_changed": why, "first_date": start}


@router.get("/planner/adaptive-prompt/{date_str}")
def get_adaptive_prompt(date_str: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Check if `date_str` needs adaptive rescheduling and ask the student WHICH tasks to keep, move, shorten, or skip."""
    try:
        date.fromisoformat(date_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Bad date")
    return _build_adaptive_prompt(db, user, date_str)


@router.post("/planner/adaptive-reschedule")
def apply_adaptive_reschedule(req: AdaptiveRescheduleReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Execute the student's choices ('which tasks') adaptively across `date_str` and the next `horizon_days`, with Undo support."""
    try:
        start_d = date.fromisoformat(req.date_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Bad date")

    prof = _get_profile(db, user)
    sp = _study_pref(db, user.id)
    events = _all_calendar_events(db, user.id, prof)
    classes = _all_class_slots(db, user.id, prof)
    life = _life_event_dicts(db, user.id)
    exc = _exception_dicts(db, user.id)

    before_snap: list[dict[str, Any]] = []
    seen_snap: set[int] = set()

    def _snap(t: TaskItem) -> None:
        if t.id in seen_snap:
            return
        seen_snap.add(t.id)
        before_snap.append({
            "id": t.id, "scheduled_date": t.scheduled_date, "start_time": t.start_time,
            "end_time": t.end_time, "fixed": bool(t.fixed), "duration_minutes": t.duration_minutes,
            "status": t.status, "pinned": bool(t.pinned),
        })

    # Precompute daily free capacity for move_best_day
    cap_left: dict[str, int] = {}
    for i in range(1, req.horizon_days + 1):
        d = start_d + timedelta(days=i)
        ds = d.isoformat()
        kind = routine_kind_for(d, events)
        rt = _routine_dict(db, user.id, kind)
        ov_row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == ds).first()
        di = build_day_layers(d, rt, classes, events, life, [x for x in exc if x["date_str"] == ds], ov_row.overrides if ov_row else None, sp.commute_revision, bare=not rt["saved"])
        existing = [
            {"id": x.id, "title": x.title, "kind": x.kind, "scheduled_date": x.scheduled_date, "start_time": x.start_time, "end_time": x.end_time, "duration_minutes": x.duration_minutes, "status": x.status, "pinned": x.pinned, "fixed": bool(x.fixed), "priority_score": x.priority_score}
            for x in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == ds, TaskItem.status != "skipped").all()
        ]
        cap_hours, _ = _day_load(di, events, d, sp.max_study_hours_per_day)
        filled = fill_free_slots_with_tasks(di, existing, max_study_hours=cap_hours, buffer_minutes=sp.buffer_minutes, session_minutes=sp.session_minutes, break_minutes=sp.break_minutes, minimum_plan_mode=sp.minimum_plan_mode, best_time=sp.best_study_time)
        room = min(max(0, int(cap_hours * 60) - filled["used_study_minutes"]), max(0, di["total_free_minutes"] - sp.buffer_minutes - filled["used_study_minutes"]))
        cap_left[ds] = room

    moved = kept = shortened = skipped = 0
    details: list[str] = []
    for dec in req.decisions:
        t = db.query(TaskItem).filter(TaskItem.id == dec.task_id, TaskItem.user_id == user.id).first()
        if not t:
            continue
        _snap(t)
        if dec.action == "keep":
            t.pinned = True
            kept += 1
        elif dec.action == "skip":
            _remove_midnight_continuation(db, user, t.scheduled_date, t.title)
            t.status = "skipped"
            skipped += 1
        elif dec.action == "shorten":
            new_dur = dec.duration_minutes or max(15, (t.duration_minutes // 2 // 5) * 5 or 25)
            t.duration_minutes = new_dur
            if t.fixed and t.start_time:
                s_m = _hm(t.start_time)
                t.end_time = _hhmm(min(1439, s_m + new_dur))
                if s_m + new_dur < 1439:
                    _remove_midnight_continuation(db, user, t.scheduled_date, t.title)
            shortened += 1
        elif dec.action in ("move_date", "move_best_day"):
            _remove_midnight_continuation(db, user, t.scheduled_date, t.title)
            chosen_day = dec.to_date
            if dec.action == "move_best_day" or not chosen_day:
                chosen_day = next(
                    (ds for ds, room in cap_left.items() if room >= t.duration_minutes and (not t.hard_deadline or ds <= t.hard_deadline)),
                    None,
                )
                if not chosen_day:
                    nxt = (start_d + timedelta(days=1)).isoformat()
                    chosen_day = nxt if (not t.hard_deadline or nxt <= t.hard_deadline) else t.scheduled_date
            if chosen_day != t.scheduled_date:
                t.scheduled_date = chosen_day
                t.fixed, t.start_time, t.end_time, t.pinned = False, None, None, False
                if chosen_day in cap_left:
                    cap_left[chosen_day] = max(0, cap_left[chosen_day] - t.duration_minutes)
                moved += 1
                details.append(f"{t.title} → {chosen_day}")

    db.flush()
    why = f"Adaptive reschedule on {req.date_str}: kept {kept}, moved {moved}, shortened {shortened}, skipped {skipped}."
    if details:
        why += " " + "; ".join(details[:4])
    db.add(RescheduleLog(user_id=user.id, reason=why, snapshot_before=before_snap, snapshot_after=[]))
    db.commit()
    return {"applied": True, "kept": kept, "moved": moved, "shortened": shortened, "skipped": skipped, "why_changed": why}


@router.get("/calendar/ai-suggestions")
@router.post("/calendar/ai-suggestions")
async def get_calendar_ai_suggestions(
    fast: bool = False,
    refresh: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """AI Calendar Advisor: examines ALL student problems (academics, career, sleep/routine, health, overload)
    and suggests concrete calendar & schedule improvements."""
    from ..services.calendar_advisor import generate_calendar_suggestions

    prof = _get_profile(db, user)
    return await generate_calendar_suggestions(db, user, prof, ai_enabled=prof.ai_enabled, fast=fast, refresh=refresh)


@router.post("/calendar/ai-suggestions/apply")
def apply_calendar_ai_suggestion(req: ApplyCalendarSuggestionReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Apply a concrete one-click calendar suggestion."""
    prof = _get_profile(db, user)
    sp = _study_pref(db, user.id)
    act = req.action_type
    payload = req.action_payload or {}
    today = today_ist()

    if act == "shift_wake_later":
        delta = int(payload.get("delta_minutes", 45))
        r = db.query(DailyRoutineProfile).filter(DailyRoutineProfile.user_id == user.id, DailyRoutineProfile.profile_kind == "college_day").first()
        if not r:
            raise HTTPException(status_code=400, detail="Save your college day routine first.")
        new_w = min(11 * 60, _hm(r.wake_time) + delta)
        r.wake_time = _hhmm(new_w)
        if _hm(r.bath_get_ready_start) < new_w + 5:
            r.bath_get_ready_start = _hhmm(new_w + 10)
        db.commit()
        return {"applied": True, "note": f"Updated wake-up time to {r.wake_time} on college days for healthier rest."}

    if act == "schedule_weak_subject":
        title = str(payload.get("title") or "Focused weak-subject revision")[:200]
        mins = max(25, min(180, int(payload.get("minutes", 60))))
        sub_id = payload.get("subject_id")
        target_day = today.isoformat()
        for i in range(7):
            d_str = (today + timedelta(days=i)).isoformat()
            tl = get_day_timeline(d_str, user=user, db=db)
            if not tl["overload_warning"] and tl["total_free_minutes"] >= mins + sp.buffer_minutes:
                target_day = d_str
                break
        db.add(TaskItem(
            user_id=user.id, title=title, kind="academic", scheduled_date=target_day,
            duration_minutes=mins, priority_score=8.5, subject_id=sub_id, source="ai",
        ))
        db.commit()
        return {"applied": True, "note": f"Added '{title}' ({mins}m) on {target_day}."}

    if act == "rebalance_overflow":
        today_iso = today.isoformat()
        overdue = db.query(TaskItem).filter(
            TaskItem.user_id == user.id, TaskItem.scheduled_date < today_iso, TaskItem.status.in_(["pending", "partial"]),
        ).all()
        target_d = payload.get("to_date") or (today + timedelta(days=1)).isoformat()
        moved = 0
        for t in overdue:
            dest = target_d if (not t.hard_deadline or target_d <= t.hard_deadline) else today_iso
            t.scheduled_date, t.fixed, t.start_time, t.end_time = dest, False, None, None
            moved += 1
        tl_today = get_day_timeline(today_iso, user=user, db=db)
        for u in tl_today.get("unplaced_tasks", []):
            t = db.get(TaskItem, u.get("id")) if u.get("id") else None
            if t and t.user_id == user.id:
                nxt = (today + timedelta(days=1)).isoformat()
                if not t.hard_deadline or nxt <= t.hard_deadline:
                    t.scheduled_date, t.fixed, t.start_time, t.end_time = nxt, False, None, None
                    moved += 1
        db.commit()
        return {"applied": True, "note": f"Rebalanced {moved} overdue/overflow task(s) to {target_d}."}

    if act == "enable_minimum_plan":
        sp.minimum_plan_mode = bool(payload.get("enabled", True))
        db.commit()
        return {"applied": True, "note": "Enabled minimum plan mode (at most 2h study/day) for recovery."}

    if act == "enable_commute_revision":
        sp.commute_revision = True
        db.commit()
        return {"applied": True, "note": "Enabled commute flashcard revision during travel."}

    if act == "protect_free_time":
        mins = max(15, min(120, int(payload.get("minutes", 30))))
        r = db.query(DailyRoutineProfile).filter(DailyRoutineProfile.user_id == user.id, DailyRoutineProfile.profile_kind == "college_day").first()
        if not r:
            raise HTTPException(status_code=400, detail="Save your college day routine first.")
        r.free_time_mins = mins
        db.commit()
        return {"applied": True, "note": f"Protected {mins} min daily Free time block."}

    if act == "set_buffer_minutes":
        sp.buffer_minutes = max(15, min(120, int(payload.get("buffer_minutes", 45))))
        db.commit()
        return {"applied": True, "note": f"Updated daily buffer to {sp.buffer_minutes} min."}

    if act == "refresh_auto_plan":
        res = auto_plan_apply(AutoPlanReq(days=int(payload.get("days", 7))), user=user, db=db)
        return {"applied": True, "note": res["why_changed"]}

    raise HTTPException(status_code=400, detail="Unknown suggestion action")


# --- Week strip / overview for the Daily Plan header ---

# --- AI day planner: balances academics and skills around internals and exams ---

def _my_subjects(db: Session, prof: StudentProfile) -> list[Subject]:
    q = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published")  # noqa: E712
    if prof.scheme_id:
        q = q.filter(Subject.scheme_id == prof.scheme_id)
    if prof.branch_id:
        q = q.filter(Subject.branch_id == prof.branch_id)
    if prof.semester:
        q = q.filter(Subject.semester == prof.semester)
    subjects = q.order_by(Subject.code).all()
    if not subjects:
        return []
    electives = set(prof.elective_subject_ids or [])
    return [x for x in subjects if not x.is_elective or x.id in electives]


def _career_gap_skills(db: Session, prof: StudentProfile, user_id: int, covered_skill_ids: set[int], taken_text: str, done_by_title: dict[str, int], limit: int = 3) -> list[auto_planner.SkillIn]:
    """Skill work taken from the student's own career goal(s): the skills the goal needs that the student has not yet passed.

    A skill counts as known only after its quiz is passed (same rule as the Skills page). Skills already covered by a
    course or project the student took are skipped, because that work is already in the plan. At most `limit` skills are
    worked on at a time so the student concentrates on a few instead of everything at once."""
    from ..services.graph_matching import KNOWN_LEVEL_THRESHOLD
    from .student_career import _selected_goal_ids

    gids = _selected_goal_ids(prof)
    if not gids:
        return []
    verified = {r.skill_id: r.verified_level for r in db.query(StudentSkillState).filter(StudentSkillState.user_id == user_id).all() if r.verified_level is not None}
    out: list[auto_planner.SkillIn] = []
    seen: set[int] = set()
    for gid in gids:
        goal = db.get(CareerGoal, gid)
        if not goal or goal.is_deleted:
            continue
        reqs = db.query(GoalSkillReq).filter(GoalSkillReq.goal_id == gid, GoalSkillReq.is_deleted == False).all()  # noqa: E712
        for r in sorted(reqs, key=lambda x: (-int(x.required_level or 0), x.skill_id)):
            if len(out) >= limit:
                return out
            if r.skill_id in seen or r.skill_id in covered_skill_ids or verified.get(r.skill_id, 0) >= KNOWN_LEVEL_THRESHOLD:
                continue
            sk = db.get(Skill, r.skill_id)
            if not sk or sk.is_deleted or sk.status != "Published" or sk.name.lower() in taken_text:
                continue
            seen.add(r.skill_id)
            title = f"Learn {sk.name} (for {goal.name})"[:200]
            total = int(min(40.0, max(4.0, float(sk.estimated_hours_per_level or 6.0) * KNOWN_LEVEL_THRESHOLD)) * 60)
            remaining = total - done_by_title.get(title, 0)
            if remaining < auto_planner.MIN_SESSION:
                continue
            out.append(auto_planner.SkillIn(id=1_000_000 + r.skill_id, title=title, remaining_min=remaining, days_left=45, rank=6, why=f"Needed for {goal.name}: pass its quiz to close the gap"))
    return out


def _planning_skills(db: Session, prof: Any, user: User, today: date) -> list[auto_planner.SkillIn]:
    """The skills the student still has to learn: their own courses, projects and goals, then the gaps for their career goal."""
    done_by_title: dict[str, int] = {}
    for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.kind == "learning", TaskItem.status == "done").all():
        done_by_title[t.title] = done_by_title.get(t.title, 0) + int(t.actual_minutes or t.duration_minutes or 0)
    skills: list[auto_planner.SkillIn] = []
    for tg in db.query(LearningTarget).filter(LearningTarget.user_id == user.id).order_by(LearningTarget.priority_rank).all():
        remaining = int(tg.total_hours_needed * 60) - done_by_title.get(tg.title, 0)
        if remaining < auto_planner.MIN_SESSION:
            continue
        dl = max(1, days_until(tg.hard_deadline, today)) if tg.hard_deadline else None
        daily_min = int(round(tg.value * 60)) if tg.mode == "hours_per_day" and tg.value > 0 else None
        if dl is None:
            if tg.mode == "finish_in_days":
                dl = max(1, int(tg.value))
            elif tg.mode == "hours_per_day" and daily_min:
                dl = max(1, int(-(-remaining // max(1, daily_min))))
            else:
                dl = int(-(-remaining // max(1, int(tg.value * 60 / 7))))
        skills.append(auto_planner.SkillIn(
            id=tg.id,
            title=tg.title,
            remaining_min=remaining,
            days_left=max(1, min(dl, 90)),
            rank=int(tg.priority_rank or 5),
            why={"course": "Your course", "project": "Your project"}.get(tg.target_type),
            daily_min=daily_min,
            hard_deadline=tg.hard_deadline,
            deadline_time=tg.deadline_time,
        ))
    # then the student's career goal: what is still missing, apart from what a course or project they took already covers
    covered: set[int] = set()
    for tg in db.query(LearningTarget).filter(LearningTarget.user_id == user.id).all():
        if tg.target_type == "course" and tg.ref_id and (c := db.get(Course, tg.ref_id)) and c.skill_id:
            covered.add(c.skill_id)
        if tg.target_type == "project" and tg.ref_id and (pr := db.get(Project, tg.ref_id)):
            covered.update(int(x) for x in (pr.skill_ids or []))
    taken_text = " ".join(tg.title.lower() for tg in db.query(LearningTarget).filter(LearningTarget.user_id == user.id).all())
    skills.extend(_career_gap_skills(db, prof, user.id, covered, taken_text, done_by_title))
    return skills


CLASS_BREAK_MIN = 25  # a gap between two classes shorter than this is just time to walk to the next room
CLASS_BREAK_MAX = 90


def _hm_min(t: Optional[str]) -> Optional[int]:
    try:
        h, m = str(t).split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return None


def _class_breaks(db: Session, user: User, horizon: int) -> dict[str, Any]:
    """Find the empty gaps BETWEEN classes on college days and give each one a skill to learn.

    Only time that is really empty is used: no routine block, no travel, no task of the student's own. The day's study cap, the
    spare buffer and the student's own flexible tasks are kept, and the week before an internal test is left alone (skills pause).
    Nothing is saved here: the caller saves or only shows what was found."""
    prof = _get_profile(db, user)
    sp = _study_pref(db, user.id)
    today = today_ist()
    now_ist = datetime.now(IST)
    now_min = now_ist.hour * 60 + now_ist.minute
    dates = [today + timedelta(days=i) for i in range(horizon)]
    iso = [d.isoformat() for d in dates]
    events = _all_calendar_events(db, user.id, prof)
    classes = _all_class_slots(db, user.id, prof)
    life_events = [
        {"id": l.id, "title": l.title, "kind": l.kind, "start_date": l.start_date, "end_date": l.end_date, "start_time": l.start_time, "end_time": l.end_time}
        for l in db.query(LifeEvent).filter(LifeEvent.user_id == user.id).all()
    ]
    excs = db.query(TimetableException).filter(TimetableException.user_id == user.id, TimetableException.date_str.in_(iso)).all()
    overrides = {o.date_str: o.overrides for o in db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str.in_(iso)).all()}
    tasks = db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date.in_(iso)).all()

    tests: list[dict[str, Any]] = []
    for ev in events:
        if ev["event_type"] not in auto_planner.CRUNCH_TYPES:
            continue
        try:
            d0 = date.fromisoformat(ev["start_date"])
            d1 = min(date.fromisoformat(ev.get("end_date") or ev["start_date"]), d0 + timedelta(days=13))
        except ValueError:
            continue
        for i in range((d1 - d0).days + 1):
            tests.append({"date": (d0 + timedelta(days=i)).isoformat(), "title": ev["title"]})

    skills = _planning_skills(db, prof, user, today)
    out: dict[str, Any] = {"items": [], "notes": [], "days_with_breaks": 0}
    if not skills:
        out["notes"].append("You have no skill to learn yet, so the breaks between classes were left free. Add a course or a career goal and try again.")
        return out
    left = {k.id: int(k.remaining_min) for k in skills}
    paused: list[str] = []

    for offset, d in enumerate(dates):
        ds = d.isoformat()
        if any(l["kind"] == "unwell" and l["start_date"] <= ds <= (l["end_date"] or l["start_date"]) for l in life_events):
            continue
        nt = auto_planner.next_test(d, tests)
        if nt and nt["days"] <= auto_planner.CRUNCH_PAUSE_SKILLS_DAYS:
            paused.append(ds)
            continue
        kind = routine_kind_for(d, events)
        rt = _routine_dict(db, user.id, kind)
        day_info = build_day_layers(
            target_date=d, routine=rt, classes=classes, calendar_events=events, life_events=life_events,
            timetable_exceptions=[{"date_str": x.date_str, "action": x.action, "start_time": x.start_time, "end_time": x.end_time, "label": x.label} for x in excs if x.date_str == ds],
            per_day_override=overrides.get(ds), commute_revision=sp.commute_revision, bare=not rt["saved"],
        )
        cls = merge_intervals([(b.start_min, b.end_min) for b in day_info["fixed_blocks"] if b.layer == "L4_classes"])
        if len(cls) < 2:
            continue
        # what the student already has that day (the planner's own earlier tasks are about to be redone, so they do not count)
        mine = [t for t in tasks if t.scheduled_date == ds and t.status != "skipped" and not (t.source == "ai_break" and t.status == "pending") and not (t.source == "ai" and t.status == "pending" and not t.fixed)]
        free = list(day_info["free_slots"])
        flexible = 0
        for t in mine:
            a, b = _hm_min(t.start_time), _hm_min(t.end_time)
            if a is not None and b is not None and b > a:
                free = [x for sl in free for x in subtract_intervals(sl, [(a, b)])]
            else:
                flexible += int(t.duration_minutes or 0)
        cap_min = int(sp.max_study_hours_per_day * 60)
        if sp.minimum_plan_mode:
            cap_min = min(cap_min, 120)
        room = min(sum(e - s for s, e in free) - flexible - int(sp.buffer_minutes), cap_min - sum(int(t.duration_minutes or 0) for t in mine))
        used_today: dict[int, int] = {}
        count_today: dict[int, int] = {}
        found = False
        for (_, c_end), (c_next, _) in zip(cls, cls[1:]):
            if c_next - c_end < CLASS_BREAK_MIN:
                continue
            for f0, f1 in free:
                s, e = max(c_end, f0), min(c_next, f1)
                if ds == today.isoformat():
                    s = max(s, now_min + 5)
                if e - s < CLASS_BREAK_MIN:
                    continue
                if e - s >= 35:  # a few minutes to get from the room and to the next one
                    s, e = s + 5, e - 5
                s, e = auto_planner._ceil5(s), auto_planner._floor5(e)
                span = min(e - s, CLASS_BREAK_MAX)
                cands = [k for k in skills if left[k.id] >= auto_planner.MIN_SESSION and used_today.get(k.id, 0) < max(60, auto_planner._ceil5(k.remaining_min / max(1, k.days_left - offset) * 1.5))]
                if span < CLASS_BREAK_MIN or not cands:
                    continue
                k = max(cands, key=lambda c: left[c.id] / max(1, c.days_left - offset) * (1 + (c.rank - 5) * 0.05) / (1 + count_today.get(c.id, 0)))
                mins = auto_planner._floor5(min(span, left[k.id], room))
                if mins < auto_planner.MIN_SESSION:
                    continue
                out["items"].append({
                    "date": ds, "start": min_to_hhmm(s), "end": min_to_hhmm(s + mins), "minutes": mins, "title": k.title[:200],
                    "skill_id": k.id, "why": k.why or "A free gap between two classes",
                })
                left[k.id] -= mins
                used_today[k.id] = used_today.get(k.id, 0) + mins
                count_today[k.id] = count_today.get(k.id, 0) + 1
                room -= mins
                found = True
        if found:
            out["days_with_breaks"] += 1
    if paused:
        out["notes"].append(f"Class breaks on {len(paused)} day(s) close to a test were left alone: that week is for revision, so skills wait.")
    if not out["items"]:
        out["notes"].append("I did not find a free gap of at least 25 minutes between two classes in this period.")
    return out


def _auto_plan(db: Session, user: User, horizon: int, breaks: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    """Work out the plan without saving anything. apply and preview both use this, so what you preview is what you get."""
    prof = _get_profile(db, user)
    sp = _study_pref(db, user.id)
    cfg = _cfg()
    today = today_ist()
    now_ist = datetime.now(IST)
    now_min = now_ist.hour * 60 + now_ist.minute
    dates = [today + timedelta(days=i) for i in range(horizon)]
    iso = [d.isoformat() for d in dates]

    events = _all_calendar_events(db, user.id, prof)
    classes = _all_class_slots(db, user.id, prof)
    life_events = [
        {"id": l.id, "title": l.title, "kind": l.kind, "start_date": l.start_date, "end_date": l.end_date, "start_time": l.start_time, "end_time": l.end_time}
        for l in db.query(LifeEvent).filter(LifeEvent.user_id == user.id).all()
    ]
    excs = db.query(TimetableException).filter(TimetableException.user_id == user.id, TimetableException.date_str.in_(iso)).all()
    overrides = {o.date_str: o.overrides for o in db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str.in_(iso)).all()}
    tasks = db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date.in_(iso)).all()

    # internal tests and exams (one entry per day of a multi-day exam)
    tests: list[dict[str, Any]] = []
    for ev in events:
        if ev["event_type"] not in auto_planner.CRUNCH_TYPES:
            continue
        try:
            d0 = date.fromisoformat(ev["start_date"])
            d1 = min(date.fromisoformat(ev.get("end_date") or ev["start_date"]), d0 + timedelta(days=13))
        except ValueError:
            continue
        for i in range((d1 - d0).days + 1):
            tests.append({"date": (d0 + timedelta(days=i)).isoformat(), "title": ev["title"], "subject_code": ev.get("subject_code")})

    # subjects, with the dates of their own tests
    subs = _my_subjects(db, prof)
    states = {st.subject_id: st for st in db.query(StudentSubjectState).filter(StudentSubjectState.user_id == user.id).all()}
    mods: dict[int, list[Module]] = {}
    if subs:
        for m in db.query(Module).filter(Module.subject_id.in_([x.id for x in subs]), Module.is_deleted == False, Module.status == "Published").order_by(Module.module_number).all():  # noqa: E712
            mods.setdefault(m.subject_id, []).append(m)
    subject_in: list[auto_planner.SubjectIn] = []
    for sub in subs:
        st = states.get(sub.id)
        code = (sub.code or "").strip().upper()
        subject_in.append(auto_planner.SubjectIn(
            id=sub.id, name=sub.name, code=sub.code, priority=int(sub.priority or 5),
            difficulty=st.difficulty if st else "Medium", internal_marks=st.internal_marks if st else None,
            weak_topics=len(st.weak_topics or []) if st else 0, quiz_accuracy=st.quiz_accuracy if st else None,
            modules=[{"id": m.id, "number": m.module_number, "title": m.title, "minutes": max(30, int((m.estimated_hours or 4.0) * 60))} for m in mods.get(sub.id, [])],
            done_module_ids=set(st.completed_module_ids or []) if st else set(),
            test_dates=sorted({t["date"] for t in tests if (t.get("subject_code") or "").strip().upper() == code and code}),
        ))

    skills = _planning_skills(db, prof, user, today)
    in_breaks: dict[str, int] = {}
    for b in breaks or []:
        in_breaks[b["title"]] = in_breaks.get(b["title"], 0) + b["minutes"]
    for k in skills:  # what a class break already covers is not planned again
        k.remaining_min = max(0, k.remaining_min - in_breaks.get(k.title[:200], 0))
    skills = [k for k in skills if k.remaining_min >= auto_planner.MIN_SESSION]

    drives = db.query(Drive).filter(Drive.is_deleted == False, Drive.status == "Published").all()  # noqa: E712
    regs = {r.drive_id for r in db.query(StudentDriveRegistration).filter(StudentDriveRegistration.user_id == user.id).all()}
    drive_dates = [d.drive_date for d in drives if d.drive_date and (not regs or d.id in regs)]

    # what each day can take
    day_inputs: list[auto_planner.DayIn] = []
    for d in dates:
        ds = d.isoformat()
        kind = routine_kind_for(d, events)
        rt = _routine_dict(db, user.id, kind)
        day_info = build_day_layers(
            target_date=d, routine=rt, classes=classes, calendar_events=events, life_events=life_events,
            timetable_exceptions=[{"date_str": x.date_str, "action": x.action, "start_time": x.start_time, "end_time": x.end_time, "label": x.label} for x in excs if x.date_str == ds],
            per_day_override=overrides.get(ds), commute_revision=sp.commute_revision, bare=not rt["saved"],
        )
        cap_hours, _ = _day_load(day_info, events, d, sp.max_study_hours_per_day)
        if (day_info["is_holiday"] or day_info["is_weekend"]) and sp.holidays_extra_study:
            cap_hours = min(cap_hours * 1.25, 7.0)
        cap_min = int(cap_hours * 60)
        if sp.minimum_plan_mode:
            cap_min = min(cap_min, 120)
        free = usable_study_minutes(day_info, sp.best_study_time, cfg.min_study_block_minutes, after_min=now_min + 10 if ds == today.isoformat() else None)
        kept = sum(int(t.duration_minutes or 0) for t in tasks if t.scheduled_date == ds and t.status != "skipped" and not (t.source == "ai" and t.status == "pending" and not t.fixed) and not (t.source == "ai_break" and t.status == "pending"))
        kept += sum(b["minutes"] for b in (breaks or []) if b["date"] == ds)  # skills already placed in class breaks
        budget = int(min(cap_min - kept, free - sp.buffer_minutes - kept) * 0.85)
        unwell = next((l for l in life_events if l["kind"] == "unwell" and l["start_date"] <= ds <= (l["end_date"] or l["start_date"])), None)
        day_inputs.append(auto_planner.DayIn(
            day=d, budget_min=max(0, budget),
            skip_reason="You marked this day as unwell, so it is left free for rest." if unwell else None,
        ))

    plan = auto_planner.build_plan(day_inputs, subject_in, skills, tests, drive_dates, today, session_min=sp.session_minutes, cfg=cfg)
    plan["horizon"] = horizon
    plan["has_calendar"] = bool(tests)
    saved_kinds = [k for k in ("college_day", "weekend", "holiday") if _routine_dict(db, user.id, k)["saved"]]
    plan["routine_saved"] = bool(saved_kinds)
    if not saved_kinds:
        plan["notes"].insert(0, "I do not know your daily routine yet (wake-up, bath, meals, college travel, free time, sleep). Answer those questions under Settings, then plan again: sleep and meals are never touched, and study is planned only in the time that is really free.")
    return plan


def _auto_summary(plan: dict[str, Any], breaks: Optional[list[dict[str, Any]]] = None) -> str:
    tot = plan["totals"]
    if not tot["tasks"]:
        return f"{len(breaks)} skill session(s) fit into your class breaks." if breaks else "Nothing needed to be added."
    hrs = lambda m: f"{m // 60}h{f' {m % 60}m' if m % 60 else ''}" if m >= 60 else f"{m}m"  # noqa: E731
    first = next((d for d in plan["days"] if d.get("test")), None)
    lead = ""
    if first and first["test"]["days"] <= 14:
        t = first["test"]
        lead = f"{t['title']} is in {t['days']} day{'s' if t['days'] != 1 else ''}, so academics lead. "
    more = f" Plus {len(breaks)} skill session(s) in your class breaks." if breaks else ""
    return f"{lead}Planned {tot['tasks']} task(s): {hrs(tot['academic_min'])} academics and {hrs(tot['skills_min'])} skills.{more}"


@router.post("/planner/auto/preview")
def auto_plan_preview(req: AutoPlanReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Show what the AI planner would do. Nothing is saved."""
    brk = _class_breaks(db, user, req.days)
    plan = _auto_plan(db, user, req.days, brk["items"])
    return {**plan, "applied": False, "summary": _auto_summary(plan, brk["items"]), "class_breaks": brk["items"], "class_break_notes": brk["notes"]}


@router.post("/planner/auto/apply")
def auto_plan_apply(req: AutoPlanReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Save the AI plan. Tasks the planner made earlier (and are not done or placed by hand) are replaced; the student's own tasks stay."""
    brk = _class_breaks(db, user, req.days)
    plan = _auto_plan(db, user, req.days, brk["items"])
    today = today_ist()
    iso = [(today + timedelta(days=i)).isoformat() for i in range(req.days)]
    removed = (
        db.query(TaskItem)
        .filter(
            TaskItem.user_id == user.id, TaskItem.status == "pending", TaskItem.scheduled_date.in_(iso),
            or_(and_(TaskItem.source == "ai", TaskItem.fixed == False), TaskItem.source == "ai_break"),  # noqa: E712
        )
        .delete(synchronize_session=False)
    )
    db.flush()
    break_tasks = _save_class_breaks(db, user, brk["items"])
    created: list[TaskItem] = []
    have: dict[str, set[str]] = {}  # the student's own tasks (and finished ones) already cover these subjects and skills on that day
    for x in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date.in_(iso), TaskItem.status != "skipped").all():
        have.setdefault(x.scheduled_date, set()).add(topic_key(x.title))
    for d in plan["days"]:
        for tk in d["tasks"]:
            if topic_key(tk["title"]) in have.get(d["date"], set()):
                continue
            have.setdefault(d["date"], set()).add(topic_key(tk["title"]))
            t = TaskItem(
                user_id=user.id, title=tk["title"], kind=tk["kind"], scheduled_date=d["date"], duration_minutes=tk["minutes"],
                priority_score=tk["priority_score"], source="ai", subject_id=tk.get("subject_id"), module_id=tk.get("module_id"),
                hard_deadline=tk.get("hard_deadline"),
            )
            db.add(t)
            created.append(t)
    db.flush()

    # A day that turned out tighter than expected (meals and sleep are fixed and never move). Skill work that does not fit
    # moves to the next day and the student is told; study for subjects is shortened and reported, never silently lost.
    ids = {t.id for t in created}
    trimmed = dropped = 0
    alerts: list[dict[str, Any]] = list(plan.get("alerts", []))
    last_day = date.fromisoformat(iso[-1])
    for ds in [(today + timedelta(days=i)).isoformat() for i in range(req.days + 1)]:
        for u in get_day_timeline(ds, user=user, db=db)["unplaced_tasks"]:
            t = db.get(TaskItem, u.get("id")) if u.get("id") in ids else None
            if not t:
                continue
            new = int(t.duration_minutes) - int(u.get("duration_minutes", t.duration_minutes))
            if t.kind in ("learning", "career") and date.fromisoformat(ds) <= last_day:
                nxt = (date.fromisoformat(ds) + timedelta(days=1)).isoformat()
                t.scheduled_date, t.start_time, t.end_time = nxt, None, None  # only skill work moves; the next pass of this loop re-checks that day
                alerts.append({
                    "type": "skill_moved", "from_date": ds, "through": ds, "to_date": nxt, "titles": [t.title], "minutes": int(t.duration_minutes),
                    "reason": "there was not enough free time left that day",
                    "message": f"{t.title} ({int(t.duration_minutes)} min) was moved from {ds} to {nxt} because there was not enough free time left that day.",
                })
                trimmed += 1
            elif new >= auto_planner.MIN_SESSION:
                t.duration_minutes = new // 5 * 5
                trimmed += 1
            else:
                alerts.append({
                    "type": "study_not_fit", "from_date": ds, "titles": [t.title], "minutes": int(t.duration_minutes),
                    "message": f"{t.title} on {ds} did not fit around your routine. Free some time or plan again after the test.",
                })
                db.delete(t)
                dropped += 1
        db.flush()

    moved_msgs = [a["message"] for a in alerts if a.get("message")]
    if moved_msgs:
        db.add(InAppNotice(user_id=user.id, title="Some skill time moved to the next day", message=" ".join(moved_msgs[:4])[:1800], kind="plan_moved"))
    db.commit()

    kept = len(created) - dropped
    why = f"{_auto_summary(plan)} " + (f"{removed} older AI task(s) were replaced. " if removed else "") + (f"{trimmed + dropped} did not fit as planned and were moved, shortened or left out." if trimmed + dropped else "")
    if break_tasks:
        why = f"{len(break_tasks)} skill session(s) were put into your breaks between classes. " + why
    return {**plan, "alerts": alerts, "applied": True, "created": kept, "replaced": removed, "trimmed": trimmed, "dropped": dropped, "summary": _auto_summary(plan, brk["items"]), "why_changed": why.strip(), "class_breaks": brk["items"], "class_break_notes": brk["notes"]}


def _save_class_breaks(db: Session, user: User, items: list[dict[str, Any]]) -> list[TaskItem]:
    """One fixed task per class break: it sits exactly in the gap, so the rest of the day flows around it."""
    made: list[TaskItem] = []
    for b in items:
        t = TaskItem(
            user_id=user.id, title=b["title"], kind="learning", scheduled_date=b["date"], start_time=b["start"], end_time=b["end"],
            duration_minutes=b["minutes"], priority_score=auto_planner.AI_PRIORITY["skill"], source="ai_break", fixed=True,
        )
        db.add(t)
        made.append(t)
    db.flush()
    return made


@router.post("/planner/class-breaks/preview")
def class_breaks_preview(req: AutoPlanReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Which skills would go into the gaps between your classes. Nothing is saved."""
    brk = _class_breaks(db, user, req.days)
    return {"applied": False, "class_breaks": brk["items"], "notes": brk["notes"], "days": brk["days_with_breaks"]}


@router.post("/planner/class-breaks/apply")
def class_breaks_apply(req: AutoPlanReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Put a skill into every empty gap between classes. Earlier class-break skills that are still waiting are redone; nothing else is touched."""
    iso = [(today_ist() + timedelta(days=i)).isoformat() for i in range(req.days)]
    removed = (
        db.query(TaskItem)
        .filter(TaskItem.user_id == user.id, TaskItem.source == "ai_break", TaskItem.status == "pending", TaskItem.scheduled_date.in_(iso))
        .delete(synchronize_session=False)
    )
    db.flush()
    brk = _class_breaks(db, user, req.days)
    made = _save_class_breaks(db, user, brk["items"])
    db.commit()
    mins = sum(b["minutes"] for b in brk["items"])
    note = (f"{len(made)} skill session(s), {mins} min in all, now sit in your breaks between classes." if made else "No free break between classes was found for a skill.") + (f" {removed} older one(s) were replaced." if removed else "")
    return {"applied": True, "created": len(made), "class_breaks": brk["items"], "notes": brk["notes"], "note": note}


@router.delete("/planner/auto")
def auto_plan_clear(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove every task the AI planner made that is still waiting (today onwards). Done tasks and your own tasks stay."""
    n = (
        db.query(TaskItem)
        .filter(
            TaskItem.user_id == user.id, TaskItem.status == "pending", TaskItem.scheduled_date >= today_ist().isoformat(),
            or_(and_(TaskItem.source == "ai", TaskItem.fixed == False), TaskItem.source == "ai_break"),  # noqa: E712
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    return {"removed": n}


@router.get("/overview")
def plan_overview(start: Optional[str] = None, days: int = 7, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_profile(db, user)
    sp = _study_pref(db, user.id)
    start_d = date.fromisoformat(start) if start else today_ist()
    days = max(1, min(days, 21))
    events = _all_calendar_events(db, user.id, prof)
    classes = _all_class_slots(db, user.id, prof)
    life = _life_event_dicts(db, user.id)
    exc = _exception_dicts(db, user.id)
    dates = [(start_d + timedelta(days=i)) for i in range(days)]
    tasks = db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date.in_([d.isoformat() for d in dates])).all()
    out = []
    for d in dates:
        ds = d.isoformat()
        kind = routine_kind_for(d, events)
        rt = _routine_dict(db, user.id, kind)
        day = build_day_layers(d, rt, classes, events, life, exc, None, sp.commute_revision, bare=not rt["saved"])
        todays = [t for t in tasks if t.scheduled_date == ds]
        marks = [ev["title"] for ev in events if ev["start_date"] <= ds <= (ev.get("end_date") or ev["start_date"]) and ev["event_type"] in ("holiday", "fest", "internal test", "theory exam", "practical exam", "lab exam", "submission", "project review")]
        out.append({
            "date": ds,
            "is_holiday": day["is_holiday"],
            "has_classes": day["has_classes"],
            "in_class_period": day["in_class_period"],
            "free_minutes": day["total_free_minutes"],
            "task_count": len(todays),
            "tasks_done": sum(1 for t in todays if t.status == "done"),
            "marks": marks[:3],
        })
    c, e = class_period(events)
    return {"days": out, "class_period": {"start": c, "end": e}}
