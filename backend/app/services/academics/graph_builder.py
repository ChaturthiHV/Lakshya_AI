"""Prerequisite graph (feature 9) built with NetworkX. Edges point from prerequisite to dependent skill."""
from __future__ import annotations

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.academics.prerequisite import SkillPrerequisite


def load_graph(db: Session) -> nx.DiGraph:
    g = nx.DiGraph()
    for e in db.scalars(select(SkillPrerequisite)):
        g.add_edge(e.prerequisite_id, e.skill_id)
    return g


def has_cycle(g: nx.DiGraph) -> bool:
    return not nx.is_directed_acyclic_graph(g)


def prerequisite_closure(g: nx.DiGraph, skill_id: str) -> set[str]:
    """Every skill that must be learned before skill_id, directly or through a chain."""
    return set(nx.ancestors(g, skill_id)) if skill_id in g else set()


def direct_prerequisites(g: nx.DiGraph, skill_id: str) -> list[str]:
    return sorted(g.predecessors(skill_id)) if skill_id in g else []
