from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import today_local
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.academics.skill_gap import FeasibilityOut, SkillGapOut
from app.services.academics import gap_service
from app.services.academics import public as academics

router = APIRouter(prefix="/skill-gap", tags=["skill-gap"])


@router.get("", response_model=SkillGapOut)
def skill_gap(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    name, items = academics.get_skill_gap(db, user.id)
    return {"goal_name": name, "items": [gap_service.gap_dict(i) for i in items]}


@router.get("/feasibility", response_model=FeasibilityOut)
def feasibility(target_date: date = Query(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return academics.check_feasibility(db, user.id, target_date, today_local())
