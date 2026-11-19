from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.academics.graph import GraphOut
from app.services.academics import graph_service
from app.services.student import public as student

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("", response_model=GraphOut, response_model_by_alias=True)
def graph(goal_id: str = Query(min_length=1, max_length=60), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = student.get_profile(db, user.id)
    out = graph_service.build(db, goal_id, student.get_skill_levels(db, user.id), p.branch)
    if out is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This career goal was not found.")
    return out
