"""What other modules may use from learning. Import this file, never the models or other services."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.contracts.learning_contract import LinkDTO
from app.services.learning import course_service, resource_service


def get_link_for_task(
    db: Session, student_level: int, subject_code: str | None = None, skill_id: str | None = None
) -> LinkDTO | None:
    """Recommended link for a task (feature 42). Subject tasks use curated links, career tasks use courses."""
    if subject_code:
        return resource_service.best_link_for_subject(db, subject_code, student_level)
    if skill_id:
        return course_service.best_course_link(db, skill_id, student_level)
    return None


def get_skill_durations(db: Session, skill_ids: list[str]) -> dict[str, int]:
    return course_service.skill_durations(db, skill_ids)
