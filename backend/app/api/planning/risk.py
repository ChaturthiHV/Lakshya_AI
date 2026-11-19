from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import today_local
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.planning.progress import RiskOut
from app.services.planning import risk_service

router = APIRouter(prefix="/risk", tags=["risk"])


@router.get("", response_model=RiskOut)
def risk(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = risk_service.compute(db, user.id, today_local())
    return {"status": r.status, "reasons": r.reasons}
