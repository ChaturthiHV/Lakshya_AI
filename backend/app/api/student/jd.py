import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core import gemini
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.student.jd import AnalyzeIn, AnalyzeOut, RoleGapOut, SaveIn, SaveOut
from app.services.student import jd_service, role_gap_service

router = APIRouter(prefix="/jd", tags=["jd"])


@router.post("/analyze", response_model=AnalyzeOut)
def analyze(body: AnalyzeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return jd_service.analyze(db, user, body)
    except gemini.GeminiUnavailable as e:
        raise gemini.unavailable_http(e)
    except jd_service.JDError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


@router.post("/save", response_model=SaveOut)
def save(body: SaveIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return jd_service.save(db, user, body)
    except jd_service.JDError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.get("/{analysis_id}/role-gap", response_model=RoleGapOut)
def role_gap(analysis_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = jd_service.get_owned(db, user, analysis_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This analysis was not found.")
    return role_gap_service.role_gap(db, row)
