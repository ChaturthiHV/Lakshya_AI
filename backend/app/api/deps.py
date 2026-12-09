"""Shared API helpers: rate limiter, edit history logger, dependents check, and scope enforcement."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from ..core.config import SCHEMES
from ..models import (
    Branch,
    CalendarEvent,
    Drive,
    EditHistory,
    GoalSkillReq,
    Module,
    NoteResource,
    QuestionPaper,
    Scheme,
    SkillPrerequisite,
    StudentSubjectState,
    Subject,
    TaskItem,
    User,
    YouTubeLink,
)

limiter = Limiter(key_func=get_remote_address)


def ensure_schemes(db: Session) -> dict[str, Scheme]:
    """Make sure exactly the two college schemes exist (VTU 2022, Autonomous 2025). Returns them keyed by kind.

    An older sample "Autonomous 2023 Scheme" is renamed to the 2025 scheme rather than duplicated."""
    out: dict[str, Scheme] = {}
    changed = False
    for spec in SCHEMES:
        row = db.query(Scheme).filter(
            Scheme.kind == spec["kind"], Scheme.scheme_year == spec["scheme_year"], Scheme.is_deleted == False  # noqa: E712
        ).first()
        if not row:
            row = db.query(Scheme).filter(Scheme.kind == spec["kind"], Scheme.is_deleted == False).order_by(Scheme.id).first()  # noqa: E712
            if row and spec["kind"] == "Autonomous":
                row.name, row.scheme_year = spec["name"], spec["scheme_year"]
            elif not row or spec["kind"] != "VTU":
                row = Scheme(name=spec["name"], kind=spec["kind"], scheme_year=spec["scheme_year"])
                db.add(row)
            else:
                row.name, row.scheme_year = spec["name"], spec["scheme_year"]
            changed = True
        out[spec["kind"]] = row
    if changed:
        db.flush()
    return out


def default_scheme_id(db: Session) -> Optional[int]:
    row = ensure_schemes(db).get("VTU")
    return row.id if row else None


def resolve_scheme_branch(db: Session, scheme_id: Optional[int], branch_code: str):
    """The (scheme_id, Branch) a roster row maps to. Creates the branch under that scheme if it is new."""
    scheme_id = scheme_id or default_scheme_id(db)
    code = (branch_code or "").strip().upper()
    branch = db.query(Branch).filter(
        Branch.scheme_id == scheme_id, Branch.code == code, Branch.is_deleted == False  # noqa: E712
    ).first()
    if not branch and scheme_id and code:
        branch = Branch(scheme_id=scheme_id, code=code, name=code)
        db.add(branch)
        db.flush()
    return scheme_id, branch


def log_edit(
    db: Session,
    table_name: str,
    record_id: int,
    action: str,
    actor_user_id: int,
    old_value: Optional[dict[str, Any]] = None,
    new_value: Optional[dict[str, Any]] = None,
) -> None:
    db.add(
        EditHistory(
            table_name=table_name,
            record_id=record_id,
            action=action,
            actor_user_id=actor_user_id,
            old_value=old_value,
            new_value=new_value,
        )
    )


def enforce_college_scope(admin_user: User, target_college_id: Optional[int]) -> None:
    """College admin edits only his own college; super admin edits shared + all (PDF B2)."""
    if admin_user.role == "super_admin":
        return
    if admin_user.role == "college_admin":
        if target_college_id is None or admin_user.college_id != target_college_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="College admin can only edit records belonging to their own college.",
            )
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required.")


def compute_dependents_summary(db: Session, table_name: str, record_id: int) -> dict[str, Any]:
    """Check what depends on an item before soft/hard delete (PDF B2)."""
    deps: list[str] = []
    count = 0
    if table_name == "subjects":
        stu_count = db.query(StudentSubjectState).filter(StudentSubjectState.subject_id == record_id).count()
        task_count = db.query(TaskItem).filter(TaskItem.subject_id == record_id).count()
        mod_count = db.query(Module).filter(Module.subject_id == record_id, Module.is_deleted == False).count()
        if stu_count:
            deps.append(f"{stu_count} student(s) have this subject")
        if task_count:
            deps.append(f"{task_count} roadmap task(s) use this subject")
        if mod_count:
            deps.append(f"{mod_count} module(s) belong to this subject")
        count = stu_count + task_count + mod_count
    elif table_name == "modules":
        task_count = db.query(TaskItem).filter(TaskItem.module_id == record_id).count()
        note_count = db.query(NoteResource).filter(NoteResource.module_id == record_id, NoteResource.is_deleted == False).count()
        if task_count:
            deps.append(f"{task_count} task(s) use this module")
        if note_count:
            deps.append(f"{note_count} note(s) attached")
        count = task_count + note_count
    elif table_name == "skills":
        goal_count = db.query(GoalSkillReq).filter(GoalSkillReq.skill_id == record_id, GoalSkillReq.is_deleted == False).count()
        pre_count = db.query(SkillPrerequisite).filter(
            SkillPrerequisite.prerequisite_skill_id == record_id,
            SkillPrerequisite.is_deleted == False,
        ).count()
        if goal_count:
            deps.append(f"{goal_count} career goal(s) require this skill")
        if pre_count:
            deps.append(f"{pre_count} skill(s) list this as a prerequisite")
        count = goal_count + pre_count
    elif table_name == "schemes":
        sub_count = db.query(Subject).filter(Subject.scheme_id == record_id, Subject.is_deleted == False).count()
        br_count = db.query(Branch).filter(Branch.scheme_id == record_id, Branch.is_deleted == False).count()
        if sub_count:
            deps.append(f"{sub_count} subject(s)")
        if br_count:
            deps.append(f"{br_count} branch(es)")
        count = sub_count + br_count
    elif table_name == "drives":
        task_count = db.query(TaskItem).filter(TaskItem.drive_id == record_id).count()
        if task_count:
            deps.append(f"{task_count} drive prep task(s)")
        count = task_count

    return {
        "has_dependents": count > 0,
        "dependents_count": count,
        "warning": "; ".join(deps) if deps else "",
        "recommendation": "Hide instead of deleting to keep student plans intact." if count > 0 else "Safe to delete.",
    }


def cascade_hide_subject(db: Session, subject_id: int, hide: bool) -> None:
    """Hiding a subject hides its modules, notes, YouTube links, and papers with it (PDF B2)."""
    new_status = "Hidden" if hide else "Published"
    for model in (Module, NoteResource, YouTubeLink, QuestionPaper):
        db.query(model).filter(model.subject_id == subject_id, model.is_deleted == False).update({"status": new_status})


def soft_delete_record(db: Session, model: Any, record_id: int, actor_id: int, table_name: str, force: bool = False) -> dict[str, Any]:
    obj = db.get(model, record_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Record not found")
    dep = compute_dependents_summary(db, table_name, record_id)
    if dep["has_dependents"] and not force:
        raise HTTPException(
            status_code=409,
            detail={
                "message": f"Cannot delete: {dep['warning']}. Offer Hide instead or confirm force soft-delete.",
                **dep,
            },
        )
    if table_name == "skills" and dep["has_dependents"]:
        raise HTTPException(
            status_code=409,
            detail="A skill used by a goal or prerequisite cannot be deleted until it is replaced.",
        )
    obj.is_deleted = True
    obj.deleted_at = datetime.now(timezone.utc)
    obj.status = "Hidden"
    log_edit(db, table_name, record_id, "delete", actor_id, {"is_deleted": False}, {"is_deleted": True})
    db.commit()
    return {"deleted": True, "soft_delete_retention_days": 30, "id": record_id}


def restore_record(db: Session, model: Any, record_id: int, actor_id: int, table_name: str) -> dict[str, Any]:
    obj = db.get(model, record_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Record not found")
    obj.is_deleted = False
    obj.deleted_at = None
    obj.status = "Published"
    log_edit(db, table_name, record_id, "restore", actor_id, {"is_deleted": True}, {"is_deleted": False})
    db.commit()
    return {"restored": True, "id": record_id}
