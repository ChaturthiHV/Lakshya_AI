from datetime import date

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import today_local
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.planning.roadmap import DayOut, WeekOut
from app.services.planning import reschedule_service, roadmap_service

router = APIRouter(prefix="/roadmap", tags=["roadmap"])


@router.get("/week", response_model=WeekOut)
def week(start: date | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return roadmap_service.week_view(db, user.id, start)


@router.get("/today", response_model=DayOut)
def today(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    view = roadmap_service.week_view(db, user.id, None)
    d = today_local().isoformat()
    return next(day for day in view["days"] if day["date"] == d)


@router.post("/regenerate", status_code=status.HTTP_204_NO_CONTENT)
def regenerate(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    reschedule_service.reschedule_user(db, user.id, today_local())
    return Response(status_code=status.HTTP_204_NO_CONTENT)
