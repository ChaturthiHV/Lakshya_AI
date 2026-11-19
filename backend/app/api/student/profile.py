from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.student.profile import ProfileIn, ProfileOut, SkillLevelOut
from app.services.student import profile_service

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileOut)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return profile_service.profile_dict(profile_service.ensure_profile(db, user), user)


@router.put("", response_model=ProfileOut)
def put_profile(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        profile = profile_service.update_profile(db, user, body)
    except profile_service.ProfileError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    return profile_service.profile_dict(profile, user)


@router.get("/skill-levels", response_model=list[SkillLevelOut])
def skill_levels(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return profile_service.skill_levels_for(db, user)
