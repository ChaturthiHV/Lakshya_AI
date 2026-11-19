"""Project recommender (feature 68): projects that train the student's open gap skills.
Rule-based and explainable; the 'reason' only states facts that are in the data."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning.project import Project
from app.services.learning import project_service
from app.services.learning.resource_service import in_window

MAX_RESULTS = 6


def recommend(
    db: Session,
    open_gap: dict[str, bool],  # skill_id -> is high priority
    names: dict[str, str],
    student_level: int,
    semester: int | None,
) -> list[dict]:
    if not open_gap:
        return []
    projects = list(db.scalars(select(Project)))
    skills = project_service.project_skills(db, [p.project_id for p in projects])
    scored = []
    for p in projects:
        if not in_window(p.difficulty_level, student_level):
            continue
        if semester and p.min_semester > semester:
            continue
        covered = [s for s in skills.get(p.project_id, []) if s in open_gap]
        if not covered:
            continue
        score = sum(2 if open_gap[s] else 1 for s in covered)
        scored.append((score, p, covered))
    scored.sort(key=lambda t: (-t[0], t[1].title))
    out = []
    for _, p, covered in scored[:MAX_RESULTS]:
        d = project_service.project_dict(p, [names.get(s, s) for s in skills.get(p.project_id, [])])
        shown = ", ".join(names.get(s, s) for s in covered[:4])
        d["reason"] = f"Covers {len(covered)} skill{'s' if len(covered) != 1 else ''} you still need: {shown}."
        out.append(d)
    return out
