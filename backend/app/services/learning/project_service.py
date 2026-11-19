"""Projects (features 69, 70, 71): VTU mini and major project ideas."""
from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning.project import Project, ProjectSkill
from app.services.learning.resource_service import in_window


def project_skills(db: Session, project_ids: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    if project_ids:
        for ps in db.scalars(select(ProjectSkill).where(ProjectSkill.project_id.in_(project_ids))):
            out[ps.project_id].append(ps.skill_id)
    return out


def project_dict(p: Project, skill_names: list[str]) -> dict:
    return {
        "project_id": p.project_id, "title": p.title, "project_type": p.project_type,
        "difficulty_level": p.difficulty_level, "min_semester": p.min_semester, "description": p.description,
        "repo_url": p.repo_url, "licence": p.licence, "skills": skill_names,
    }


def list_projects(db: Session, level_match: bool, student_level: int, semester: int | None, names: dict[str, str]) -> list[dict]:
    projects = list(db.scalars(select(Project).order_by(Project.min_semester, Project.title)))
    skills = project_skills(db, [p.project_id for p in projects])
    out = []
    for p in projects:
        if level_match:
            if not in_window(p.difficulty_level, student_level):
                continue
            if semester and p.min_semester > semester:
                continue
        out.append(project_dict(p, [names.get(s, s) for s in skills.get(p.project_id, [])]))
    return out
