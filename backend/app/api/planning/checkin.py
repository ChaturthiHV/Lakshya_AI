from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.planning.checkin import CheckinIn, CheckinOut
from app.services.planning import checkin_service

router = APIRouter(prefix="/checkin", tags=["checkin"])


@router.post("", response_model=CheckinOut)
def checkin(body: CheckinIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return checkin_service.check_in(db, user.id, body.task_id, body.status)
    except checkin_service.CheckinError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
