"""Small helpers shared by the learning routers (kept out of the router loader: no `router` here)."""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.contracts.profile_contract import ProfileDTO
from app.services.academics import public as academics
from app.services.student import public as student


def student_level(db: Session, user_id: uuid.UUID, profile: ProfileDTO, subject_code: str | None = None) -> int:
    """0-4. Mean of the student's levels over the skills of one subject, else over the career goal's skills."""
    levels = student.get_skill_levels(db, user_id)
    ids: list[str] = []
    if subject_code:
        ids = academics.get_subject_skill_ids(db, subject_code)
    if not ids and profile.career_goal_id:
        ids = [g.skill_id for g in academics.get_goal_skills(db, profile.career_goal_id)]
    if not ids:
        return 0
    return int(round(sum(levels.get(i, 0) for i in ids) / len(ids)))
