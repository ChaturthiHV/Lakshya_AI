"""Builds the response of GET /graph: goal, skill and subject nodes with prerequisite edges."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.academics.career_goal import CareerGoal
from app.models.academics.skill import SubjectSkill
from app.models.academics.subject import Subject
from app.services.academics import graph_builder, prerequisite_blocker, skill_mapping_service


def build(db: Session, goal_id: str, levels: dict[str, int], branch: str | None) -> dict | None:
    goal = db.get(CareerGoal, goal_id)
    if goal is None:
        return None
    g = graph_builder.load_graph(db)
    goal_skills = skill_mapping_service.goal_skills(db, goal_id)
    skill_ids = {s.skill_id for s in goal_skills}
    for s in list(skill_ids):
        skill_ids |= graph_builder.prerequisite_closure(g, s)
    names = skill_mapping_service.skill_names(db, list(skill_ids))

    nodes = [{"id": f"goal:{goal_id}", "label": goal.name, "type": "goal", "level": None, "locked": False}]
    edges = []
    for sid in sorted(skill_ids, key=lambda i: names.get(i, i)):
        nodes.append(
            {"id": f"skill:{sid}", "label": names.get(sid, sid), "type": "skill", "level": levels.get(sid, 0),
             "locked": prerequisite_blocker.is_blocked(g, sid, levels)}
        )
    for a, b in g.edges:
        if a in skill_ids and b in skill_ids:
            edges.append({"from": f"skill:{a}", "to": f"skill:{b}"})
    for s in goal_skills:
        edges.append({"from": f"skill:{s.skill_id}", "to": f"goal:{goal_id}"})

    q = select(SubjectSkill, Subject).join(Subject, Subject.subject_id == SubjectSkill.subject_id).where(SubjectSkill.skill_id.in_(skill_ids))
    if branch:
        q = q.where(Subject.branch_code == branch.upper())
    seen: set[str] = set()
    for m, subj in db.execute(q).all():
        if subj.subject_id not in seen:
            seen.add(subj.subject_id)
            nodes.append({"id": f"subject:{subj.subject_id}", "label": subj.name, "type": "subject", "level": None, "locked": False})
        edges.append({"from": f"subject:{subj.subject_id}", "to": f"skill:{m.skill_id}"})
    return {"nodes": nodes, "edges": edges}
