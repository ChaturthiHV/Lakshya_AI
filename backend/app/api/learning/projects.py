from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.learning._helpers import student_level
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.learning.project import ProjectOut
from app.services.academics import public as academics
from app.services.learning import project_recommender, project_service
from app.services.student import public as student

router = APIRouter(prefix="/projects", tags=["projects"])


def _names(db: Session) -> dict[str, str]:
    return dict(academics.get_skill_catalog(db))


@router.get("", response_model=list[ProjectOut])
def projects(level_match: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = student.get_profile(db, user.id)
    level = student_level(db, user.id, p) if level_match else 0
    return project_service.list_projects(db, level_match, level, p.semester, _names(db))


@router.get("/recommended", response_model=list[ProjectOut])
def recommended(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = student.get_profile(db, user.id)
    _, gap = academics.get_skill_gap(db, user.id)
    open_gap = {g.skill_id: g.high_priority for g in gap if g.status != "ok"}
    return project_recommender.recommend(db, open_gap, _names(db), student_level(db, user.id, p), p.semester)
