"""CSV datasets owned by the learning module."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contracts.profile_contract import LEVEL_KEYS
from app.core.csv_common import DatasetSpec, check_choice, check_int, check_required, check_url
from app.models.learning.course import Course
from app.models.learning.link import Link, LinkCheckLog, VtuLink
from app.models.learning.project import Project, ProjectSkill

CONTENT_LEVELS = LEVEL_KEYS[1:]  # beginner .. proficient; "none" is not a content level


def _src(obj, r: dict) -> None:
    obj.source_url, obj.source_name = r["source_url"], r["source_name"]
    obj.date_checked = date.fromisoformat(r["date_checked"])


def _opt_int(r: dict, k: str):
    return int(r[k]) if r.get(k) else None


# ---- subject links
def _v_link(row, db):
    from app.services.academics import public as academics

    errs = check_required(row, "link_id", "subject_code", "title") + check_url(row, "url")
    errs += check_choice(row, "level", CONTENT_LEVELS) + check_int(row, "duration_min", 1, 6000, required=False)
    errs += check_int(row, "module_no", 1, 20, required=False)
    if row.get("subject_code") and not academics.subject_code_exists(db, row["subject_code"]):
        errs.append(("subject_code", f"Unknown subject_code '{row['subject_code']}'. Import subjects first."))
    return errs


def _u_link(db, rows):
    for r in rows:
        o = db.get(Link, r["link_id"]) or Link(link_id=r["link_id"])
        o.subject_code, o.title, o.url = r["subject_code"], r["title"], r["url"]
        o.module_no, o.duration_min = _opt_int(r, "module_no"), _opt_int(r, "duration_min")
        o.link_type, o.provider_or_channel = r.get("link_type", ""), r.get("provider_or_channel", "")
        o.level, o.language = r["level"], r.get("language", "")
        _src(o, r)
        db.add(o)
    return len(rows)


# ---- VTU official links
def _v_vtu(row, db):
    return check_required(row, "title") + check_url(row, "url")


def _u_vtu(db, rows):
    for r in rows:
        o = db.scalar(select(VtuLink).where(VtuLink.url == r["url"])) or VtuLink(url=r["url"])
        o.title, o.resource_type = r["title"], r.get("resource_type", "")
        _src(o, r)
        db.add(o)
    return len(rows)


# ---- link check log (audit rows; no source of their own)
def _v_log(row, db):
    errs = check_url(row, "url") + check_int(row, "status_code", 100, 599, required=False)
    try:
        date.fromisoformat(row.get("checked_on", ""))
    except ValueError:
        errs.append(("checked_on", "checked_on must look like 2026-11-15."))
    return errs


def _u_log(db, rows):
    for r in rows:
        db.add(LinkCheckLog(url=r["url"], checked_on=date.fromisoformat(r["checked_on"]), status_code=_opt_int(r, "status_code"), note=r.get("note", "")))
    return len(rows)


# ---- projects
def _v_project(row, db):
    errs = check_required(row, "project_id", "title") + check_choice(row, "project_type", ("mini", "major"))
    errs += check_choice(row, "difficulty_level", CONTENT_LEVELS) + check_int(row, "min_semester", 1, 8)
    errs += check_url(row, "repo_url", required=False)
    return errs


def _u_project(db, rows):
    for r in rows:
        o = db.get(Project, r["project_id"]) or Project(project_id=r["project_id"])
        o.title, o.project_type, o.difficulty_level = r["title"], r["project_type"], r["difficulty_level"]
        o.min_semester, o.description = int(r["min_semester"]), r.get("description", "")
        o.repo_url, o.licence = r.get("repo_url", ""), r.get("licence", "")
        _src(o, r)
        db.add(o)
    return len(rows)


def _v_pskill(row, db):
    from app.services.academics import public as academics

    errs = check_required(row, "project_id", "skill_id")
    if row.get("project_id") and db.get(Project, row["project_id"]) is None:
        errs.append(("project_id", f"Unknown project_id '{row['project_id']}'. Import projects first."))
    if row.get("skill_id") and not academics.skill_exists(db, row["skill_id"]):
        errs.append(("skill_id", f"Unknown skill_id '{row['skill_id']}'."))
    return errs


def _u_pskill(db, rows):
    for r in rows:
        key = (r["project_id"], r["skill_id"])
        o = db.get(ProjectSkill, key) or ProjectSkill(project_id=key[0], skill_id=key[1])
        _src(o, r)
        db.add(o)
    return len(rows)


# ---- courses
def _v_course(row, db):
    from app.services.academics import public as academics

    errs = check_required(row, "course_id", "skill_id", "title", "provider") + check_url(row, "url")
    errs += check_choice(row, "level", CONTENT_LEVELS)
    d = row.get("duration_hours", "")
    try:
        if float(d) <= 0:
            errs.append(("duration_hours", "duration_hours must be more than 0."))
    except ValueError:
        errs.append(("duration_hours", "duration_hours must be a number."))
    if row.get("skill_id") and not academics.skill_exists(db, row["skill_id"]):
        errs.append(("skill_id", f"Unknown skill_id '{row['skill_id']}'."))
    return errs


def _u_course(db, rows):
    for r in rows:
        o = db.get(Course, r["course_id"]) or Course(course_id=r["course_id"])
        o.skill_id, o.title, o.provider, o.url = r["skill_id"], r["title"], r["provider"], r["url"]
        o.duration_hours, o.cost = float(r["duration_hours"]), r.get("cost", "")
        o.level, o.language = r["level"], r.get("language", "")
        _src(o, r)
        db.add(o)
    return len(rows)


DATASETS = {
    "subject_links": DatasetSpec(
        "subject_links",
        ["link_id", "subject_code", "module_no", "title", "url", "link_type", "provider_or_channel", "level", "language", "duration_min"],
        _v_link, _u_link, "links/subject_links.csv",
    ),
    "vtu_official_links": DatasetSpec("vtu_official_links", ["title", "url", "resource_type"], _v_vtu, _u_vtu, "links/vtu_official_links.csv"),
    "link_check_log": DatasetSpec("link_check_log", ["url", "checked_on", "status_code", "note"], _v_log, _u_log, "links/link_check_log.csv", needs_source=False),
    "projects": DatasetSpec(
        "projects",
        ["project_id", "title", "project_type", "difficulty_level", "min_semester", "description", "repo_url", "licence"],
        _v_project, _u_project, "projects/projects.csv",
    ),
    "project_skills": DatasetSpec("project_skills", ["project_id", "skill_id"], _v_pskill, _u_pskill, "projects/project_skills.csv"),
    "courses": DatasetSpec(
        "courses",
        ["course_id", "skill_id", "title", "provider", "url", "duration_hours", "cost", "level", "language"],
        _v_course, _u_course, "courses/courses.csv",
    ),
}
