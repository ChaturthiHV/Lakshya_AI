import math
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contracts.academics_contract import AttendanceDTO
from app.models.academics.attendance import Attendance
from app.models.academics.subject import Subject
from app.services.academics import subject_service
from planner import config as C


class AttendanceError(Exception):
    pass


def classes_needed(held: int, attended: int, threshold: float = C.ATTENDANCE_THRESHOLD) -> int:
    """Consecutive classes to attend (with none missed) to reach the threshold."""
    if held <= 0 or threshold >= 100:
        return 0
    pct = 100 * attended / held
    if pct >= threshold:
        return 0
    return max(0, math.ceil((threshold * held - 100 * attended) / (100 - threshold)))


def _dto(s: Subject, row: Attendance | None) -> AttendanceDTO:
    held, att = (row.held, row.attended) if row else (0, 0)
    pct = round(100 * att / held, 1) if held > 0 else None
    alert = pct is not None and pct < C.ATTENDANCE_THRESHOLD
    return AttendanceDTO(s.subject_id, s.code, s.name, held, att, pct, C.ATTENDANCE_THRESHOLD, alert, classes_needed(held, att) if alert else 0)


def attendance_for(db: Session, user_id: uuid.UUID, branch: str | None, semester: int | None) -> list[AttendanceDTO]:
    subjects = subject_service.subjects_for_student(db, branch, semester)
    ids = [s.subject_id for s in subjects]
    rows = {r.subject_id: r for r in db.scalars(select(Attendance).where(Attendance.user_id == user_id, Attendance.subject_id.in_(ids)))} if ids else {}
    return [_dto(s, rows.get(s.subject_id)) for s in subjects]


def as_dict(d: AttendanceDTO) -> dict:
    return {
        "subject_id": d.subject_id, "subject_code": d.subject_code, "subject_name": d.subject_name, "held": d.held,
        "attended": d.attended, "percentage": d.percentage, "threshold": d.threshold, "alert": d.alert, "classes_needed": d.classes_needed,
    }


def save_attendance(db: Session, user_id: uuid.UUID, branch: str | None, semester: int | None, subject_id: str, held: int, attended: int) -> dict:
    if attended > held:
        raise AttendanceError("Classes attended cannot be more than classes held.")
    subject = db.get(Subject, subject_id)
    if subject is None or subject not in subject_service.subjects_for_student(db, branch, semester):
        raise AttendanceError("This subject is not part of your branch and semester.")
    row = db.get(Attendance, (user_id, subject_id)) or Attendance(user_id=user_id, subject_id=subject_id)
    row.held, row.attended = held, attended
    db.add(row)
    db.commit()
    return as_dict(_dto(subject, row))
