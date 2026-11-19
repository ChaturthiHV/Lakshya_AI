from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.student.assessment import AttemptOut, QuizOut, SubmitIn, SubmitOut
from app.services.student import assessment_service as svc

router = APIRouter(prefix="/assessment", tags=["assessment"])


@router.get("/quiz", response_model=QuizOut)
def quiz(goal_id: str = Query(min_length=1, max_length=60), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return svc.build_quiz(db, user, goal_id)
    except svc.AssessmentError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/submit", response_model=SubmitOut)
def submit(body: SubmitIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return svc.submit(db, user, body)
    except svc.AssessmentError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.get("/attempts", response_model=list[AttemptOut])
def attempts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.list_attempts(db, user)
