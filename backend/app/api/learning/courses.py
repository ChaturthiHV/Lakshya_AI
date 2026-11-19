from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.learning._helpers import student_level
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models.student.user import User
from app.schemas.learning.course import CourseOut, SkillCoursesOut
from app.services.academics import public as academics
from app.services.learning import course_service
from app.services.student import public as student

router = APIRouter(prefix="/courses", tags=["courses"])


@router.get("/suggestions", response_model=list[SkillCoursesOut])
def suggestions(fit: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = student.get_profile(db, user.id)
    _, gap = academics.get_skill_gap(db, user.id)
    out = []
    for g in gap:
        if g.status == "ok":
            continue
        level = g.current_level if fit else None  # a course for a skill is judged against that skill's own level
        courses = course_service.courses_for_skill(db, g.skill_id, level, p.weekly_hours if fit else None)
        if courses:
            out.append({"skill_id": g.skill_id, "name": g.name, "courses": courses})
    return out


@router.get("", response_model=list[CourseOut])
def courses(skill_id: str | None = Query(default=None, max_length=60), level: str | None = Query(default=None, max_length=20), _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return course_service.list_courses(db, skill_id, level)
