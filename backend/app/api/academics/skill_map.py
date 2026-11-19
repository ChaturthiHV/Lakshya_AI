from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.academics.career_goal import SkillOut
from app.services.academics import skill_mapping_service

router = APIRouter(tags=["skills"])


@router.get("/skills", response_model=list[SkillOut])
def skills(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [{"skill_id": i, "name": n} for i, n in skill_mapping_service.skill_catalog(db)]
