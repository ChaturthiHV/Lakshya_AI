from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import today_local
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.planning.progress import ProgressOut
from app.services.planning import progress_service

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("", response_model=ProgressOut)
def progress(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return progress_service.get_progress(db, user.id, today_local())
