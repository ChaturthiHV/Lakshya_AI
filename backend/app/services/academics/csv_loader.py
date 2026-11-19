"""CSV datasets owned by the academics module."""
from datetime import date

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.csv_common import DatasetSpec, check_choice, check_int, check_required
from app.models.academics.career_goal import CareerGoal, CareerGoalSkill
from app.models.academics.prerequisite import SkillPrerequisite
from app.models.academics.skill import Skill, SubjectSkill
from app.models.academics.subject import Subject, SubjectModule


def _src(obj, r: dict) -> None:
    obj.source_url, obj.source_name = r["source_url"], r["source_name"]
    obj.date_checked = date.fromisoformat(r["date_checked"])


def _skill_exists(db: Session, sid: str) -> bool:
    return db.get(Skill, sid) is not None


def _subject_exists(db: Session, sid: str) -> bool:
    return db.get(Subject, sid) is not None


# ---- skills
def _v_skill(row, db):
    return check_required(row, "skill_id", "name")


def _u_skill(db, rows):
    for r in rows:
        o = db.get(Skill, r["skill_id"]) or Skill(skill_id=r["skill_id"])
        o.name, o.category = r["name"], r.get("category", "")
        _src(o, r)
        db.add(o)
    return len(rows)


# ---- subjects (scheme_subjects.csv)
def _v_subject(row, db):
    errs = check_required(row, "subject_id", "code", "name", "branch_code")
    errs += check_int(row, "credits", 0, 10) + check_int(row, "scheme_year", 2000, 2100) + check_int(row, "semester", 1, 8)
    return errs


def _u_subject(db, rows):
    for r in rows:
        o = db.get(Subject, r["subject_id"]) or Subject(subject_id=r["subject_id"])
        o.code, o.name, o.credits = r["code"], r["name"], int(r["credits"])
        o.type = r.get("type") or "theory"
        o.scheme_year, o.semester = int(r["scheme_year"]), int(r["semester"])
        o.branch_code, o.branch_name = r["branch_code"].upper(), r.get("branch_name", "")
        _src(o, r)
        db.add(o)
    return len(rows)


# ---- modules (data/vtu/modules.csv)
def _v_module(row, db):
    errs = check_required(row, "subject_id", "title") + check_int(row, "module_no", 1, 20)
    if row.get("subject_id") and not _subject_exists(db, row["subject_id"]):
        errs.append(("subject_id", f"Unknown subject_id '{row['subject_id']}'. Import subjects first."))
    return errs


def _u_module(db, rows):
    for r in rows:
        key = (r["subject_id"], int(r["module_no"]))
        o = db.get(SubjectModule, key) or SubjectModule(subject_id=key[0], module_no=key[1])
        o.title = r["title"]
        _src(o, r)
        db.add(o)
    return len(rows)


# ---- career goals
def _v_goal(row, db):
    return check_required(row, "goal_id", "name")


def _u_goal(db, rows):
    for r in rows:
        o = db.get(CareerGoal, r["goal_id"]) or CareerGoal(goal_id=r["goal_id"])
        o.name, o.description = r["name"], r.get("description", "")
        o.branches = r.get("branches") or "*"
        _src(o, r)
        db.add(o)
    return len(rows)


def _v_goal_skill(row, db):
    errs = check_required(row, "goal_id", "skill_id") + check_int(row, "target_level", 1, 4)
    errs += check_choice(row, "importance", ("must_have", "good_to_have"))
    if row.get("goal_id") and db.get(CareerGoal, row["goal_id"]) is None:
        errs.append(("goal_id", f"Unknown goal_id '{row['goal_id']}'. Import career_goals first."))
    if row.get("skill_id") and not _skill_exists(db, row["skill_id"]):
        errs.append(("skill_id", f"Unknown skill_id '{row['skill_id']}'."))
    return errs


def _u_goal_skill(db, rows):
    for r in rows:
        key = (r["goal_id"], r["skill_id"])
        o = db.get(CareerGoalSkill, key) or CareerGoalSkill(goal_id=key[0], skill_id=key[1])
        o.target_level, o.importance = int(r["target_level"]), r["importance"]
        _src(o, r)
        db.add(o)
    return len(rows)


# ---- subject -> skill map
def _v_map(row, db):
    errs = check_required(row, "subject_id", "skill_id")
    if row.get("subject_id") and not _subject_exists(db, row["subject_id"]):
        errs.append(("subject_id", f"Unknown subject_id '{row['subject_id']}'."))
    if row.get("skill_id") and not _skill_exists(db, row["skill_id"]):
        errs.append(("skill_id", f"Unknown skill_id '{row['skill_id']}'."))
    return errs


def _u_map(db, rows):
    for r in rows:
        key = (r["subject_id"], r["skill_id"])
        o = db.get(SubjectSkill, key) or SubjectSkill(subject_id=key[0], skill_id=key[1])
        _src(o, r)
        db.add(o)
    return len(rows)


# ---- prerequisites (cycle check at import)
def _v_prereq(row, db):
    errs = check_required(row, "skill_id", "prerequisite_id")
    if row.get("skill_id") == row.get("prerequisite_id") and row.get("skill_id"):
        errs.append(("prerequisite_id", "A skill cannot be its own prerequisite."))
    for col in ("skill_id", "prerequisite_id"):
        if row.get(col) and not _skill_exists(db, row[col]):
            errs.append((col, f"Unknown skill_id '{row[col]}'."))
    return errs


def _f_prereq_cycles(rows: list[dict], db: Session):
    g = nx.DiGraph()
    for e in db.scalars(select(SkillPrerequisite)):
        g.add_edge(e.prerequisite_id, e.skill_id)
    errs = []
    for pos, r in enumerate(rows, start=1):
        g.add_edge(r["prerequisite_id"], r["skill_id"])
        if not nx.is_directed_acyclic_graph(g):
            g.remove_edge(r["prerequisite_id"], r["skill_id"])
            errs.append((pos, "prerequisite_id", f"{r['prerequisite_id']} -> {r['skill_id']} would create a cycle."))
    return errs


def _u_prereq(db, rows):
    for r in rows:
        key = (r["skill_id"], r["prerequisite_id"])
        o = db.get(SkillPrerequisite, key) or SkillPrerequisite(skill_id=key[0], prerequisite_id=key[1])
        _src(o, r)
        db.add(o)
    return len(rows)


DATASETS = {
    "skills": DatasetSpec("skills", ["skill_id", "name"], _v_skill, _u_skill, "skills/skills.csv"),
    "subjects": DatasetSpec(
        "subjects",
        ["subject_id", "code", "name", "credits", "type", "scheme_year", "branch_code", "branch_name", "semester"],
        _v_subject, _u_subject, "vtu/scheme_subjects.csv",
    ),
    "subject_modules": DatasetSpec("subject_modules", ["subject_id", "module_no", "title"], _v_module, _u_module, "vtu/modules.csv"),
    "career_goals": DatasetSpec("career_goals", ["goal_id", "name", "description", "branches"], _v_goal, _u_goal, "skills/career_goals.csv"),
    "career_goal_skills": DatasetSpec(
        "career_goal_skills", ["goal_id", "skill_id", "target_level", "importance"], _v_goal_skill, _u_goal_skill, "skills/career_goal_skills.csv"
    ),
    "subject_skill_map": DatasetSpec("subject_skill_map", ["subject_id", "skill_id"], _v_map, _u_map, "skills/subject_skill_map.csv"),
    "prerequisites": DatasetSpec(
        "prerequisites", ["skill_id", "prerequisite_id"], _v_prereq, _u_prereq, "graphs/prerequisites.csv", validate_file=_f_prereq_cycles
    ),
}
