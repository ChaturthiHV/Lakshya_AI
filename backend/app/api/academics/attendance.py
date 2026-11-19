from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.academics.attendance import AttendanceIn, AttendanceOut
from app.services.academics import attendance_service as svc
from app.services.student import public as student

router = APIRouter(prefix="/attendance", tags=["attendance"])


@router.get("", response_model=list[AttendanceOut])
def list_attendance(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = student.get_profile(db, user.id)
    return [svc.as_dict(a) for a in svc.attendance_for(db, user.id, p.branch, p.semester)]


@router.put("/{subject_id}", response_model=AttendanceOut)
def save(subject_id: str, body: AttendanceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = student.get_profile(db, user.id)
    try:
        return svc.save_attendance(db, user.id, p.branch, p.semester, subject_id, body.held, body.attended)
    except svc.AttendanceError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
