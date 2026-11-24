"""What other modules may use from the student module. Import this file, never the models or services."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contracts.profile_contract import ProfileDTO
from app.models.student.profile import SkillLevel
from app.models.student.user import User
from app.services.student import profile_service


def get_profile(db: Session, user_id: uuid.UUID) -> ProfileDTO | None:
    user = db.get(User, user_id)
    if user is None:
        return None
    p = profile_service.ensure_profile(db, user)
    return ProfileDTO(
        user_id=user.id,
        pseudonym_id=p.pseudonym_id,
        branch=p.branch,
        semester=p.semester,
        interests=list(p.interests or []),
        weekly_hours=p.weekly_hours,
        career_goal_id=p.career_goal_id,
        career_goal_ids=profile_service._goal_ids(p),
        skill_ids=list(p.skill_ids or []),
        gemini_allowed=user.gemini_allowed,
    )


def get_skill_levels(db: Session, user_id: uuid.UUID) -> dict[str, int]:
    return {r.skill_id: r.level for r in db.scalars(select(SkillLevel).where(SkillLevel.user_id == user_id))}


def list_active_student_ids(db: Session) -> list[uuid.UUID]:
    return list(db.scalars(select(User.id).where(User.role == "student", User.is_active.is_(True)).order_by(User.created_at)))


def get_user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)
