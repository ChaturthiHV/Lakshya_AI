"""Prerequisite blocking (feature 10): a skill is locked until its prerequisites reach PREREQ_MIN_LEVEL."""
from __future__ import annotations

import networkx as nx

from planner import config as C


def unmet_prerequisites(g: nx.DiGraph, skill_id: str, levels: dict[str, int]) -> list[str]:
    """Direct prerequisites below the minimum level. Their own blockers are reported on their own rows."""
    if skill_id not in g:
        return []
    return sorted(p for p in g.predecessors(skill_id) if levels.get(p, 0) < C.PREREQ_MIN_LEVEL)


def is_blocked(g: nx.DiGraph, skill_id: str, levels: dict[str, int]) -> bool:
    return bool(unmet_prerequisites(g, skill_id, levels))
