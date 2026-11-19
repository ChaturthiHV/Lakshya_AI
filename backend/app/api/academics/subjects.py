from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.academics.subject import SubjectInputsIn, SubjectOut
from app.services.academics import subject_service
from app.services.student import public as student

router = APIRouter(prefix="/subjects", tags=["subjects"])


@router.get("", response_model=list[SubjectOut])
def list_subjects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = student.get_profile(db, user.id)
    return subject_service.subjects_out(db, user.id, p.branch, p.semester)


@router.put("/{subject_id}/inputs", response_model=SubjectOut)
def save_inputs(subject_id: str, body: SubjectInputsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = student.get_profile(db, user.id)
    try:
        return subject_service.save_inputs(db, user.id, p.branch, p.semester, subject_id, body)
    except subject_service.SubjectError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
