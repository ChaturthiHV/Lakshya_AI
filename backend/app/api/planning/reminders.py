import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.planning.reminder import ReminderOut
from app.services.planning import reminder_service

router = APIRouter(prefix="/reminders", tags=["reminders"])


@router.get("", response_model=list[ReminderOut])
def list_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return reminder_service.list_for(db, user.id)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    reminder_service.mark_all_read(db, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{reminder_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read_one(reminder_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not reminder_service.mark_read(db, user.id, reminder_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
