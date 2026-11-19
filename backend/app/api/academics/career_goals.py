from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.academics.career_goal import BranchOut, CareerGoalOut
from app.services.academics import skill_mapping_service, subject_service

router = APIRouter(tags=["career-goals"])


@router.get("/branches", response_model=list[BranchOut])
def branches(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subject_service.list_branches(db)


@router.get("/career-goals", response_model=list[CareerGoalOut])
def career_goals(branch: str | None = Query(default=None, max_length=20), _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [{"goal_id": g.goal_id, "name": g.name, "description": g.description or None} for g in skill_mapping_service.goals_for_branch(db, branch)]
