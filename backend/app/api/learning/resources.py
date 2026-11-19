from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.learning._helpers import student_level
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.learning.resource import ResourceOut, VtuLinkOut
from app.services.learning import resource_service
from app.services.student import public as student

router = APIRouter(prefix="/resources", tags=["resources"])


@router.get("", response_model=list[ResourceOut])
def resources(
    subject_code: str | None = Query(default=None, max_length=20),
    level_match: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    level = 0
    if level_match:
        level = student_level(db, user.id, student.get_profile(db, user.id), subject_code)
    return resource_service.list_links(db, subject_code, level_match, level)


@router.get("/vtu", response_model=list[VtuLinkOut])
def vtu(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return resource_service.list_vtu_links(db)
