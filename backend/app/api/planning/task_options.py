import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.planning.roadmap import MinPlanIn, WhyOut
from app.services.planning import public as planning
from app.services.planning import why_task_service

router = APIRouter(prefix="/roadmap", tags=["roadmap"])


@router.put("/min-plan", status_code=status.HTTP_204_NO_CONTENT)
def min_plan(body: MinPlanIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    planning.set_min_plan(db, user.id, body.enabled)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/tasks/{task_id}/why", response_model=WhyOut)
def why(task_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    out = why_task_service.why(db, user.id, task_id)
    if out is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This task was not found.")
    return out
