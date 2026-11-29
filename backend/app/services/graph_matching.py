"""NetworkX prerequisite graph, RapidFuzz skill/goal matching, Campus Fit, and Question Bank grouper."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Optional

import networkx as nx
from rapidfuzz import fuzz, process

KNOWN_LEVEL_THRESHOLD = 2


def build_prerequisite_graph(
    skills: list[dict[str, Any]],
    edges: list[tuple[int, int]],  # (prerequisite_skill_id, skill_id)
) -> nx.DiGraph:
    """Build directed graph where edge u -> v means u must be learned before v."""
    g = nx.DiGraph()
    for s in skills:
        g.add_node(s["id"], name=s["name"], category=s.get("category", "Technical"))
    for prereq_id, skill_id in edges:
        if prereq_id in g and skill_id in g:
            g.add_edge(prereq_id, skill_id)
    return g


def would_create_cycle(
    skills: list[dict[str, Any]],
    existing_edges: list[tuple[int, int]],
    new_prereq_id: int,
    new_skill_id: int,
) -> bool:
    """Reject prerequisite edges that create self-loops or cycles (PDF AC2)."""
    if new_prereq_id == new_skill_id:
        return True
    g = build_prerequisite_graph(skills, existing_edges + [(new_prereq_id, new_skill_id)])
    return not nx.is_directed_acyclic_graph(g)


def compute_prerequisite_state(
    skills: list[dict[str, Any]],
    edges: list[tuple[int, int]],
    verified_or_claimed_levels: dict[int, int],
) -> dict[str, Any]:
    """Return locked/open state, topological learning order, and visual graph nodes/edges."""
    g = build_prerequisite_graph(skills, edges)
    try:
        topo_order = list(nx.topological_sort(g))
    except nx.NetworkXUnfeasible:
        topo_order = [s["id"] for s in skills]

    # Calculate depth per node for clean layout
    depth: dict[int, int] = {}
    for nid in topo_order:
        preds = list(g.predecessors(nid))
        depth[nid] = (max((depth.get(p, 0) for p in preds), default=-1) + 1)

    depth_counts: dict[int, int] = defaultdict(int)
    nodes = []
    for nid in topo_order:
        d = depth[nid]
        col = depth_counts[d]
        depth_counts[d] += 1
        preds = list(g.predecessors(nid))
        missing_prereqs = [
            {"id": p, "name": g.nodes[p]["name"]}
            for p in preds
            if verified_or_claimed_levels.get(p, 0) < KNOWN_LEVEL_THRESHOLD
        ]
        locked = len(missing_prereqs) > 0
        nodes.append({
            "id": nid,
            "name": g.nodes[nid]["name"],
            "level": verified_or_claimed_levels.get(nid, 0),
            "locked": locked,
            "missing_prerequisites": missing_prereqs,
            "depth": d,
            "x": col * 210,
            "y": d * 120,
        })

    return {
        "nodes": nodes,
        "edges": [{"source": u, "target": v} for u, v in g.edges()],
        "learning_order": [nid for nid in topo_order],
    }


def match_goal_by_text(query: str, goals: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Map free-typed goal text to the nearest admin career goal using RapidFuzz (PDF K1)."""
    if not query.strip() or not goals:
        return None
    choices = {g["id"]: g["name"] for g in goals}
    best = process.extractOne(query.strip(), choices, scorer=fuzz.WRatio, score_cutoff=55)
    if not best:
        return None
    matched_id = best[2]
    goal = next((g for g in goals if g["id"] == matched_id), None)
    if goal:
        return {**goal, "match_score": round(best[1], 1)}
    return None


def extract_skills_with_rapidfuzz(
    text: str,
    skills: list[dict[str, Any]],
    candidate_terms: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Match JD text or AI-extracted terms against the admin skill list using RapidFuzz (PDF K14, B7)."""
    lowered = text.lower()
    matched_ids: set[int] = set()
    matched_names: list[str] = []
    unknown_terms: list[str] = []

    skill_map = {s["id"]: s["name"] for s in skills}
    # Direct substring & fuzzy phrase check
    for s in skills:
        sname = s["name"].lower()
        if sname in lowered or fuzz.partial_ratio(sname, lowered) >= 88:
            matched_ids.add(s["id"])
            matched_names.append(s["name"])

    if candidate_terms:
        for term in candidate_terms:
            clean = term.strip()
            if not clean:
                continue
            hit = process.extractOne(clean, skill_map, scorer=fuzz.WRatio, score_cutoff=78)
            if hit:
                sid = hit[2]
                if sid not in matched_ids:
                    matched_ids.add(sid)
                    matched_names.append(skill_map[sid])
            else:
                if clean not in unknown_terms:
                    unknown_terms.append(clean)

    return {
        "matched_skill_ids": sorted(matched_ids),
        "matched_skill_names": matched_names,
        "unknown_keywords": unknown_terms,
    }


def compute_role_gap(
    required_skill_ids: list[int],
    skills_by_id: dict[int, dict[str, Any]],
    student_levels: dict[int, int],
    prereq_edges: list[tuple[int, int]],
    required_level: int = KNOWN_LEVEL_THRESHOLD,
) -> dict[str, Any]:
    """Compute 'you match X of Y skills' and what to learn first respecting prerequisites (K11)."""
    matched = []
    missing = []
    for sid in required_skill_ids:
        lvl = student_levels.get(sid, 0)
        s_info = skills_by_id.get(sid)
        if not s_info:
            continue
        if lvl >= required_level:
            matched.append({"id": sid, "name": s_info["name"], "level": lvl})
        else:
            missing.append({"id": sid, "name": s_info["name"], "level": lvl, "needed": required_level})

    # Order missing skills by prerequisite order
    prereq_of: dict[int, list[int]] = defaultdict(list)
    for pre, target in prereq_edges:
        prereq_of[target].append(pre)

    missing_sorted = sorted(
        missing,
        key=lambda m: (len([p for p in prereq_of.get(m["id"], []) if student_levels.get(p, 0) < KNOWN_LEVEL_THRESHOLD]), m["name"]),
    )

    total = len(matched) + len(missing)
    return {
        "matched_count": len(matched),
        "total_count": total,
        "match_label": f"You match {len(matched)} of {total} skills" if total else "No skills listed",
        "matched_skills": matched,
        "missing_skills": missing_sorted,
        "learn_first": missing_sorted[0]["name"] if missing_sorted else None,
    }


def map_question_to_module_number(q_number: str, scheme_pattern: str = "VTU_5_MOD") -> int:
    """Rule per scheme mapping question numbers to module numbers (PDF B3 page 11).

    In VTU's five-module pattern: Q1-2 -> Module 1, Q3-4 -> Module 2, ..., Q9-10 -> Module 5.
    """
    digits = "".join(ch for ch in str(q_number) if ch.isdigit())
    if not digits:
        return 1
    num = int(digits)
    if scheme_pattern == "VTU_5_MOD":
        return max(1, min(5, (num + 1) // 2))
    return max(1, min(5, num))


def group_question_bank_by_module(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group uploaded question items by module and topic with repeat counts (PDF S12)."""
    by_mod: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for q in questions:
        by_mod[int(q.get("module_number") or 1)].append(q)

    grouped = []
    for mod_num in sorted(by_mod.keys()):
        items = by_mod[mod_num]
        # Compute repeat count by fuzzy similarity of normalized question text within module
        clusters: list[dict[str, Any]] = []
        for item in items:
            placed = False
            for cl in clusters:
                if fuzz.token_set_ratio(item["text"], cl["text"]) >= 82:
                    cl["repeat_count"] += 1
                    cl["years"].append(item.get("exam_label", ""))
                    placed = True
                    break
            if not placed:
                clusters.append({
                    "id": item["id"],
                    "q_number": item.get("q_number", ""),
                    "part": item.get("part", ""),
                    "text": item["text"],
                    "marks": item.get("marks", 10),
                    "topic": item.get("topic", "General"),
                    "repeat_count": 1,
                    "years": [item.get("exam_label", "")],
                })
        clusters.sort(key=lambda c: (-c["repeat_count"], -c["marks"]))
        grouped.append({
            "module_number": mod_num,
            "questions": clusters,
            "total_questions": len(items),
        })
    return grouped
