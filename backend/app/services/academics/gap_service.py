"""Skill-gap analysis (feature 8) with prerequisite blocking (feature 10)."""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.contracts.academics_contract import GapItemDTO
from app.models.academics.career_goal import CareerGoal
from app.services.academics import graph_builder, prerequisite_blocker, skill_mapping_service
from planner import config as C


def _status(current: int, target: int) -> str:
    if current >= target:
        return "ok"
    return "missing" if current == 0 else "weak"


def compute_gap(db: Session, goal_id: str, levels: dict[str, int]) -> tuple[str, list[GapItemDTO]]:
    goal = db.get(CareerGoal, goal_id)
    if goal is None:
        return "", []
    goal_skills = skill_mapping_service.goal_skills(db, goal_id)
    g = graph_builder.load_graph(db)

    wanted: dict[str, tuple[int, bool]] = {s.skill_id: (s.target_level, s.importance == "must_have") for s in goal_skills}
    # Unmet prerequisites of goal skills are part of the gap too, otherwise a locked skill could never open.
    for s in goal_skills:
        for pre in graph_builder.prerequisite_closure(g, s.skill_id):
            if levels.get(pre, 0) < C.PREREQ_MIN_LEVEL and pre not in wanted:
                wanted[pre] = (C.PREREQ_MIN_LEVEL, True)
    names = skill_mapping_service.skill_names(db, list(wanted))

    items: list[GapItemDTO] = []
    for sid, (target, must) in wanted.items():
        cur = levels.get(sid, 0)
        status = _status(cur, target)
        unmet = prerequisite_blocker.unmet_prerequisites(g, sid, levels) if status != "ok" else []
        unmet_names = skill_mapping_service.skill_names(db, unmet)
        items.append(
            GapItemDTO(
                skill_id=sid, name=names.get(sid, sid), current_level=cur, target_level=target, status=status,
                high_priority=must and status != "ok",
                blocked_by=[unmet_names.get(u, u) for u in unmet], blocked=bool(unmet),
            )
        )
    items.sort(key=lambda i: (i.status == "ok", not i.high_priority, -(i.target_level - i.current_level), i.name))
    return goal.name, items


def gap_dict(i: GapItemDTO) -> dict:
    return {
        "skill_id": i.skill_id, "name": i.name, "current_level": i.current_level, "target_level": i.target_level,
        "status": i.status, "high_priority": i.high_priority, "blocked_by": i.blocked_by,
    }
