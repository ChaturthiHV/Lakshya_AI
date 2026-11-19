"""CSV datasets owned by the planning module: the official exam calendar and assessment rules."""
from datetime import date

from sqlalchemy.orm import Session

from app.core.csv_common import DatasetSpec, check_choice, check_int, check_required
from app.models.planning.roadmap import AssessmentRule, CalendarEvent

COMPONENTS = ("internal", "assignment", "semester_exam")


def _src(obj, r: dict) -> None:
    obj.source_url, obj.source_name = r["source_url"], r["source_name"]
    obj.date_checked = date.fromisoformat(r["date_checked"])


def _date_errs(row: dict, col: str, required: bool) -> list[tuple[str, str]]:
    v = row.get(col, "")
    if not v:
        return [(col, f"{col} is required.")] if required else []
    try:
        date.fromisoformat(v)
    except ValueError:
        return [(col, f"{col} must look like 2026-11-15.")]
    return []


def _v_event(row, db: Session):
    errs = check_required(row, "event_id", "branch_code") + check_int(row, "semester", 1, 8)
    errs += check_choice(row, "event_type", ("internal", "assignment", "semester_exam"))
    errs += _date_errs(row, "start_date", True) + _date_errs(row, "end_date", False)
    if not errs and row.get("end_date") and row["end_date"] < row["start_date"]:
        errs.append(("end_date", "end_date is before start_date."))
    return errs


def _u_event(db: Session, rows):
    for r in rows:
        o = db.get(CalendarEvent, r["event_id"]) or CalendarEvent(event_id=r["event_id"])
        o.branch_code, o.semester, o.event_type = r["branch_code"].upper(), int(r["semester"]), r["event_type"]
        o.start_date = date.fromisoformat(r["start_date"])
        o.end_date = date.fromisoformat(r["end_date"]) if r.get("end_date") else None
        o.description = r.get("description", "")
        _src(o, r)
        db.add(o)
    return len(rows)


def _v_rule(row, db: Session):
    errs = check_required(row, "rule_id") + check_int(row, "scheme_year", 2000, 2100) + check_int(row, "max_marks", 1, 1000)
    return errs + check_choice(row, "component", COMPONENTS)


def _u_rule(db: Session, rows):
    for r in rows:
        o = db.get(AssessmentRule, r["rule_id"]) or AssessmentRule(rule_id=r["rule_id"])
        o.scheme_year, o.component, o.max_marks, o.note = int(r["scheme_year"]), r["component"], int(r["max_marks"]), r.get("note", "")
        _src(o, r)
        db.add(o)
    return len(rows)


DATASETS = {
    "exam_calendar": DatasetSpec(
        "exam_calendar",
        ["event_id", "branch_code", "semester", "event_type", "start_date", "end_date", "description"],
        _v_event, _u_event, "calendar/exam_calendar.csv",
    ),
    "assessment_rules": DatasetSpec(
        "assessment_rules", ["rule_id", "scheme_year", "component", "max_marks", "note"], _v_rule, _u_rule, "calendar/assessment_rules.csv"
    ),
}
