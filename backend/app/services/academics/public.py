"""What other modules may use from academics. Import this file, never the models or other services."""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.contracts.academics_contract import AttendanceDTO, GapItemDTO, GoalSkillDTO, SubjectDTO
from app.models.academics.skill import Skill
from app.services.academics import attendance_service, feasibility_service, gap_service, skill_mapping_service, subject_service
from app.services.student import public as student


def branch_exists(db: Session, code: str) -> bool:
    return subject_service.branch_exists(db, code)


def goal_exists(db: Session, goal_id: str, branch: str | None = None) -> bool:
    return skill_mapping_service.goal_available(db, goal_id, branch)


def skill_exists(db: Session, skill_id: str) -> bool:
    return db.get(Skill, skill_id) is not None


def get_skill_catalog(db: Session) -> list[tuple[str, str]]:
    return skill_mapping_service.skill_catalog(db)


def get_skill_names(db: Session, ids: list[str]) -> dict[str, str]:
    return skill_mapping_service.skill_names(db, ids)


def get_goal_skills(db: Session, goal_id: str) -> list[GoalSkillDTO]:
    return skill_mapping_service.goal_skills(db, goal_id)


def get_subjects(db: Session, user_id: uuid.UUID) -> list[SubjectDTO]:
    p = student.get_profile(db, user_id)
    return subject_service.subject_dtos(db, user_id, p.branch, p.semester) if p else []


def get_attendance(db: Session, user_id: uuid.UUID) -> list[AttendanceDTO]:
    p = student.get_profile(db, user_id)
    return attendance_service.attendance_for(db, user_id, p.branch, p.semester) if p else []


def get_attendance_alerts(db: Session, user_id: uuid.UUID) -> list[dict]:
    return [attendance_service.as_dict(a) for a in get_attendance(db, user_id) if a.alert]


def get_skill_gap(db: Session, user_id: uuid.UUID) -> tuple[str, list[GapItemDTO]]:
    p = student.get_profile(db, user_id)
    if not p or not p.career_goal_id:
        return "", []
    return gap_service.compute_gap(db, p.career_goal_id, student.get_skill_levels(db, user_id))


def check_feasibility(db: Session, user_id: uuid.UUID, target: date, today: date) -> dict:
    p = student.get_profile(db, user_id)
    _, gap = get_skill_gap(db, user_id)
    return feasibility_service.check(db, gap, p.weekly_hours if p else None, target, today)


def subject_code_exists(db: Session, code: str) -> bool:
    from sqlalchemy import select

    from app.models.academics.subject import Subject

    return db.scalar(select(Subject.subject_id).where(Subject.code == code).limit(1)) is not None


def get_subject_skill_ids(db: Session, code: str) -> list[str]:
    from sqlalchemy import select

    from app.models.academics.skill import SubjectSkill
    from app.models.academics.subject import Subject

    return list(
        db.scalars(
            select(SubjectSkill.skill_id).join(Subject, Subject.subject_id == SubjectSkill.subject_id).where(Subject.code == code)
        ).unique()
    )
