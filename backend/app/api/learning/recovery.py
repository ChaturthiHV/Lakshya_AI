from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.learning.copilot import RecoveryOut
from app.services.learning import recovery_service

router = APIRouter(prefix="/copilot", tags=["copilot"])


@router.get("/recovery", response_model=RecoveryOut)
def recovery(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return recovery_service.recovery_message(db, user)
