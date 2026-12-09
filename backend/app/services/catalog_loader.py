"""Load the starter catalog (skills, career goals, goal skills, prerequisites) from data/csv.

Same rules as the admin bulk CSV import: rows refer to other records by NAME (case-insensitive),
levels are 1-5, prerequisite cycles are rejected, and re-running updates matching rows instead of
duplicating them. The load is all-or-nothing: any bad row or cycle aborts before anything is written.

    cd backend
    python -m app.services.catalog_loader          # load data/csv into the configured database
"""
from __future__ import annotations

import logging

import csv
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

CSV_DIR = Path(__file__).resolve().parents[3] / "data" / "csv"
log = logging.getLogger(__name__)
LEGACY_SKILL_NAMES = {"git": "Git & GitHub"}  # old seed name -> name used in 01_skills.csv
VALID_STATUS = {"draft": "Draft", "published": "Published", "hidden": "Hidden"}


def _read(csv_dir: Path, filename: str, columns: list[str]) -> list[dict[str, str]]:
    path = csv_dir / filename
    if not path.exists():
        raise ValueError(f"{filename}: file not found in {csv_dir}")
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in columns if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{filename}: missing column(s) {', '.join(missing)}")
        return [{k: (v or "").strip() for k, v in row.items() if k} for row in reader]


def _status(value: str, where: str, errors: list[str]) -> str:
    if not value:
        return "Published"
    if value.lower() not in VALID_STATUS:
        errors.append(f"{where}: 'status' must be Draft, Published or Hidden")
        return "Published"
    return VALID_STATUS[value.lower()]


def has_cycle(nodes: list[Any], edges: list[tuple[Any, Any]]) -> bool:
    """edges are (prerequisite, skill). True if the graph has a cycle or self-loop (Kahn's algorithm)."""
    indeg: dict[Any, int] = defaultdict(int)
    adj: dict[Any, list[Any]] = defaultdict(list)
    for p, s in edges:
        if p == s:
            return True
        adj[p].append(s)
        indeg[s] += 1
    queue = deque(n for n in nodes if indeg[n] == 0)
    seen = 0
    while queue:
        n = queue.popleft()
        seen += 1
        for m in adj[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                queue.append(m)
    return seen != len(set(nodes))


def parse_catalog(csv_dir: Path | str | None = None) -> dict[str, list[dict[str, Any]]]:
    """Read and validate the four CSVs. Raises ValueError listing every problem found."""
    csv_dir = Path(csv_dir) if csv_dir else CSV_DIR
    errors: list[str] = []

    skills: list[dict[str, Any]] = []
    skill_names: dict[str, str] = {}
    for i, r in enumerate(_read(csv_dir, "01_skills.csv", ["name"]), start=2):
        where = f"01_skills.csv row {i}"
        name = r.get("name", "")
        if not name:
            errors.append(f"{where}: 'name' is required")
            continue
        if name.lower() in skill_names:
            errors.append(f"{where}: duplicate skill '{name}'")
            continue
        try:
            hours = float(r.get("estimated_hours_per_level") or 6.0)
            if not 0.5 <= hours <= 200:
                raise ValueError
        except ValueError:
            errors.append(f"{where}: 'estimated_hours_per_level' must be a number between 0.5 and 200")
            hours = 6.0
        skill_names[name.lower()] = name
        skills.append({"name": name, "category": r.get("category") or "Technical",
                       "estimated_hours_per_level": hours, "status": _status(r.get("status", ""), where, errors)})

    goals: list[dict[str, Any]] = []
    goal_names: dict[str, str] = {}
    for i, r in enumerate(_read(csv_dir, "02_career_goals.csv", ["name"]), start=2):
        where = f"02_career_goals.csv row {i}"
        name = r.get("name", "")
        if not name:
            errors.append(f"{where}: 'name' is required")
            continue
        if name.lower() in goal_names:
            errors.append(f"{where}: duplicate career goal '{name}'")
            continue
        goal_names[name.lower()] = name
        goals.append({"name": name, "description": r.get("description", ""),
                      "status": _status(r.get("status", ""), where, errors)})

    goal_skills: list[dict[str, Any]] = []
    seen_gs: set[tuple[str, str]] = set()
    for i, r in enumerate(_read(csv_dir, "03_goal_skills.csv", ["goal", "skill"]), start=2):
        where = f"03_goal_skills.csv row {i}"
        g, s = goal_names.get(r.get("goal", "").lower()), skill_names.get(r.get("skill", "").lower())
        if g is None:
            errors.append(f"{where}: unknown goal '{r.get('goal', '')}' (names must match 02_career_goals.csv)")
        if s is None:
            errors.append(f"{where}: unknown skill '{r.get('skill', '')}' (names must match 01_skills.csv)")
        try:
            level = int(r.get("required_level") or 3)
            if not 1 <= level <= 5:
                raise ValueError
        except ValueError:
            errors.append(f"{where}: 'required_level' must be a whole number from 1 to 5")
            level = 3
        if g and s:
            if (g, s) in seen_gs:
                errors.append(f"{where}: duplicate row for '{g}' + '{s}'")
                continue
            seen_gs.add((g, s))
            goal_skills.append({"goal": g, "skill": s, "required_level": level,
                                "status": _status(r.get("status", ""), where, errors)})

    prereqs: list[dict[str, Any]] = []
    seen_pr: set[tuple[str, str]] = set()
    for i, r in enumerate(_read(csv_dir, "04_skill_prerequisites.csv", ["skill", "prerequisite"]), start=2):
        where = f"04_skill_prerequisites.csv row {i}"
        s, p = skill_names.get(r.get("skill", "").lower()), skill_names.get(r.get("prerequisite", "").lower())
        if s is None:
            errors.append(f"{where}: unknown skill '{r.get('skill', '')}'")
        if p is None:
            errors.append(f"{where}: unknown prerequisite '{r.get('prerequisite', '')}'")
        if s and p:
            if s == p:
                errors.append(f"{where}: '{s}' cannot be its own prerequisite")
            elif (s, p) in seen_pr:
                errors.append(f"{where}: duplicate prerequisite '{p}' -> '{s}'")
            else:
                seen_pr.add((s, p))
                prereqs.append({"skill": s, "prerequisite": p, "status": _status(r.get("status", ""), where, errors)})

    if not errors and has_cycle([s["name"] for s in skills], [(r["prerequisite"], r["skill"]) for r in prereqs]):
        errors.append("04_skill_prerequisites.csv: prerequisites contain a cycle")

    if errors:
        raise ValueError("Catalog CSVs have problems:\n  - " + "\n  - ".join(errors))
    return {"skills": skills, "goals": goals, "goal_skills": goal_skills, "prerequisites": prereqs}


def _apply(obj: Any, values: dict[str, Any]) -> bool:
    changed = False
    for k, v in values.items():
        if getattr(obj, k) != v:
            setattr(obj, k, v)
            changed = True
    return changed


def load_catalog(db, csv_dir: Path | str | None = None, update_existing: bool = True) -> dict[str, dict[str, int]]:
    """Upsert the catalog into the database. Returns created/updated/unchanged counts per table.

    update_existing=False only ADDS rows that are missing and never touches rows already in the database
    (used at app start-up so admin edits, hidden and deleted rows are never overwritten).
    """
    from app.models import CareerGoal, GoalSkillReq, Skill, SkillPrerequisite

    data = parse_catalog(csv_dir)
    stats = {k: {"created": 0, "updated": 0, "unchanged": 0} for k in ("skills", "goals", "goal_skills", "prerequisites")}

    def upsert(kind: str, existing: Any, make, values: dict[str, Any]):
        if existing is None:
            obj = make()
            db.add(obj)
            stats[kind]["created"] += 1
            return obj
        if not update_existing:
            stats[kind]["unchanged"] += 1
            return existing
        stats[kind]["updated" if _apply(existing, values) else "unchanged"] += 1
        return existing

    try:
        skills = {s.name.lower(): s for s in db.query(Skill).all()}
        # Skills the starter seed created under an older name: rename in place (same id, so student progress,
        # prerequisites and drives that point at them are kept) instead of adding a duplicate.
        csv_names = {r["name"].lower() for r in data["skills"]}
        for old, new in LEGACY_SKILL_NAMES.items():
            if old in skills and new.lower() in csv_names and new.lower() not in skills:
                skills[old].name = new
                skills[new.lower()] = skills.pop(old)
        for r in data["skills"]:
            skills[r["name"].lower()] = upsert("skills", skills.get(r["name"].lower()), lambda r=r: Skill(**r), r)

        goals = {g.name.lower(): g for g in db.query(CareerGoal).all()}
        for r in data["goals"]:
            goals[r["name"].lower()] = upsert("goals", goals.get(r["name"].lower()), lambda r=r: CareerGoal(**r), r)
        db.flush()  # assign ids

        reqs = {(x.goal_id, x.skill_id): x for x in db.query(GoalSkillReq).all()}
        for r in data["goal_skills"]:
            gid, sid = goals[r["goal"].lower()].id, skills[r["skill"].lower()].id
            values = {"required_level": r["required_level"], "status": r["status"]}
            reqs[(gid, sid)] = upsert("goal_skills", reqs.get((gid, sid)),
                                      lambda gid=gid, sid=sid, values=values: GoalSkillReq(goal_id=gid, skill_id=sid, **values), values)

        edges = {(x.skill_id, x.prerequisite_skill_id): x for x in db.query(SkillPrerequisite).all()}
        skill_ids = [s.id for s in skills.values()]
        # prerequisite -> skill arrows that are live right now (what is already in the database)
        live = {(pid, sid) for (sid, pid), e in edges.items() if not e.is_deleted}
        if has_cycle(skill_ids, list(live)):
            raise ValueError("The prerequisites already in the database contain a cycle; fix them in Admin > Career > Skills first")
        for r in data["prerequisites"]:
            sid, pid = skills[r["skill"].lower()].id, skills[r["prerequisite"].lower()].id
            if (sid, pid) not in edges and has_cycle(skill_ids, list(live | {(pid, sid)})):
                # This CSV edge clashes with prerequisites already saved (e.g. added by an admin): skip just this one
                # instead of aborting the whole catalog load.
                log.warning("Skipped prerequisite %r -> %r: it would create a cycle with existing prerequisites", r["prerequisite"], r["skill"])
                stats["prerequisites"]["skipped"] = stats["prerequisites"].get("skipped", 0) + 1
                continue
            values = {"status": r["status"]}
            edges[(sid, pid)] = upsert("prerequisites", edges.get((sid, pid)),
                                       lambda sid=sid, pid=pid, values=values: SkillPrerequisite(skill_id=sid, prerequisite_skill_id=pid, **values), values)
            if not edges[(sid, pid)].is_deleted:
                live.add((pid, sid))
        db.flush()
        db.commit()
    except Exception:
        db.rollback()
        raise
    return stats


if __name__ == "__main__":
    from app.core.database import Base, SessionLocal, engine

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        for table, counts in load_catalog(session).items():
            print(f"{table:14s} {counts}")
    finally:
        session.close()
