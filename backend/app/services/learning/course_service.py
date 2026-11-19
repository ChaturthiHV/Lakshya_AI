"""Courses (features 77, 78): upskilling suggestions matched to level and available time."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contracts.learning_contract import LinkDTO
from app.models.learning.course import Course
from app.services.learning.resource_service import in_window
from planner import config as C

COURSE_FIT_WEEKS = 12  # named assumption: a course should be finishable within about a quarter


def _out(c: Course) -> dict:
    return {
        "course_id": c.course_id, "title": c.title, "provider": c.provider, "url": c.url,
        "duration_hours": c.duration_hours, "cost": c.cost, "level": c.level, "language": c.language,
        "date_checked": c.date_checked.isoformat() if c.date_checked else None,
    }


def list_courses(db: Session, skill_id: str | None = None, level: str | None = None) -> list[dict]:
    q = select(Course).order_by(Course.skill_id, Course.title)
    if skill_id:
        q = q.where(Course.skill_id == skill_id)
    if level:
        q = q.where(Course.level == level)
    return [_out(c) for c in db.scalars(q)]


def courses_for_skill(db: Session, skill_id: str, student_level: int | None, weekly_hours: float | None) -> list[dict]:
    """student_level None = no level filter. weekly_hours None = no time filter."""
    out = []
    for c in db.scalars(select(Course).where(Course.skill_id == skill_id).order_by(Course.duration_hours, Course.title)):
        if student_level is not None and not in_window(c.level, student_level):
            continue
        if weekly_hours and c.duration_hours is not None:
            budget = weekly_hours * (1 - C.ACADEMIC_SHARE_DEFAULT) * COURSE_FIT_WEEKS
            if c.duration_hours > budget:
                continue
        out.append(_out(c))
    return out


def skill_durations(db: Session, skill_ids: list[str]) -> dict[str, int]:
    """Minutes of the shortest curated course per skill. Skills with none are left out (never guessed)."""
    if not skill_ids:
        return {}
    best: dict[str, int] = {}
    for c in db.scalars(select(Course).where(Course.skill_id.in_(skill_ids))):
        if c.duration_hours:
            m = int(round(c.duration_hours * 60))
            if c.skill_id not in best or m < best[c.skill_id]:
                best[c.skill_id] = m
    return best


def best_course_link(db: Session, skill_id: str, student_level: int) -> LinkDTO | None:
    cs = [c for c in db.scalars(select(Course).where(Course.skill_id == skill_id)) if in_window(c.level, student_level)]
    if not cs:
        return None
    c = min(cs, key=lambda c: (c.duration_hours or 10**6, c.course_id))
    return LinkDTO(c.title, c.url, int(round(c.duration_hours * 60)) if c.duration_hours else None)
