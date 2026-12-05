"""Student Planning, Calendar, 7-Layer Daily Timetable, Rescheduling, Dashboard & Copilot (B1-B12, X1-X7, CL1-CL13, DP1-DP27)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from ..core.config import EVENT_TYPES, get_settings
from ..core.database import get_db
from ..core.security import get_current_user
from ..models import (
    AIInteractionHistory,
    CalendarEvent,
    DailyRoutineProfile,
    Drive,
    InAppNotice,
    LearningTarget,
    LifeEvent,
    Module,
    PerDayOverride,
    RescheduleLog,
    StudentDriveRegistration,
    StudentProfile,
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
from ..services.planner_nlu import interpret as planner_interpret_text, split_task_commands
from ..services.student_dates import (
    CIE_TYPES, EXAM_TYPES, next_date_for_subject, student_academic_events, upcoming,
)
from ..services.scheduler import (
    IST,
    PlannerConfig,
    add_free_time_blocks,
    build_day_layers,
    compute_balance_and_clash,
    compute_estimate_correction,
    compute_time_budget_feasibility,
    days_until,
    PEAK_WINDOWS,
    AFTER_MEAL_REST,
    WIND_DOWN,
    fill_free_slots_with_tasks,
    min_to_hhmm,
    preview_reschedule,
    routine_kind_for,
    today_ist,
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
    "dinner_time", "dinner_mins",
)

_COLLEGE_DEFAULTS: dict[str, Any] = {
    "wake_time": "06:30", "sleep_time": "22:30", "bath_get_ready_start": "06:40", "bath_get_ready_mins": 35,
    "breakfast_time": "07:15", "breakfast_mins": 20, "leave_home_time": "08:00", "travel_to_mins": 45,
    "lunch_time": "13:00", "lunch_mins": 45, "travel_from_mins": 45, "snacks_time": "17:30", "snacks_mins": 20,
    "dinner_time": "19:30", "dinner_mins": 45,
}
# Weekends and holidays: a later start, lunch at home, no commute
_OFFDAY_DEFAULTS: dict[str, Any] = {
    **_COLLEGE_DEFAULTS, "wake_time": "07:30", "sleep_time": "23:00", "bath_get_ready_start": "07:45",
    "bath_get_ready_mins": 30, "breakfast_time": "08:30", "breakfast_mins": 25, "travel_to_mins": 0,
    "travel_from_mins": 0, "lunch_time": "13:30", "dinner_time": "20:00",
}


def _routine_dict(db: Session, user_id: int, kind: str = "college_day") -> dict[str, Any]:
    """The student's saved routine for this kind of day, or sensible defaults (saved=False) until they set it."""
    r = db.query(DailyRoutineProfile).filter(
        DailyRoutineProfile.user_id == user_id, DailyRoutineProfile.profile_kind == kind
    ).first()
    if not r:
        base = _COLLEGE_DEFAULTS if kind == "college_day" else _OFFDAY_DEFAULTS
        return {"profile_kind": kind, "saved": False, **base}
    return {"profile_kind": r.profile_kind, "saved": True, **{f: getattr(r, f) for f in _ROUTINE_FIELDS}}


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
    chapters_total = chapters_done = 0
    for sub in subjects:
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
        "notices": [{"id": n.id, "title": n.title, "message": n.message, "kind": n.kind, "is_read": n.is_read} for n in notices],
    }


@router.get("/dashboard")
def get_home_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _dashboard_context(db, user)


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

    @field_validator("profile_kind")
    @classmethod
    def _kind_ok(cls, v: str) -> str:
        if v not in ("college_day", "weekend", "holiday"):
            raise ValueError("profile_kind must be college_day, weekend or holiday")
        return v

    @field_validator(
        "wake_time", "sleep_time", "bath_get_ready_start", "breakfast_time", "leave_home_time",
        "lunch_time", "snacks_time", "dinner_time",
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
    mode: str = "finish_in_days"
    value: float = 14.0
    total_hours_needed: float = 18.0
    hard_deadline: Optional[str] = None


class CreateTaskReq(BaseModel):
    title: str = Field(min_length=1, max_length=220)
    kind: str = "academic"
    scheduled_date: Optional[str] = None
    duration_minutes: int = Field(60, ge=5, le=720)
    hard_deadline: Optional[str] = None
    start_time: Optional[str] = None  # with end_time: place it at exactly this time on the day wheel
    end_time: Optional[str] = None


class TaskWindowReq(BaseModel):
    start_time: str
    end_time: str


class UnfixReq(BaseModel):
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=720)


class CheckinReq(BaseModel):
    status: str  # done | partial | missed | skipped
    actual_minutes: Optional[int] = None


class ExtendTaskReq(BaseModel):
    extra_minutes: int = Field(30, ge=5, le=240)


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
    elif req.title.startswith("Sleep (morning)"):  # sleeping in: wake up later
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
    if not day_info["routine_saved"]:
        notes.append("Your daily routine is not set yet. Add wake-up, meal and sleep times so study is planned around them.")
    pk_s, pk_e = PEAK_WINDOWS.get(best_time, PEAK_WINDOWS["evening"])
    study = [b for b in filled["blocks"] if b.layer.startswith("L7_study")]
    in_peak = [b for b in study if min(b.end_min, pk_e) - max(b.start_min, pk_s) > 0]
    if in_peak:
        top = max(in_peak, key=lambda b: float((b.meta.get("task") or {}).get("priority_score", 0)))
        notes.append(f"{top.title} is placed at {min_to_hhmm(top.start_min)} to {min_to_hhmm(top.end_min)}, inside your {best_time} focus window.")
    elif study:
        notes.append(f"Your {best_time} focus window is taken today, so study uses the longest free gaps instead.")
    if study:
        notes.append(f"No study in the {AFTER_MEAL_REST} minutes after a meal or the last {WIND_DOWN} minutes before bed.")
    notes.extend(load_notes)
    return notes


@router.get("/day/{date_str}")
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
    ]
    override_row = db.query(PerDayOverride).filter(PerDayOverride.user_id == user.id, PerDayOverride.date_str == date_str).first()

    kind = routine_kind_for(target, events)
    routine = _routine_dict(db, user.id, kind)

    day_info = build_day_layers(
        target_date=target,
        routine=routine,
        classes=classes,
        calendar_events=events,
        life_events=life_events,
        timetable_exceptions=exceptions,
        per_day_override=override_row.overrides if override_row else None,
        commute_revision=sp.commute_revision,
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
            "priority_score": t.priority_score,
            "hard_deadline": t.hard_deadline,
        }
        for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date == date_str).all()
    ]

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
    all_blocks = add_free_time_blocks(filled["blocks"])
    plan_notes = _plan_notes(day_info, filled, sp.best_study_time, load_notes)

    return {
        "plan_notes": plan_notes,
        "routine_saved": day_info["routine_saved"],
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
                "pinned": b.meta.get("task", {}).get("pinned") if b.meta else False,
                "fixed": bool(b.meta.get("task", {}).get("fixed")) if b.meta else False,
            }
            for b in all_blocks
        ],
        "unplaced_tasks": filled["unplaced_tasks"],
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
    """B5, X5: Generate balanced academic & career tasks for the next 7 days."""
    prof = _get_profile(db, user)
    today = today_ist()
    sp = _study_pref(db, user.id)
    ctx = _dashboard_context(db, user)

    # Clear pending non-pinned tasks for the upcoming 7 days before regenerating
    week_dates = [(today + timedelta(days=i)).isoformat() for i in range(7)]
    db.query(TaskItem).filter(
        TaskItem.user_id == user.id,
        TaskItem.scheduled_date.in_(week_dates),
        TaskItem.status == "pending",
        TaskItem.pinned == False,
        ~TaskItem.title.like("Course:%"),  # sessions from "Add course to my plan" are kept when the week is regenerated
    ).delete(synchronize_session=False)

    subjects = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published").all()
    states = {st.subject_id: st for st in db.query(StudentSubjectState).filter(StudentSubjectState.user_id == user.id).all()}

    my_events = student_academic_events(db, user.id)
    academic_pool = []
    for sub in subjects:
        st = states.get(sub.id)
        done_ids = set(st.completed_module_ids if st else [])
        mods = db.query(Module).filter(Module.subject_id == sub.id, Module.is_deleted == False).order_by(Module.module_number).all()
        next_mod = next((m for m in mods if m.id not in done_ids), None)
        if next_mod:
            academic_pool.append({
                "title": f"{sub.code}: {next_mod.title}",
                "subject_id": sub.id,
                "module_id": next_mod.id,
                "duration": int(min(90, next_mod.estimated_hours * 20)),
                "hard_deadline": next_date_for_subject(my_events, sub.code, today),
                "priority": float(sub.priority),
            })

    drives = db.query(Drive).filter(Drive.is_deleted == False, Drive.status == "Published").all()
    career_pool = [
        {"title": f"Prep for {d.company_name}: {d.role} skills", "drive_id": d.id, "duration": 60, "hard_deadline": d.drive_date, "priority": 7.4}
        for d in drives[:3]
    ]
    if not career_pool:
        career_pool.append({"title": "Skill practice & diagnostic prep", "drive_id": None, "duration": 60, "hard_deadline": None, "priority": 6.5})

    # Self-learning: courses/skills/projects the student chose to learn on their own
    learning_pool = []
    for tg in db.query(LearningTarget).filter(LearningTarget.user_id == user.id).all():
        done_min = sum(
            (t.actual_minutes or t.duration_minutes)
            for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.title == f"Learn: {tg.title}", TaskItem.status == "done").all()
        )
        remaining_min = max(0.0, tg.total_hours_needed * 60 - done_min)
        if remaining_min <= 0:
            continue
        if tg.hard_deadline:
            span = max(1, (date.fromisoformat(tg.hard_deadline) - today).days)
        elif tg.mode == "hours_per_week":
            span = max(1, int(round(tg.total_hours_needed / max(tg.value, 0.5) * 7)))
        else:
            span = max(1, int(tg.value))
        daily = int(min(max(remaining_min / span, 30), sp.session_minutes * 2, remaining_min))
        learning_pool.append({"title": f"Learn: {tg.title}", "minutes": max(25, daily), "deadline": tg.hard_deadline,
                              "priority": 6.0 + min(tg.priority_rank, 5) * 0.3,
                              "course_id": tg.ref_id if tg.target_type == "course" else None,
                              "project_id": tg.ref_id if tg.target_type == "project" else None})

    created = 0
    for idx, d_str in enumerate(week_dates):
        for lp in learning_pool:
            if lp["deadline"] and d_str > lp["deadline"]:
                continue
            db.add(TaskItem(user_id=user.id, title=lp["title"], kind="learning", scheduled_date=d_str,
                            duration_minutes=lp["minutes"], priority_score=lp["priority"], hard_deadline=lp["deadline"],
                            course_id=lp["course_id"], project_id=lp["project_id"]))
            created += 1
        if academic_pool:
            a = academic_pool[idx % len(academic_pool)]
            db.add(
                TaskItem(
                    user_id=user.id,
                    title=a["title"],
                    kind="academic",
                    scheduled_date=d_str,
                    duration_minutes=min(sp.session_minutes, a["duration"]),
                    priority_score=a["priority"],
                    hard_deadline=a["hard_deadline"],
                    subject_id=a["subject_id"],
                    module_id=a["module_id"],
                )
            )
            created += 1
        c = career_pool[idx % len(career_pool)]
        db.add(
            TaskItem(
                user_id=user.id,
                title=c["title"],
                kind="career",
                scheduled_date=d_str,
                duration_minutes=min(sp.session_minutes, c["duration"]),
                priority_score=c["priority"],
                hard_deadline=c["hard_deadline"],
                drive_id=c["drive_id"],
            )
        )
        created += 1
    db.commit()
    return {"generated_tasks": created, "balance": ctx["balance"]}


HARD_LAYERS = {"L3_travel": "travel", "L4_classes": "class", "L5_calendar": "a calendar event", "L6_life": "something you marked busy"}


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
        what = HARD_LAYERS.get(b["layer"])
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


@router.post("/tasks")
def create_task(req: CreateTaskReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    date_str = req.scheduled_date or today_ist().isoformat()
    fixed = bool(req.start_time and req.end_time)
    dur = req.duration_minutes
    before = _plan_snapshot(user, db, date_str) if fixed else None
    if fixed:
        s_m, e_m = _hm(req.start_time), _hm(req.end_time)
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
        note, shifts = _ripple_note(t.id, before, _plan_snapshot(user, db, date_str), f"Added at {t.start_time}-{t.end_time}.")
    db.commit()
    db.refresh(t)
    return {"id": t.id, "title": t.title, "note": note, **shifts}


@router.put("/tasks/{task_id}/window")
def set_task_window(task_id: int, req: TaskWindowReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Move or resize a task on the day wheel. It stays exactly there; later tasks are pushed later (or pulled earlier) around it."""
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    if t.status == "done":
        raise HTTPException(status_code=400, detail="This task is already done. Undo it first to move it.")
    s_m, e_m = _hm(req.start_time), _hm(req.end_time)
    _check_window(db, user, t.scheduled_date, s_m, e_m, t.id)
    before = _plan_snapshot(user, db, t.scheduled_date)
    prev = {"start_time": t.start_time if t.fixed else None, "end_time": t.end_time if t.fixed else None, "fixed": bool(t.fixed), "duration_minutes": t.duration_minutes}
    t.fixed, t.start_time, t.end_time, t.duration_minutes = True, _hhmm(s_m), _hhmm(e_m), e_m - s_m
    db.flush()
    note, shifts = _ripple_note(t.id, before, _plan_snapshot(user, db, t.scheduled_date), f"{t.title} now {t.start_time}-{t.end_time}.")
    db.commit()
    return {"id": t.id, "note": note, "previous": prev, **shifts}


@router.put("/tasks/{task_id}/unfix")
def unfix_task_window(task_id: int, req: UnfixReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Let Lakshya place the task automatically again (optionally restoring its earlier length)."""
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    before = _plan_snapshot(user, db, t.scheduled_date)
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
        t.status = "done"
    elif req.status == "pending":  # undo a mistaken Done
        t.status, t.start_time, t.end_time, t.actual_minutes, t.fixed = "pending", None, None, None, False
    else:
        t.status = req.status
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


@router.post("/tasks/{task_id}/extend")
def extend_task_time(task_id: int, req: ExtendTaskReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Give a task more time. Later tasks slide later; whatever no longer fits today is reported so it can be postponed."""
    t = db.query(TaskItem).filter(TaskItem.id == task_id, TaskItem.user_id == user.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    if t.status == "done":
        raise HTTPException(status_code=400, detail="This task is already done. Undo it first to give it more time.")

    def starts() -> tuple[dict[int, str], set[int]]:
        tl = get_day_timeline(t.scheduled_date, user=user, db=db)
        first: dict[int, str] = {}
        for b in tl["blocks"]:
            if b.get("task_id") and b.get("task_status") != "done":
                first.setdefault(b["task_id"], b["start_hhmm"])
        return first, {u["id"] for u in tl["unplaced_tasks"] if u.get("id")}

    before, before_unplaced = starts()
    t.duration_minutes = min(480, t.duration_minutes + req.extra_minutes)
    if t.fixed and t.start_time:
        t.end_time = _hhmm(min(1439, _hm(t.start_time) + t.duration_minutes))
    db.flush()
    after, after_unplaced = starts()
    db.commit()
    shifted = sum(1 for k, v in after.items() if k != t.id and before.get(k) not in (None, v))
    newly_out = [u for u in after_unplaced - before_unplaced if u != t.id]
    note = f"Added {req.extra_minutes} min."
    if shifted:
        note += f" {shifted} later task(s) moved."
    if newly_out:
        note += f" {len(newly_out)} task(s) no longer fit today. You can postpone them to tomorrow."
    return {"id": t.id, "duration_minutes": t.duration_minutes, "shifted": shifted, "no_longer_fit": newly_out, "note": note}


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
    ]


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
) -> dict[str, Any]:
    """Re-pack the pending tasks of the next `horizon` days around the given changes (nothing is saved)."""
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
        after = build_day_layers(d, routine, classes, events, life_events, exceptions, ov, sp.commute_revision)
        builders[d.isoformat()] = after
        if new_life or extra_calendar_events or extra_exceptions:
            before = build_day_layers(d, routine, classes, base_events, base_life, base_exc, ov, sp.commute_revision)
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
            "duration_minutes": t.duration_minutes,
            "status": t.status,
            "pinned": t.pinned,
            "priority_score": t.priority_score,
            "hard_deadline": t.hard_deadline,
        }
        for t in db.query(TaskItem).filter(TaskItem.user_id == user.id, TaskItem.scheduled_date.in_(horizon_dates)).all()
    ]
    res = preview_reschedule(
        event_title=event_title,
        start_date=start_d,
        days_horizon=horizon,
        day_builders=builders,
        existing_tasks=tasks,
        max_study_hours=sp.max_study_hours_per_day,
        buffer_minutes=sp.buffer_minutes,
    )
    res["day_impacts"] = day_impacts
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
    after_snap = []
    for mt in preview["moved_tasks"]:
        t = db.get(TaskItem, mt["id"])
        if t and t.user_id == user.id:
            before_snap.append({"id": t.id, "scheduled_date": t.scheduled_date, "start_time": t.start_time})
            t.scheduled_date = mt["to_date"]
            t.start_time = mt.get("start_time")
            t.end_time = mt.get("end_time")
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
            dl = build_day_layers(d, _routine_dict(db, user.id, kind), classes, events, life_events)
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
            "title": tg.title,
            "mode": tg.mode,
            "value": tg.value,
            "total_hours_needed": tg.total_hours_needed,
            "hard_deadline": tg.hard_deadline,
            "feasibility": feas,
        })
    return out


@router.post("/targets")
def create_learning_target(req: LearningTargetReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tg = LearningTarget(user_id=user.id, **req.model_dump())
    db.add(tg)
    db.commit()
    db.refresh(tg)
    return {"id": tg.id}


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
    )
    prev["effects"] = {"busy_blocks": len(eff["life"]), "holidays": len(eff["calendar"]), "class_changes": len(eff["exceptions"])}
    return prev


@router.post("/planner/apply")
def planner_apply(req: PlannerApplyReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Save the changes, then move study tasks around them. Undo restores everything."""
    prof = _get_profile(db, user)
    classes = _all_class_slots(db, user.id, prof)
    eff = _changes_to_effects(req.changes, classes)
    start = min(c.start_date for c in req.changes)
    end = max((c.end_date or c.start_date) for c in req.changes)
    horizon = min(14, max(7, (date.fromisoformat(end) - date.fromisoformat(start)).days + 4))

    # Plan against the new situation first, then save everything together
    prev = _build_reschedule_preview_for_user(
        db, user, "Your update", start, extra_life_events=eff["life"], extra_calendar_events=eff["calendar"],
        extra_exceptions=eff["exceptions"], horizon=horizon,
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
    for mt in prev["moved_tasks"]:
        t = db.get(TaskItem, mt["id"]) if mt.get("id") else None
        if t and t.user_id == user.id:
            before_snap.append({"id": t.id, "scheduled_date": t.scheduled_date, "start_time": t.start_time})
            if t.scheduled_date != mt["to_date"]:
                moved += 1
            t.scheduled_date, t.start_time, t.end_time = mt["to_date"], mt.get("start_time"), mt.get("end_time")

    summary = "; ".join(c.title for c in req.changes)
    why = f"{summary}. Moved {moved} study task(s)." + (f" {len(prev['unfit_tasks'])} could not fit." if prev["unfit_tasks"] else "")
    db.add(RescheduleLog(user_id=user.id, reason=why, snapshot_before=before_snap, snapshot_after=created))
    db.commit()
    return {"applied": True, "moved": moved, "unfit": len(prev["unfit_tasks"]), "why_changed": why, "first_date": start}


# --- Week strip / overview for the Daily Plan header ---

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
        day = build_day_layers(d, _routine_dict(db, user.id, kind), classes, events, life, exc, None, sp.commute_revision)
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
