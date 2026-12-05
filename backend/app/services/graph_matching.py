"""NetworkX prerequisite graph, RapidFuzz skill/goal matching, Campus Fit, and Question Bank grouper."""
from __future__ import annotations

import re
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


_SKILL_TOPIC_BANK: dict[str, list[str]] = {
    "sql": ["SELECT, WHERE & Filtering", "INNER / LEFT / RIGHT JOINs", "GROUP BY & Aggregate Functions", "Subqueries & CTEs", "Indexes & Normalization (1NF–3NF)"],
    "python": ["Variables, Loops & Functions", "Lists, Dicts, Sets & Comprehensions", "Object-Oriented Programming", "File Handling & Modules", "Exception Handling & Unit Tests"],
    "javascript": ["ES6+ Variables, Scope & Closures", "DOM Manipulation & Events", "Promises, Async/Await & Event Loop", "Array Methods (map, filter, reduce)", "Fetch API & Error Handling"],
    "html & css": ["Semantic HTML5 Elements", "Forms & Accessibility", "Flexbox & CSS Grid Layouts", "Responsive Media Queries", "CSS Variables & Specificity"],
    "react": ["JSX, Props & Component Composition", "useState & useEffect Hooks", "Lists, Keys & Conditional Rendering", "React Router & Context API", "Performance & Memoization"],
    "git": ["init, clone, status, add & commit", "Branching & Merging", "Resolving Merge Conflicts", "Rebase, Stash & Cherry-pick", "Pull Requests & Team Workflows"],
    "docker": ["Images vs Containers", "Writing Clean Dockerfiles", "Volumes & Port Mapping", "Docker Compose Multi-Service Apps", "Multi-stage Builds & Optimization"],
    "data structures": ["Arrays, Strings & Linked Lists", "Stacks & Queues", "Trees, BST & Heaps", "Hash Maps & Sets", "Graphs & BFS/DFS Traversal"],
    "algorithms": ["Time & Space Complexity (Big-O)", "Sorting & Binary Search", "Recursion & Backtracking", "Greedy Algorithms", "Dynamic Programming"],
    "machine learning": ["Train/Test Split & Cross-Validation", "Linear & Logistic Regression", "Decision Trees, Random Forests & XGBoost", "Clustering & PCA", "Evaluation Metrics (F1, ROC-AUC)"],
    "deep learning": ["Perceptrons & Activation Functions", "Backpropagation & Optimizers", "CNNs for Vision", "RNNs, LSTMs & Transformers", "Regularization & Dropout"],
    "pandas & numpy": ["NumPy Arrays & Vectorization", "DataFrames & Indexing (loc/iloc)", "Handling Missing Data & Cleaning", "GroupBy, Merge & Pivot Tables", "Time Series & Performance"],
    "statistics": ["Mean, Median, Variance & Distributions", "Probability & Bayes Theorem", "Hypothesis Testing & p-values", "Confidence Intervals", "Correlation vs Causation"],
    "excel": ["Formulas (SUM, IF, COUNTIFS)", "XLOOKUP / INDEX-MATCH", "Data Cleaning & Conditional Formatting", "PivotTables & PivotCharts", "Dashboard KPI Design"],
    "power bi": ["Connecting & Transforming Data (Power Query)", "Star Schema Data Modelling", "DAX Measures & Calculated Columns", "Interactive Visuals & Slicers", "Publishing & Row-Level Security"],
    "rest apis": ["HTTP Methods & Status Codes", "REST Resource & URL Design", "JSON Validation & Pagination", "Auth (JWT, OAuth2) & Rate Limiting", "API Documentation (OpenAPI/Swagger)"],
    "database management systems": ["ER Modelling & Relational Algebra", "SQL Queries & Views", "Normalization (1NF–BCNF)", "ACID Transactions & Locking", "B+ Tree Indexing & Recovery"],
    "operating systems": ["Processes, Threads & Context Switching", "CPU Scheduling Algorithms", "Mutexes, Semaphores & Deadlocks", "Paging, Segmentation & Virtual Memory", "File Systems & Disk Scheduling"],
    "system design": ["Load Balancing & Reverse Proxies", "Caching (Redis) & CDNs", "Database Sharding & Replication", "Message Queues & Async Workers", "Scalability, CAP Theorem & Monitoring"],
    "node.js": ["Event Loop & Non-Blocking I/O", "Modules & npm Ecosystem", "Express/Fastify Routing & Middleware", "Database Integration & Streams", "Authentication & Error Handling"],
    "flask & fastapi": ["Routing & Pydantic Request Validation", "Dependency Injection & Auth", "SQLAlchemy ORM & Migrations", "Async Endpoints & Background Tasks", "Testing & Production Deployment"],
}

_CATEGORY_TOPIC_DEFAULTS: dict[str, list[str]] = {
    "programming": ["Core Syntax & Control Flow", "Functions & Modular Code", "Data Structures & Standard Library", "Debugging & Testing", "Mini Project Practice"],
    "data": ["Data Types & Ingestion", "Cleaning & Transformation", "Querying & Aggregation", "Analysis & Visualization", "Real Dataset Case Study"],
    "bi": ["Data Connection & Modelling", "Calculated Metrics & Measures", "Interactive Dashboards", "Storytelling with KPIs", "Sharing & Governance"],
    "frontend": ["Core Markup & Styling", "Component Architecture", "State & Data Fetching", "Responsive & Accessible UI", "Build & Performance"],
    "backend": ["Routing & Request Lifecycle", "Data Persistence & Schemas", "Auth & Security", "Error Handling & Testing", "Deployment & Logging"],
    "ai/ml": ["Foundational Math & Intuition", "Data Prep & Feature Engineering", "Model Training & Validation", "Evaluation & Tuning", "Deployment & Monitoring"],
    "cloud": ["Core Services & IAM", "Compute & Storage", "Networking & Security", "Containers & CI/CD", "Cost & Monitoring"],
    "tools": ["Installation & Core Commands", "Configuration & Workflows", "Automation & Shortcuts", "Team Collaboration", "Troubleshooting"],
}


def topics_for_skill(
    skill_name: str,
    category: str = "Technical",
    extra_topics: Optional[list[str]] = None,
) -> list[str]:
    """Return 4-5 concrete topics to study for a skill."""
    if extra_topics:
        cleaned = [t.strip() for t in extra_topics if t and t.strip()]
        if cleaned:
            return cleaned[:5]
    key = skill_name.strip().lower()
    if key in _SKILL_TOPIC_BANK:
        return _SKILL_TOPIC_BANK[key]
    cat_key = (category or "").strip().lower()
    for k, vals in _CATEGORY_TOPIC_DEFAULTS.items():
        if k in cat_key:
            return [f"{skill_name}: {v}" for v in vals]
    return [
        f"{skill_name} Fundamentals & Setup",
        f"Core Concepts & Syntax of {skill_name}",
        f"Practical Patterns & Problem Solving",
        f"Testing, Debugging & Best Practices",
        f"Hands-on Mini Project with {skill_name}",
    ]


def _tier_label(level: int) -> str:
    if level <= 0:
        return "New"
    if level == 1:
        return "Beginner"
    if level <= 3:
        return "Intermediate"
    return "Advanced"


def build_learning_roadmap(
    skills: list[dict[str, Any]],
    edges: list[tuple[int, int]],
    levels: dict[int, int],
    goal_skill_ids: list[int],
    known_skill_ids: list[int],
    hours_by_skill: Optional[dict[int, float]] = None,
    extra_topics_by_skill: Optional[dict[int, list[str]]] = None,
) -> dict[str, Any]:
    """Build a focused prerequisite graph + staged learning roadmap mapping known skills to skills to learn."""
    g = build_prerequisite_graph(skills, edges)
    skills_map = {s["id"]: s for s in skills}
    goal_set = {int(sid) for sid in goal_skill_ids if int(sid) in g}
    known_set = {int(sid) for sid in known_skill_ids if int(sid) in g} | {
        sid for sid, lvl in levels.items() if lvl >= KNOWN_LEVEL_THRESHOLD and sid in g
    }

    focus_ids: set[int] = set(goal_set) | set(known_set)
    # Include all prerequisite ancestors of selected goals/skills
    for nid in list(focus_ids):
        focus_ids.update(nx.ancestors(g, nid))
    # Include immediate next skills unlocked by what the student already knows
    for kid in list(known_set):
        focus_ids.update(g.successors(kid))

    # If user hasn't picked any skills or goals yet, show a clean starter subset of connected skills
    is_starter_preview = False
    if not focus_ids:
        is_starter_preview = True
        connected = [nid for nid in g.nodes if g.in_degree(nid) > 0 or g.out_degree(nid) > 0]
        roots = [nid for nid in connected if g.in_degree(nid) == 0][:4]
        for r in roots:
            focus_ids.add(r)
            for succ in list(g.successors(r))[:2]:
                focus_ids.add(succ)
                for succ2 in list(g.successors(succ))[:2]:
                    focus_ids.add(succ2)

    sub = g.subgraph(focus_ids).copy()
    try:
        topo_order = list(nx.topological_sort(sub))
    except nx.NetworkXUnfeasible:
        topo_order = list(sub.nodes())

    depth: dict[int, int] = {}
    for nid in topo_order:
        preds = list(sub.predecessors(nid))
        depth[nid] = max((depth.get(p, 0) for p in preds), default=-1) + 1

    by_depth: dict[int, list[int]] = defaultdict(list)
    for nid in topo_order:
        by_depth[depth[nid]].append(nid)

    max_row_len = max((len(v) for v in by_depth.values()), default=1)
    x_step = 240
    y_step = 140

    nodes = []
    roadmap_items = []
    for d in sorted(by_depth.keys()):
        row = by_depth[d]
        row_offset = ((max_row_len - len(row)) * x_step) / 2.0
        for col, nid in enumerate(row):
            s_info = skills_map.get(nid, {})
            sname = s_info.get("name", str(nid))
            cat = s_info.get("category", "Technical")
            lvl = levels.get(nid, 0)
            is_known = nid in known_set or lvl > 0
            preds = list(g.predecessors(nid))
            missing_prereqs = [
                {"id": p, "name": skills_map[p]["name"]}
                for p in preds
                if p in skills_map and p not in known_set and levels.get(p, 0) <= 0
            ]
            if is_known:
                status = "known"
            elif not missing_prereqs:
                status = "ready"
            else:
                status = "locked"

            tier = _tier_label(lvl if lvl > 0 else (1 if is_known else 0))
            unlocks = [skills_map[v]["name"] for v in g.successors(nid) if v in skills_map and v in sub]
            prereq_names = [skills_map[p]["name"] for p in preds if p in skills_map]
            topics = topics_for_skill(sname, cat, (extra_topics_by_skill or {}).get(nid))
            hrs = (hours_by_skill or {}).get(nid, 6.0)

            nodes.append({
                "id": nid,
                "name": sname,
                "category": cat,
                "level": lvl if lvl > 0 else (1 if is_known else 0),
                "tier": tier,
                "status": status,
                "in_goal": nid in goal_set,
                "locked": status == "locked",
                "missing_prerequisites": missing_prereqs,
                "prerequisites": prereq_names,
                "unlocks": unlocks,
                "topics": topics,
                "depth": d,
                "x": round(row_offset + col * x_step),
                "y": d * y_step,
            })

            roadmap_items.append({
                "skill_id": nid,
                "skill_name": sname,
                "category": cat,
                "stage": d + 1,
                "status": status,
                "tier": tier,
                "in_goal": nid in goal_set,
                "prerequisites": prereq_names,
                "missing_prerequisites": [m["name"] for m in missing_prereqs],
                "unlocks": unlocks,
                "topics_to_study": topics,
                "estimated_hours": hrs,
            })

    stages = []
    for d in sorted(by_depth.keys()):
        stage_items = [it for it in roadmap_items if it["stage"] == d + 1]
        stages.append({
            "stage_number": d + 1,
            "title": "Stage 1: Foundations & Known Anchors" if d == 0 else f"Stage {d + 1}: Next Step in Path",
            "items": stage_items,
        })

    return {
        "is_starter_preview": is_starter_preview,
        "nodes": nodes,
        "edges": [{"source": u, "target": v} for u, v in sub.edges()],
        "learning_order": topo_order,
        "stages": stages,
        "summary": {
            "total_in_path": len(nodes),
            "known_count": sum(1 for n in nodes if n["status"] == "known"),
            "ready_next_count": sum(1 for n in nodes if n["status"] == "ready"),
            "locked_count": sum(1 for n in nodes if n["status"] == "locked"),
        },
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
    # Whole-word phrase match. (A plain substring / partial_ratio check made 'C' match every text
    # containing the letter c and 'Excel' match 'excellent'.) Fuzzy matching is only for long names.
    for s in skills:
        sname = s["name"].lower()
        if _phrase_in(sname, lowered) or (len(sname) >= 10 and fuzz.partial_ratio(sname, lowered) >= 93):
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


def _phrase_in(phrase: str, text: str) -> bool:
    """True if `phrase` appears in `text` as a whole word/phrase ('c' does not match 'c++' or 'basic')."""
    if not phrase:
        return False
    pat = r"(?<![a-z0-9+#])" + re.escape(phrase) + r"(?![a-z0-9+#])"
    return re.search(pat, text) is not None


# Short forms used in placement sheets and JDs -> catalog skill names (names must match 01_skills.csv).
SKILL_ALIASES: dict[str, list[str]] = {
    "oop": ["Object-Oriented Programming"], "oops": ["Object-Oriented Programming"],
    "object oriented programming": ["Object-Oriented Programming"],
    "dsa": ["Data Structures", "Algorithms"], "data structures & algorithms": ["Data Structures", "Algorithms"],
    "data structures and algorithms": ["Data Structures", "Algorithms"],
    "dbms": ["Database Management Systems"], "os": ["Operating Systems"], "cn": ["Computer Networks"],
    "git": ["Git & GitHub"], "github": ["Git & GitHub"],
    "html": ["HTML & CSS"], "css": ["HTML & CSS"], "html/css": ["HTML & CSS"], "html & css": ["HTML & CSS"],
    "web basics": ["HTML & CSS", "JavaScript"], "web development": ["HTML & CSS", "JavaScript"],
    "networking": ["Computer Networks"], "computer networking": ["Computer Networks"],
    "linux": ["Linux & Shell"], "shell": ["Linux & Shell"], "bash": ["Linux & Shell"],
    "shell scripting": ["Linux & Shell"], "unix": ["Linux & Shell"],
    "cloud": ["Cloud Fundamentals"], "azure": ["Cloud Fundamentals"], "gcp": ["Cloud Fundamentals"],
    "cloud basics": ["Cloud Fundamentals"],
    "aws": ["AWS"], ".net": ["C#"], "sql server": ["SQL"], "mysql": ["SQL"], "postgresql": ["SQL"],
    "c": ["C Programming"], "c programming": ["C Programming"],
    "sdlc/stlc": ["Software Engineering", "Software Testing"], "sdlc": ["Software Engineering"],
    "stlc": ["Software Testing"], "testing": ["Software Testing"],
    "ml": ["Machine Learning"], "nlp": ["Natural Language Processing"], "ci/cd": ["CI/CD"],
    "pandas": ["Pandas & NumPy"], "numpy": ["Pandas & NumPy"],
    "flask": ["Flask & FastAPI"], "fastapi": ["Flask & FastAPI"],
    "tensorflow": ["TensorFlow & PyTorch"], "pytorch": ["TensorFlow & PyTorch"],
    "agile": ["Agile & Scrum"], "scrum": ["Agile & Scrum"], "itil": ["IT Service Management (ITIL)"],
    "ui/ux": ["UI/UX Design"], "rest": ["REST APIs"], "rest api": ["REST APIs"],
}

# Skills that are interchangeable in a requirement such as "Java / Python" or "Power BI / Tableau".
_PEER_FAMILIES: list[set[str]] = [
    {"Python", "Java", "C++", "C#", "C Programming", "JavaScript", "TypeScript"},
    {"Power BI", "Tableau"},
    {"AWS", "Cloud Fundamentals"},
    {"React", "Next.js"},
]

_NOISE_WORDS = re.compile(r"\b(basics?|basic|fundamentals?|knowledge of|understanding of|working|experience)\b")


def _peer_family(names: set[str]) -> bool:
    return any(names <= fam for fam in _PEER_FAMILIES)


def resolve_requirement_terms(terms: list[str], skills: list[dict[str, Any]]) -> dict[str, Any]:
    """Turn free-text requirements ('Java or Python', 'DSA', 'React / Next.js') into catalog skills.

    Returns {"groups": [{"label", "skill_ids", "any_of"}], "unmapped": [terms that match nothing]}.
    A group with any_of=True is met when the student has ANY of its skills ("Java or Python");
    otherwise every skill in it is its own requirement ("DSA" -> Data Structures + Algorithms).
    """
    by_name = {s["name"].lower(): s for s in skills}
    names_sorted = sorted(by_name, key=len, reverse=True)
    alias_sorted = sorted(SKILL_ALIASES, key=len, reverse=True)
    groups: list[dict[str, Any]] = []
    unmapped: list[str] = []
    seen: set[tuple[frozenset, bool]] = set()

    def add(label: str, ids: list[int], any_of: bool) -> None:
        key = (frozenset(ids), any_of and len(ids) > 1)
        if not ids or key in seen:
            return
        seen.add(key)
        groups.append({"label": label, "skill_ids": ids, "any_of": any_of and len(ids) > 1})

    for raw in terms or []:
        term = re.sub(r"\s+", " ", str(raw)).strip()
        if not term:
            continue
        low = term.lower()
        hits: list[str] = []  # catalog skill names found, in order of appearance

        def take(name: str) -> None:
            if name.lower() in by_name and name not in hits:
                hits.append(by_name[name.lower()]["name"])

        if low in SKILL_ALIASES and low not in by_name:
            for n in SKILL_ALIASES[low]:
                take(n)
            work = ""
        elif low in by_name:
            take(by_name[low]["name"])
            work = ""
        else:
            work = low
            for n in names_sorted:  # longest names first, and consume what was matched
                if _phrase_in(n, work):
                    take(by_name[n]["name"])
                    work = re.sub(r"(?<![a-z0-9+#])" + re.escape(n) + r"(?![a-z0-9+#])", " ", work)
            for a in alias_sorted:
                if _phrase_in(a, work):
                    for n in SKILL_ALIASES[a]:
                        take(n)
                    work = re.sub(r"(?<![a-z0-9+#])" + re.escape(a) + r"(?![a-z0-9+#])", " ", work)

        if not hits:
            cleaned = _NOISE_WORDS.sub(" ", low).strip(" -/,()")
            cleaned = re.sub(r"\s+", " ", cleaned)
            if len(cleaned) >= 5:
                hit = process.extractOne(cleaned, {s["name"]: s["name"] for s in skills}, scorer=fuzz.WRatio, score_cutoff=90)
                if hit:
                    take(hit[0])
        if not hits:
            if term not in unmapped:
                unmapped.append(term)
            continue

        ids = [by_name[h.lower()]["id"] for h in hits]
        has_or = re.search(r"\bor\b", low) is not None
        has_slash = "/" in low and low not in SKILL_ALIASES
        any_of = len(hits) > 1 and (has_or or (has_slash and _peer_family(set(hits))))
        if any_of:
            add(" or ".join(hits), ids, True)
        else:
            for h, i in zip(hits, ids):
                add(h, [i], False)
    return {"groups": groups, "unmapped": unmapped}


def compute_requirement_gap(
    groups: list[dict[str, Any]],
    skills_by_id: dict[int, dict[str, Any]],
    student_levels: dict[int, int],
    prereq_edges: list[tuple[int, int]],
    required_level: int = KNOWN_LEVEL_THRESHOLD,
    status_by_skill: Optional[dict[int, str]] = None,
    unmapped: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Like compute_role_gap, but understands 'any of' groups and tells which gaps still need a quiz.

    `student_levels` must hold VERIFIED levels only: ticking a skill does not close a gap, passing its quiz does.
    """
    status_by_skill = status_by_skill or {}
    matched, missing = [], []
    for g in groups:
        members = [sid for sid in g["skill_ids"] if sid in skills_by_id]
        if not members:
            continue
        best = max(members, key=lambda sid: student_levels.get(sid, 0))
        lvl = student_levels.get(best, 0)
        alts = [{"id": sid, "name": skills_by_id[sid]["name"], "status": status_by_skill.get(sid, "new")} for sid in members]
        if lvl >= required_level:
            matched.append({"id": best, "name": g["label"], "level": lvl, "alternatives": alts})
        else:
            missing.append({
                "id": best, "name": g["label"], "level": lvl, "needed": required_level,
                "status": status_by_skill.get(best, "new"), "any_of": bool(g.get("any_of")), "alternatives": alts,
            })

    prereq_of: dict[int, list[int]] = defaultdict(list)
    for pre, target in prereq_edges:
        prereq_of[target].append(pre)
    missing.sort(key=lambda m: (len([p for p in prereq_of.get(m["id"], []) if student_levels.get(p, 0) < KNOWN_LEVEL_THRESHOLD]), m["name"]))

    total = len(matched) + len(missing)
    return {
        "matched_count": len(matched),
        "total_count": total,
        "match_label": f"You match {len(matched)} of {total} skills" if total else "No skills listed",
        "matched_skills": matched,
        "missing_skills": missing,
        "learn_first": missing[0]["name"] if missing else None,
        "unmapped_terms": list(unmapped or []),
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
