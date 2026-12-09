"""Admin management: students (roster), branches/semesters, and unified module editor.

* Students: add / edit / remove a student's semester, branch, USN, name, phone and email.
  Edits also update the linked registered account so login details stay in sync.
* Branches / semesters: add, rename, remove (with student/subject counts and a force flag).
* Modules: one record carries name, description, topics, hours, Drive notes and YouTube
  links together. Saving a module syncs its notes/videos into the existing tables, so the
  student side keeps working unchanged.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import require_admin
from ..models import (
    Branch,
    Module,
    NoteResource,
    QuestionPaper,
    Scheme,
    StudentProfile,
    StudentRoster,
    Subject,
    SubjectResource,
    User,
    YouTubeLink,
)
from ..services.parsers import (
    build_drive_urls,
    build_youtube_embed_url,
    extract_drive_file_id,
    extract_youtube_video_id,
)
from .deps import compute_dependents_summary, default_scheme_id, ensure_schemes, log_edit, resolve_scheme_branch
from .student_academic import _resource_urls

router = APIRouter(prefix="/api/admin", tags=["admin-manage"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------- students

class StudentReq(BaseModel):
    batch_year: int = Field(ge=2000, le=2100)
    semester: int = Field(ge=1, le=8)
    branch: str = Field(min_length=1, max_length=20)
    scheme_id: Optional[int] = None  # VTU 2022 (default) or Autonomous 2025
    usn: str = Field(min_length=3, max_length=20)
    name: str = Field(min_length=1, max_length=150)
    phone: str = Field(min_length=5, max_length=20)
    email: str


class StudentPatch(BaseModel):
    batch_year: Optional[int] = Field(default=None, ge=2000, le=2100)
    semester: Optional[int] = Field(default=None, ge=1, le=8)
    branch: Optional[str] = Field(default=None, max_length=20)
    scheme_id: Optional[int] = None
    usn: Optional[str] = Field(default=None, max_length=20)
    name: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = None


def _student_out(r: StudentRoster) -> dict:
    return {
        "id": r.id, "batch_year": r.batch_year, "semester": r.semester, "branch": r.branch,
        "scheme_id": r.scheme_id,
        "usn": r.usn, "name": r.name, "phone": r.phone, "email": r.email,
        "registered": r.registered_user_id is not None,
    }


def _clean_email(value: str) -> str:
    email = value.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return email


def _branch_row(db: Session, code: str) -> Optional[Branch]:
    return db.query(Branch).filter(Branch.code == code, Branch.is_deleted == False).first()  # noqa: E712


def _sync_profile(db: Session, r: StudentRoster) -> None:
    """Push roster changes to the registered user account + profile."""
    if r.registered_user_id is None:
        return
    user = db.get(User, r.registered_user_id)
    if not user:
        return
    user.name, user.phone, user.email, user.usn = r.name, r.phone, r.email, r.usn
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    if prof:
        prof.semester = r.semester
        scheme_id, br = resolve_scheme_branch(db, r.scheme_id, r.branch)
        r.scheme_id = scheme_id
        prof.scheme_id = scheme_id
        if br:
            prof.branch_id = br.id


def _valid_scheme(db: Session, scheme_id: Optional[int]) -> int:
    """One of the two college schemes; VTU 2022 when none is given."""
    if scheme_id is None:
        return default_scheme_id(db)
    ids = {s.id for s in ensure_schemes(db).values()}
    if scheme_id not in ids:
        raise HTTPException(status_code=400, detail="Scheme must be VTU 2022 or Autonomous 2025.")
    return scheme_id


@router.get("/schemes")
def list_schemes(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """The two college schemes, with how many students are on each."""
    schemes = ensure_schemes(db)
    db.commit()
    counts = dict(db.query(StudentRoster.scheme_id, func.count(StudentRoster.id)).group_by(StudentRoster.scheme_id).all())
    return [
        {"id": s.id, "name": s.name, "kind": s.kind, "scheme_year": s.scheme_year, "students": counts.get(s.id, 0)}
        for s in schemes.values()
    ]


@router.get("/batches")
def list_batches(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Every (batch year, scheme, semester) group in the college list, so the admin can promote a batch."""
    schemes = {s.id: s for s in ensure_schemes(db).values()}
    db.commit()
    rows = (
        db.query(StudentRoster.batch_year, StudentRoster.scheme_id, StudentRoster.semester, func.count(StudentRoster.id))
        .group_by(StudentRoster.batch_year, StudentRoster.scheme_id, StudentRoster.semester)
        .order_by(StudentRoster.batch_year.desc(), StudentRoster.semester)
        .all()
    )
    return [
        {
            "batch_year": by, "scheme_id": sid, "scheme_name": schemes[sid].name if sid in schemes else None,
            "semester": sem, "students": n,
        }
        for by, sid, sem, n in rows
    ]


@router.get("/students")
def list_students(
    semester: Optional[int] = Query(None),
    branch: Optional[str] = Query(None),
    batch_year: Optional[int] = Query(None),
    scheme_id: Optional[int] = Query(None),
    q: str = Query("", max_length=80),
    limit: int = Query(500, ge=1, le=3000),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(StudentRoster)
    if semester is not None:
        query = query.filter(StudentRoster.semester == semester)
    if batch_year is not None:
        query = query.filter(StudentRoster.batch_year == batch_year)
    if scheme_id is not None:
        query = query.filter(StudentRoster.scheme_id == scheme_id)
    if branch and branch.strip().upper() != "ALL":
        query = query.filter(StudentRoster.branch == branch.strip().upper())
    q = q.strip()
    if q:
        like = f"%{q}%"
        query = query.filter(
            StudentRoster.usn.ilike(like) | StudentRoster.name.ilike(like)
            | StudentRoster.email.ilike(like) | StudentRoster.phone.ilike(like)
        )
    total = query.count()
    rows = query.order_by(StudentRoster.semester, StudentRoster.branch, StudentRoster.usn).limit(limit).all()
    return {"total": total, "students": [_student_out(r) for r in rows]}


@router.post("/students")
def add_student(req: StudentReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    email = _clean_email(req.email)
    if db.query(StudentRoster).filter(StudentRoster.email == email).first():
        raise HTTPException(status_code=409, detail="A student with this email already exists.")
    usn = req.usn.strip().upper()
    if db.query(StudentRoster).filter(func.upper(StudentRoster.usn) == usn).first():
        raise HTTPException(status_code=409, detail="A student with this USN already exists.")
    r = StudentRoster(
        batch_year=req.batch_year, semester=req.semester, branch=req.branch.strip().upper(),
        scheme_id=_valid_scheme(db, req.scheme_id),
        usn=usn, name=req.name.strip(), phone=req.phone.strip(), email=email,
    )
    db.add(r)
    db.flush()
    log_edit(db, "student_roster", r.id, "create", admin.id, None, _student_out(r))
    db.commit()
    return _student_out(r)


@router.put("/students/{student_id}")
def update_student(student_id: int, req: StudentPatch, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(StudentRoster, student_id)
    if not r:
        raise HTTPException(status_code=404, detail="Student not found")
    old = _student_out(r)
    data = req.model_dump(exclude_unset=True)
    if "email" in data and data["email"] is not None:
        email = _clean_email(data["email"])
        clash = db.query(StudentRoster).filter(StudentRoster.email == email, StudentRoster.id != r.id).first()
        user_clash = db.query(User).filter(User.email == email, User.id != (r.registered_user_id or 0)).first()
        if clash or user_clash:
            raise HTTPException(status_code=409, detail="Another account already uses this email.")
        r.email = email
    if data.get("usn"):
        usn = data["usn"].strip().upper()
        clash = db.query(StudentRoster).filter(func.upper(StudentRoster.usn) == usn, StudentRoster.id != r.id).first()
        if clash:
            raise HTTPException(status_code=409, detail="Another student already has this USN.")
        r.usn = usn
    if data.get("branch"):
        r.branch = data["branch"].strip().upper()
    if data.get("scheme_id") is not None:
        r.scheme_id = _valid_scheme(db, data["scheme_id"])
    for k in ("batch_year", "semester", "name", "phone"):
        if data.get(k) not in (None, ""):
            setattr(r, k, data[k].strip() if isinstance(data[k], str) else data[k])
    _sync_profile(db, r)
    log_edit(db, "student_roster", r.id, "edit", admin.id, old, _student_out(r))
    db.commit()
    return _student_out(r)


@router.delete("/students/{student_id}")
def remove_student(
    student_id: int,
    delete_account: bool = Query(False),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Remove a student from the college list. If they already registered, their login is
    kept unless delete_account=true (which deactivates the account instead of erasing data)."""
    r = db.get(StudentRoster, student_id)
    if not r:
        raise HTTPException(status_code=404, detail="Student not found")
    old = _student_out(r)
    if r.registered_user_id is not None and delete_account:
        user = db.get(User, r.registered_user_id)
        if user:
            user.is_active = False
    log_edit(db, "student_roster", r.id, "delete", admin.id, old, None)
    db.delete(r)
    db.commit()
    return {"deleted": True, "account_deactivated": bool(old["registered"] and delete_account)}


def _batch_query(db: Session, semester, batch_year, branch, scheme_id):
    q = db.query(StudentRoster)
    if semester is not None:
        q = q.filter(StudentRoster.semester == semester)
    if batch_year is not None:
        q = q.filter(StudentRoster.batch_year == batch_year)
    if scheme_id is not None:
        q = q.filter(StudentRoster.scheme_id == scheme_id)
    if branch and branch.upper() != "ALL":
        q = q.filter(StudentRoster.branch == branch.strip().upper())
    return q


@router.post("/students/bulk-move")
def bulk_move_students(
    to_semester: int = Query(..., ge=1, le=8),
    from_semester: Optional[int] = Query(None, ge=1, le=8),
    batch_year: Optional[int] = Query(None),
    scheme_id: Optional[int] = Query(None),
    branch: Optional[str] = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Move a group of students to a semester. Pick the group by batch year, scheme, branch and/or current semester."""
    if from_semester is None and batch_year is None:
        raise HTTPException(status_code=400, detail="Give a batch year or a current semester.")
    rows = _batch_query(db, from_semester, batch_year, branch, scheme_id).all()
    for r in rows:
        old = _student_out(r)
        r.semester = to_semester
        _sync_profile(db, r)
        log_edit(db, "student_roster", r.id, "edit", admin.id, old, _student_out(r))
    db.commit()
    return {"moved": len(rows)}


@router.post("/students/promote")
def promote_batch(
    batch_year: int = Query(...),
    branch: Optional[str] = Query(None),
    scheme_id: Optional[int] = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Grant a batch the next semester (each student's semester + 1, up to 8). Used when a new semester starts."""
    rows = _batch_query(db, None, batch_year, branch, scheme_id).all()
    if not rows:
        raise HTTPException(status_code=404, detail="No students found for that batch.")
    moved = skipped = 0
    for r in rows:
        if r.semester >= 8:
            skipped += 1
            continue
        old = _student_out(r)
        r.semester += 1
        _sync_profile(db, r)
        log_edit(db, "student_roster", r.id, "edit", admin.id, old, _student_out(r))
        moved += 1
    db.commit()
    return {"promoted": moved, "already_final_semester": skipped}


@router.post("/students/set-scheme")
def set_batch_scheme(
    scheme_id: int = Query(...),
    batch_year: Optional[int] = Query(None),
    semester: Optional[int] = Query(None, ge=1, le=8),
    branch: Optional[str] = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Put a batch (and optionally one branch / semester) on VTU 2022 or Autonomous 2025."""
    scheme_id = _valid_scheme(db, scheme_id)
    if batch_year is None and semester is None and not branch:
        raise HTTPException(status_code=400, detail="Give a batch year, semester or branch.")
    rows = _batch_query(db, semester, batch_year, branch, None).all()
    for r in rows:
        old = _student_out(r)
        r.scheme_id = scheme_id
        _sync_profile(db, r)
        log_edit(db, "student_roster", r.id, "edit", admin.id, old, _student_out(r))
    db.commit()
    return {"updated": len(rows)}


@router.delete("/students")
def remove_students_bulk(
    semester: Optional[int] = Query(None, ge=1, le=8),
    branch: Optional[str] = Query(None),
    confirm: bool = Query(False),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Remove every student of a semester and/or branch. Without confirm=true only counts."""
    if semester is None and not branch:
        raise HTTPException(status_code=400, detail="Give a semester and/or a branch.")
    q = db.query(StudentRoster)
    if semester is not None:
        q = q.filter(StudentRoster.semester == semester)
    if branch and branch.upper() != "ALL":
        q = q.filter(StudentRoster.branch == branch.strip().upper())
    rows = q.all()
    if not confirm:
        return {"would_remove": len(rows), "registered": sum(1 for r in rows if r.registered_user_id)}
    for r in rows:
        log_edit(db, "student_roster", r.id, "delete", admin.id, _student_out(r), None)
        db.delete(r)
    db.commit()
    return {"removed": len(rows)}


# ------------------------------------------------------- branches & semesters

class BranchUpdateReq(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    cycle: Optional[str] = None
    status: Optional[str] = None


class BranchCreateReq(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=150)
    scheme_id: Optional[int] = None


@router.get("/branches")
def list_branches(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    out = []
    for b in db.query(Branch).filter(Branch.is_deleted == False).order_by(Branch.code).all():  # noqa: E712
        out.append({
            "id": b.id, "scheme_id": b.scheme_id, "code": b.code, "name": b.name, "cycle": b.cycle,
            "status": b.status,
            "students": db.query(StudentRoster).filter(StudentRoster.branch == b.code).count(),
            "subjects": db.query(Subject).filter(Subject.branch_id == b.id, Subject.is_deleted == False).count(),  # noqa: E712
        })
    return out


@router.get("/semesters")
def list_semesters(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Semesters 1-8 with student and subject counts (a semester exists once it has either)."""
    stu = dict(db.query(StudentRoster.semester, func.count(StudentRoster.id)).group_by(StudentRoster.semester).all())
    sub = dict(
        db.query(Subject.semester, func.count(Subject.id)).filter(Subject.is_deleted == False)  # noqa: E712
        .group_by(Subject.semester).all()
    )
    return [{"semester": s, "students": stu.get(s, 0), "subjects": sub.get(s, 0)} for s in range(1, 9)]


@router.post("/branches")
def add_branch(req: BranchCreateReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    code = req.code.strip().upper()
    if _branch_row(db, code):
        raise HTTPException(status_code=409, detail="Branch code already exists.")
    scheme_id = req.scheme_id
    if scheme_id is None:
        sch = db.query(Scheme).filter(Scheme.is_deleted == False).first()  # noqa: E712
        if not sch:
            raise HTTPException(status_code=400, detail="Create a scheme first.")
        scheme_id = sch.id
    b = Branch(scheme_id=scheme_id, code=code, name=req.name.strip())
    db.add(b)
    db.flush()
    log_edit(db, "branches", b.id, "create", admin.id, None, {"code": code, "name": b.name})
    db.commit()
    return {"id": b.id, "code": b.code, "name": b.name}


@router.put("/branches/{branch_id}")
def update_branch(branch_id: int, req: BranchUpdateReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    b = db.get(Branch, branch_id)
    if not b or b.is_deleted:
        raise HTTPException(status_code=404, detail="Branch not found")
    old = {"code": b.code, "name": b.name, "cycle": b.cycle}
    data = req.model_dump(exclude_unset=True)
    new_code = data.get("code")
    if new_code:
        new_code = new_code.strip().upper()
        if new_code != b.code:
            if _branch_row(db, new_code):
                raise HTTPException(status_code=409, detail="Branch code already exists.")
            # keep the college list pointing at the renamed branch
            db.query(StudentRoster).filter(StudentRoster.branch == b.code).update({"branch": new_code})
            b.code = new_code
    if data.get("name"):
        b.name = data["name"].strip()
    if "cycle" in data:
        b.cycle = data["cycle"]
    if data.get("status"):
        b.status = data["status"]
    log_edit(db, "branches", b.id, "edit", admin.id, old, {"code": b.code, "name": b.name, "cycle": b.cycle})
    db.commit()
    return {"updated": True}


@router.delete("/branches/{branch_id}")
def remove_branch(branch_id: int, force: bool = Query(False), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    b = db.get(Branch, branch_id)
    if not b or b.is_deleted:
        raise HTTPException(status_code=404, detail="Branch not found")
    students = db.query(StudentRoster).filter(StudentRoster.branch == b.code).count()
    subjects = db.query(Subject).filter(Subject.branch_id == b.id, Subject.is_deleted == False).count()  # noqa: E712
    if (students or subjects) and not force:
        raise HTTPException(status_code=409, detail={
            "message": f"Branch {b.code} has {students} student(s) and {subjects} subject(s). Confirm to remove it anyway "
                       "(students stay in the list; subjects are hidden).",
            "students": students, "subjects": subjects,
        })
    from datetime import datetime, timezone
    b.is_deleted, b.deleted_at, b.status = True, datetime.now(timezone.utc), "Hidden"
    for s in db.query(Subject).filter(Subject.branch_id == b.id, Subject.is_deleted == False).all():  # noqa: E712
        s.status = "Hidden"
    log_edit(db, "branches", b.id, "delete", admin.id, {"is_deleted": False}, {"is_deleted": True})
    db.commit()
    return {"deleted": True, "students_kept": students, "subjects_hidden": subjects}


# ------------------------------------------- subject groups (one subject = one code)

def _same_subject(a: Subject, b: Subject) -> bool:
    return a.code.strip().upper() == b.code.strip().upper() and fuzz.token_set_ratio(a.name.lower(), b.name.lower()) >= 55


def _siblings(db: Session, subject_id: int) -> list[Subject]:
    """Other branch copies of the same subject (same code + similar name)."""
    me = db.get(Subject, subject_id)
    if not me:
        return []
    rows = db.query(Subject).filter(func.upper(Subject.code) == me.code.strip().upper(), Subject.id != me.id,
                                    Subject.is_deleted == False).all()  # noqa: E712
    return [r for r in rows if _same_subject(me, r)]


def _content_score(db: Session, sid: int) -> int:
    return (db.query(Module).filter(Module.subject_id == sid, Module.is_deleted == False).count()  # noqa: E712
            + db.query(NoteResource).filter(NoteResource.subject_id == sid, NoteResource.is_deleted == False).count()  # noqa: E712
            + db.query(SubjectResource).filter(SubjectResource.subject_id == sid, SubjectResource.is_deleted == False).count())  # noqa: E712


def _groups(db: Session, include_deleted: bool = False) -> list[list[Subject]]:
    q = db.query(Subject)
    if not include_deleted:
        q = q.filter(Subject.is_deleted == False)  # noqa: E712
    out: list[list[Subject]] = []
    for s in q.order_by(Subject.semester, Subject.code, Subject.id).all():
        for g in out:
            if _same_subject(g[0], s) and (g[0].is_deleted == s.is_deleted):
                g.append(s)
                break
        else:
            out.append([s])
    return out


def _clone_content(db: Session, src: Subject, dst: Subject) -> None:
    """Copy modules, notes, videos and resources of src into dst (a newly added branch copy)."""
    id_map: dict[int, int] = {}
    for m in db.query(Module).filter(Module.subject_id == src.id, Module.is_deleted == False).all():  # noqa: E712
        nm = Module(subject_id=dst.id, module_number=m.module_number, title=m.title, description=m.description,
                    topics=list(m.topics or []), estimated_hours=m.estimated_hours, status=m.status)
        db.add(nm)
        db.flush()
        id_map[m.id] = nm.id
    for n in db.query(NoteResource).filter(NoteResource.subject_id == src.id, NoteResource.is_deleted == False).all():  # noqa: E712
        if n.module_id in id_map:
            db.add(NoteResource(subject_id=dst.id, module_id=id_map[n.module_id], title=n.title, drive_file_id=n.drive_file_id,
                                extracted_text=n.extracted_text, diagram_note=n.diagram_note, status=n.status))
    for v in db.query(YouTubeLink).filter(YouTubeLink.subject_id == src.id, YouTubeLink.is_deleted == False).all():  # noqa: E712
        db.add(YouTubeLink(subject_id=dst.id, module_id=id_map.get(v.module_id), title=v.title, url=v.url, video_id=v.video_id, status=v.status))
    for r in db.query(SubjectResource).filter(SubjectResource.subject_id == src.id, SubjectResource.is_deleted == False).all():  # noqa: E712
        db.add(SubjectResource(subject_id=dst.id, module_id=id_map.get(r.module_id), kind=r.kind, title=r.title,
                               link_type=r.link_type, drive_id=r.drive_id, url=r.url, status=r.status))


class GroupReq(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    semester: int = Field(ge=1, le=8)
    credits: int = Field(ge=0, le=30)
    description: str = ""
    subject_type: str = "Theory"
    is_elective: bool = False
    priority: int = Field(default=5, ge=1, le=10)
    status: str = "Published"
    branch_ids: list[int] = Field(min_length=1)


_SHARED = ("code", "name", "semester", "credits", "description", "subject_type", "is_elective", "priority")


def _content_counts(db: Session, subject_ids: list[int]) -> dict[int, tuple[int, int, int, int, int]]:
    """(modules, notes, resources, videos, papers) per subject in 5 grouped queries."""
    out = {sid: [0, 0, 0, 0, 0] for sid in subject_ids}
    if not subject_ids:
        return {}
    for i, model in enumerate((Module, NoteResource, SubjectResource, YouTubeLink, QuestionPaper)):
        rows = (db.query(model.subject_id, func.count(model.id))
                .filter(model.subject_id.in_(subject_ids), model.is_deleted == False)  # noqa: E712
                .group_by(model.subject_id).all())
        for sid, n in rows:
            out[sid][i] = n
    return {k: tuple(v) for k, v in out.items()}


def _group_out(db: Session, g: list[Subject], counts: dict | None = None, br: dict | None = None) -> dict:
    counts = counts if counts is not None else _content_counts(db, [x.id for x in g])
    br = br if br is not None else {b.id: b.code for b in db.query(Branch).all()}
    primary = max(g, key=lambda x: (sum(counts.get(x.id, (0, 0, 0, 0, 0))), -x.id))
    pid = primary.id
    mods, notes, res, vids, papers = counts.get(pid, (0, 0, 0, 0, 0))
    return {
        "id": pid, "ids": [x.id for x in g], "code": primary.code, "name": primary.name, "semester": primary.semester,
        "credits": primary.credits, "description": primary.description, "subject_type": primary.subject_type,
        "is_elective": primary.is_elective, "priority": primary.priority, "status": primary.status,
        "is_deleted": primary.is_deleted,
        "branches": [{"subject_id": x.id, "branch_id": x.branch_id, "code": br.get(x.branch_id, "?")} for x in g],
        "modules": mods, "notes": notes, "resources": res, "videos": vids, "papers": papers,
        "links_total": res + vids + papers,
    }


@router.get("/academic/subject-groups")
def list_subject_groups(include_deleted: bool = False, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Every subject once (by code), with the branches that share it."""
    groups = _groups(db, include_deleted)
    counts = _content_counts(db, [x.id for g in groups for x in g])
    br = {b.id: b.code for b in db.query(Branch).all()}
    return [_group_out(db, g, counts, br) for g in groups]


@router.post("/academic/subject-groups")
def create_subject_group(req: GroupReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    code = req.code.strip().upper()
    branches = [db.get(Branch, b) for b in req.branch_ids]
    if any(b is None or b.is_deleted for b in branches):
        raise HTTPException(status_code=400, detail="Unknown branch selected.")
    taken = db.query(Subject).filter(func.upper(Subject.code) == code, Subject.is_deleted == False,  # noqa: E712
                                     Subject.branch_id.in_(req.branch_ids)).first()
    if taken:
        raise HTTPException(status_code=409, detail=f"Subject code {code} already exists. Edit it instead of adding it again.")
    first = None
    for b in branches:
        sub = Subject(scheme_id=b.scheme_id, branch_id=b.id, semester=req.semester, code=code, name=req.name.strip(),
                      credits=req.credits, description=req.description, subject_type=req.subject_type,
                      is_elective=req.is_elective, priority=req.priority, status=req.status)
        db.add(sub)
        db.flush()
        if first is None:
            first = sub
        else:
            pass
        log_edit(db, "subjects", sub.id, "create", admin.id, None, {"code": code, "name": sub.name})
    db.commit()
    return {"id": first.id}


@router.put("/academic/subject-groups/{subject_id}")
def update_subject_group(subject_id: int, req: GroupReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    primary = db.get(Subject, subject_id)
    if not primary or primary.is_deleted:
        raise HTTPException(status_code=404, detail="Subject not found")
    members = [primary] + _siblings(db, subject_id)
    code = req.code.strip().upper()
    if code != primary.code.strip().upper():
        clash = db.query(Subject).filter(func.upper(Subject.code) == code, Subject.is_deleted == False,  # noqa: E712
                                         Subject.id.notin_([m.id for m in members])).first()
        if clash:
            raise HTTPException(status_code=409, detail=f"Another subject already uses code {code}.")
    wanted = set(req.branch_ids)
    for b in wanted:
        br = db.get(Branch, b)
        if not br or br.is_deleted:
            raise HTTPException(status_code=400, detail="Unknown branch selected.")
    old = {"code": primary.code, "name": primary.name, "credits": primary.credits}
    for m in members:
        m.code, m.name, m.semester, m.credits = code, req.name.strip(), req.semester, req.credits
        m.description, m.subject_type, m.is_elective = req.description, req.subject_type, req.is_elective
        m.priority = req.priority
        m.status = req.status
        log_edit(db, "subjects", m.id, "edit", admin.id, old, {"code": code, "name": m.name, "credits": m.credits})
    have = {m.branch_id: m for m in members}
    for bid in wanted - set(have):  # add a branch: copy everything the subject already has
        br = db.get(Branch, bid)
        new = Subject(scheme_id=br.scheme_id, branch_id=bid, semester=req.semester, code=code, name=req.name.strip(),
                      credits=req.credits, description=req.description, subject_type=req.subject_type,
                      is_elective=req.is_elective, priority=req.priority, status=req.status)
        db.add(new)
        db.flush()
        _clone_content(db, primary, new)
        log_edit(db, "subjects", new.id, "create", admin.id, None, {"code": code, "branch": br.code})
    for bid, m in have.items():  # remove a branch: hide that copy (restorable)
        if bid not in wanted:
            m.is_deleted, m.deleted_at, m.status = True, datetime.now(timezone.utc), "Hidden"
            log_edit(db, "subjects", m.id, "delete", admin.id, {"is_deleted": False}, {"is_deleted": True})
    db.commit()
    return {"updated": True}


@router.put("/academic/subject-groups/{subject_id}/visibility")
def group_visibility(subject_id: int, hide: bool = Query(...), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    from .deps import cascade_hide_subject
    primary = db.get(Subject, subject_id)
    if not primary:
        raise HTTPException(status_code=404, detail="Subject not found")
    for m in [primary] + _siblings(db, subject_id):
        m.status = "Hidden" if hide else "Published"
        cascade_hide_subject(db, m.id, hide)
        log_edit(db, "subjects", m.id, "hide" if hide else "show", admin.id, None, {"status": m.status})
    db.commit()
    return {"status": "Hidden" if hide else "Published"}


@router.get("/academic/subject-groups/{subject_id}/dependents")
def group_dependents(subject_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    ids = [subject_id] + [m.id for m in _siblings(db, subject_id)]
    parts = [compute_dependents_summary(db, "subjects", i) for i in ids]
    total = sum(p["dependents_count"] for p in parts)
    warns = sorted({p["warning"] for p in parts if p["warning"]})
    return {"has_dependents": total > 0, "dependents_count": total, "warning": "; ".join(warns),
            "recommendation": "Hide instead of deleting to keep student plans intact." if total else "Safe to delete."}


@router.delete("/academic/subject-groups/{subject_id}")
def group_delete(subject_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    primary = db.get(Subject, subject_id)
    if not primary or primary.is_deleted:
        raise HTTPException(status_code=404, detail="Subject not found")
    for m in [primary] + _siblings(db, subject_id):
        m.is_deleted, m.deleted_at, m.status = True, datetime.now(timezone.utc), "Hidden"
        log_edit(db, "subjects", m.id, "delete", admin.id, {"is_deleted": False}, {"is_deleted": True})
    db.commit()
    return {"deleted": True, "soft_delete_retention_days": 30}


@router.post("/academic/subject-groups/{subject_id}/restore")
def group_restore(subject_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    primary = db.get(Subject, subject_id)
    if not primary:
        raise HTTPException(status_code=404, detail="Subject not found")
    rows = db.query(Subject).filter(func.upper(Subject.code) == primary.code.strip().upper(), Subject.is_deleted == True).all()  # noqa: E712
    for m in [r for r in rows if _same_subject(primary, r)]:
        m.is_deleted, m.deleted_at, m.status = False, None, "Published"
        log_edit(db, "subjects", m.id, "restore", admin.id, {"is_deleted": True}, {"is_deleted": False})
    db.commit()
    return {"restored": True}


# ------------------------------------------------------------------ modules

class NoteItem(BaseModel):
    id: Optional[int] = None
    title: str = ""
    drive_url: str  # Drive link or file id


class VideoItem(BaseModel):
    id: Optional[int] = None
    title: str = ""
    url: str


class ModuleFullReq(BaseModel):
    subject_id: Optional[int] = None  # required when creating
    module_number: int = Field(ge=1, le=10)
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    topics: list[str] = []
    estimated_hours: float = Field(default=4.0, ge=0, le=200)
    status: str = "Published"
    notes: list[NoteItem] = []
    videos: list[VideoItem] = []


def _module_out(db: Session, m: Module) -> dict:
    notes = db.query(NoteResource).filter(NoteResource.module_id == m.id, NoteResource.is_deleted == False).order_by(NoteResource.id).all()  # noqa: E712
    vids = db.query(YouTubeLink).filter(YouTubeLink.module_id == m.id, YouTubeLink.is_deleted == False).order_by(YouTubeLink.id).all()  # noqa: E712
    res = db.query(SubjectResource).filter(SubjectResource.module_id == m.id, SubjectResource.is_deleted == False).order_by(SubjectResource.id).all()  # noqa: E712
    return {
        "resources": [_res_out(r) for r in res],
        "id": m.id, "subject_id": m.subject_id, "module_number": m.module_number, "title": m.title,
        "description": m.description, "topics": m.topics or [], "estimated_hours": m.estimated_hours, "status": m.status,
        "notes": [{"id": n.id, "title": n.title, "drive_file_id": n.drive_file_id, "link_healthy": n.link_healthy,
                   "has_extracted_text": bool(n.extracted_text.strip()), **build_drive_urls(n.drive_file_id)} for n in notes],
        "videos": [{"id": v.id, "title": v.title, "url": v.url or (f"https://www.youtube.com/watch?v={v.video_id}" if v.video_id else ""),
                    "link_healthy": v.link_healthy, "embed_url": build_youtube_embed_url(v.video_id)} for v in vids],
    }


def _apply_module(db: Session, m: Module, req: ModuleFullReq) -> None:
    """Validate links first (so a bad link saves nothing), then sync fields, notes and videos."""
    note_ids, vid_ids = [], []
    for n in req.notes:
        if not extract_drive_file_id(n.drive_url):
            raise HTTPException(status_code=400, detail=f"'{n.title or n.drive_url}': only Google Drive links or file IDs are accepted.")
    for v in req.videos:
        if not extract_youtube_video_id(v.url):
            raise HTTPException(status_code=400, detail=f"'{v.title or v.url}': not a valid YouTube link.")

    m.module_number, m.title, m.description = req.module_number, req.title.strip(), req.description
    m.topics, m.estimated_hours, m.status = [t.strip() for t in req.topics if t.strip()], req.estimated_hours, req.status

    for n in req.notes:
        fid = extract_drive_file_id(n.drive_url)
        row = db.get(NoteResource, n.id) if n.id else db.query(NoteResource).filter(
            NoteResource.module_id == m.id, NoteResource.drive_file_id == fid, NoteResource.is_deleted == False).first()  # noqa: E712
        if row is not None and row.module_id != m.id:
            row = None
        if row is None:
            row = NoteResource(subject_id=m.subject_id, module_id=m.id, title="", drive_file_id=fid)
            db.add(row)
        elif row.drive_file_id != fid:
            row.extracted_text, row.link_healthy = "", True  # old extracted text belongs to the old file
        row.title, row.drive_file_id, row.status, row.is_deleted = (n.title.strip() or m.title), fid, m.status, False
        db.flush()
        note_ids.append(row.id)
    for v in req.videos:
        vid = extract_youtube_video_id(v.url)
        row = db.get(YouTubeLink, v.id) if v.id else db.query(YouTubeLink).filter(
            YouTubeLink.module_id == m.id, YouTubeLink.video_id == vid, YouTubeLink.is_deleted == False).first()  # noqa: E712
        if row is not None and row.module_id != m.id:
            row = None
        if row is None:
            row = YouTubeLink(subject_id=m.subject_id, module_id=m.id, title="", url=v.url, video_id=vid)
            db.add(row)
        row.title, row.url, row.video_id, row.status, row.is_deleted = (v.title.strip() or m.title), v.url.strip(), vid, m.status, False
        db.flush()
        vid_ids.append(row.id)

    # anything not in the submitted lists was removed in the editor
    for n in db.query(NoteResource).filter(NoteResource.module_id == m.id, NoteResource.is_deleted == False).all():  # noqa: E712
        if n.id not in note_ids:
            n.is_deleted, n.status = True, "Hidden"
    for v in db.query(YouTubeLink).filter(YouTubeLink.module_id == m.id, YouTubeLink.is_deleted == False).all():  # noqa: E712
        if v.id not in vid_ids:
            v.is_deleted, v.status = True, "Hidden"


def _mirror_module(db: Session, subject_id: int, old_number: Optional[int], req: ModuleFullReq) -> None:
    """Apply the same module (fields, notes, videos) to every other branch copy of the subject."""
    for sib in _siblings(db, subject_id):
        sm = None
        if old_number is not None:
            sm = db.query(Module).filter(Module.subject_id == sib.id, Module.module_number == old_number, Module.is_deleted == False).first()  # noqa: E712
        if sm is None:
            sm = db.query(Module).filter(Module.subject_id == sib.id, Module.module_number == req.module_number, Module.is_deleted == False).first()  # noqa: E712
        if sm is None:
            sm = Module(subject_id=sib.id, module_number=req.module_number, title=req.title)
            db.add(sm)
            db.flush()
        elif old_number is not None and sm.module_number != req.module_number and db.query(Module).filter(
                Module.subject_id == sib.id, Module.module_number == req.module_number, Module.id != sm.id, Module.is_deleted == False).first():  # noqa: E712
            continue  # that branch already uses the new number for another module
        clean = req.model_copy(update={
            "subject_id": sib.id,
            "notes": [NoteItem(title=n.title, drive_url=n.drive_url) for n in req.notes],
            "videos": [VideoItem(title=v.title, url=v.url) for v in req.videos],
        })
        _apply_module(db, sm, clean)


@router.post("/modules")
def create_module_full(req: ModuleFullReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not req.subject_id or not db.get(Subject, req.subject_id):
        raise HTTPException(status_code=404, detail="Subject not found")
    from ..services.subject_policy import is_module_free

    _sub = db.get(Subject, req.subject_id)
    if is_module_free(_sub.subject_type, _sub.name):
        raise HTTPException(status_code=400, detail=f"{_sub.name} has no chapters (labs, projects, internships and NSS/Yoga). Add its files under Additional resources instead.")
    if db.query(Module).filter(Module.subject_id == req.subject_id, Module.module_number == req.module_number,
                               Module.is_deleted == False).first():  # noqa: E712
        raise HTTPException(status_code=409, detail=f"Module {req.module_number} already exists in this subject.")
    m = Module(subject_id=req.subject_id, module_number=req.module_number, title=req.title)
    db.add(m)
    db.flush()
    _apply_module(db, m, req)
    _mirror_module(db, req.subject_id, None, req)
    log_edit(db, "modules", m.id, "create", admin.id, None, {"title": m.title, "module_number": m.module_number})
    db.commit()
    return _module_out(db, m)


@router.get("/modules/{module_id}")
def get_module_full(module_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.get(Module, module_id)
    if not m or m.is_deleted:
        raise HTTPException(status_code=404, detail="Module not found")
    return _module_out(db, m)


@router.put("/modules/{module_id}")
def update_module_full(module_id: int, req: ModuleFullReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.get(Module, module_id)
    if not m or m.is_deleted:
        raise HTTPException(status_code=404, detail="Module not found")
    if db.query(Module).filter(Module.subject_id == m.subject_id, Module.module_number == req.module_number,
                               Module.id != m.id, Module.is_deleted == False).first():  # noqa: E712
        raise HTTPException(status_code=409, detail=f"Module {req.module_number} already exists in this subject.")
    old = {"title": m.title, "module_number": m.module_number, "description": m.description}
    _mirror_module(db, m.subject_id, m.module_number, req)
    _apply_module(db, m, req)
    log_edit(db, "modules", m.id, "edit", admin.id, old, {"title": m.title, "module_number": m.module_number, "description": m.description})
    db.commit()
    return _module_out(db, m)


@router.delete("/modules/{module_id}")
def delete_module_full(module_id: int, force: bool = Query(False), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    from datetime import datetime, timezone
    m = db.get(Module, module_id)
    if not m or m.is_deleted:
        raise HTTPException(status_code=404, detail="Module not found")
    dep = compute_dependents_summary(db, "modules", module_id)
    task_dep = dep["has_dependents"] and "task" in dep["warning"]
    if task_dep and not force:
        raise HTTPException(status_code=409, detail={"message": f"This module is used by students' plans: {dep['warning']}. Confirm to delete anyway.", **dep})
    for sib in _siblings(db, m.subject_id):
        sm = db.query(Module).filter(Module.subject_id == sib.id, Module.module_number == m.module_number, Module.is_deleted == False).first()  # noqa: E712
        if sm:
            sm.is_deleted, sm.deleted_at, sm.status = True, datetime.now(timezone.utc), "Hidden"
            for model in (NoteResource, YouTubeLink, SubjectResource):
                db.query(model).filter(model.module_id == sm.id, model.is_deleted == False).update({"is_deleted": True, "status": "Hidden"})  # noqa: E712
    m.is_deleted, m.deleted_at, m.status = True, datetime.now(timezone.utc), "Hidden"
    for model in (NoteResource, YouTubeLink):
        db.query(model).filter(model.module_id == m.id, model.is_deleted == False).update({"is_deleted": True, "status": "Hidden"})  # noqa: E712
    log_edit(db, "modules", m.id, "delete", admin.id, {"is_deleted": False}, {"is_deleted": True})
    db.commit()
    return {"deleted": True}


@router.get("/subjects/{subject_id}/modules")
def list_modules_full(subject_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    mods = db.query(Module).filter(Module.subject_id == subject_id, Module.is_deleted == False).order_by(Module.module_number).all()  # noqa: E712
    return [_module_out(db, m) for m in mods]


# ----------------------------------------------- resources (question banks, papers, YouTube...)

RESOURCE_KINDS = ["notes", "question_bank", "question_paper", "textbook", "lab", "syllabus", "resource_folder", "youtube_search"]
_YT_HOSTS = {"www.youtube.com", "youtube.com", "m.youtube.com", "youtu.be"}
_FOLDER_RE = re.compile(r"drive\.google\.com/drive/(?:u/\d+/)?folders/([a-zA-Z0-9_-]+)")
_GDOC_RE = re.compile(r"docs\.google\.com/document/d/([a-zA-Z0-9_-]+)")
_GSLIDES_RE = re.compile(r"docs\.google\.com/presentation/d/([a-zA-Z0-9_-]+)")


def parse_resource_link(raw: str) -> tuple[str, str, Optional[str]]:
    """Return (link_type, drive_id, url). Accepts Drive files/folders/docs/slides and YouTube links (incl. search)."""
    val = raw.strip()
    u = urlparse(val)
    if u.scheme == "https" and u.netloc in _YT_HOSTS:
        return "ytsearch", "yt:" + hashlib.md5(val.encode()).hexdigest()[:20], val
    for rx, kind in ((_FOLDER_RE, "folder"), (_GDOC_RE, "gdoc"), (_GSLIDES_RE, "gslides")):
        m = rx.search(val)
        if m:
            return kind, m.group(1), None
    fid = extract_drive_file_id(val)
    if fid:
        return "file", fid, None
    raise HTTPException(status_code=400, detail="Use a Google Drive link (file, folder, doc, slides) or a YouTube link.")


class ResourceReq(BaseModel):
    subject_id: Optional[int] = None
    module_id: Optional[int] = None
    kind: str = "notes"
    title: str = Field(min_length=1, max_length=300)
    url: str
    status: str = "Published"


def _res_out(r: SubjectResource) -> dict:
    urls = _resource_urls(r)
    return {
        "id": r.id, "subject_id": r.subject_id, "module_id": r.module_id, "kind": r.kind, "title": r.title,
        "link_type": r.link_type, "status": r.status, "link_healthy": r.link_healthy,
        "open_url": urls["open_url"], "url": r.url if r.link_type == "ytsearch" else urls["open_url"],
    }


def _sib_module(db: Session, sib_subject_id: int, module_number: Optional[int]) -> Optional[int]:
    if module_number is None:
        return None
    m = db.query(Module).filter(Module.subject_id == sib_subject_id, Module.module_number == module_number, Module.is_deleted == False).first()  # noqa: E712
    return m.id if m else None


def _counterparts(db: Session, r: SubjectResource) -> list[SubjectResource]:
    """The same link in the other branch copies (matched by type + file id + module number)."""
    mod_no = db.get(Module, r.module_id).module_number if r.module_id else None
    out = []
    for sib in _siblings(db, r.subject_id):
        q = db.query(SubjectResource).filter(SubjectResource.subject_id == sib.id, SubjectResource.kind == r.kind,
                                             SubjectResource.drive_id == r.drive_id, SubjectResource.is_deleted == False)  # noqa: E712
        for c in q.all():
            if (db.get(Module, c.module_id).module_number if c.module_id else None) == mod_no:
                out.append(c)
    return out


def _check_resource(db: Session, req: ResourceReq, subject_id: int) -> None:
    if req.kind not in RESOURCE_KINDS:
        raise HTTPException(status_code=400, detail=f"Type must be one of: {', '.join(RESOURCE_KINDS)}")
    if req.module_id is not None:
        m = db.get(Module, req.module_id)
        if not m or m.is_deleted or m.subject_id != subject_id:
            raise HTTPException(status_code=400, detail="That module does not belong to this subject.")


@router.get("/subjects/{subject_id}/resources")
def list_resources(subject_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(SubjectResource).filter(SubjectResource.subject_id == subject_id, SubjectResource.is_deleted == False).order_by(SubjectResource.kind, SubjectResource.id).all()  # noqa: E712
    return [_res_out(r) for r in rows]


@router.get("/subjects/{subject_id}/extra-links")
def list_subject_extra_links(subject_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Subject-level YouTube videos (not attached to a module), unlinked notes, and Question Papers for ModuleEditor."""
    vids = db.query(YouTubeLink).filter(YouTubeLink.subject_id == subject_id, YouTubeLink.module_id == None, YouTubeLink.is_deleted == False).order_by(YouTubeLink.id).all()  # noqa: E711,E712
    notes = db.query(NoteResource).filter(NoteResource.subject_id == subject_id, NoteResource.module_id == None, NoteResource.is_deleted == False).order_by(NoteResource.id).all()  # noqa: E711,E712
    papers = db.query(QuestionPaper).filter(QuestionPaper.subject_id == subject_id, QuestionPaper.is_deleted == False).order_by(QuestionPaper.id.desc()).all()  # noqa: E712
    return {
        "videos": [
            {
                "id": v.id,
                "title": v.title,
                "url": v.url or (f"https://www.youtube.com/watch?v={v.video_id}" if v.video_id else ""),
                "embed_url": build_youtube_embed_url(v.video_id),
                "link_healthy": v.link_healthy,
            }
            for v in vids
        ],
        "notes": [
            {"id": n.id, "title": n.title, "drive_file_id": n.drive_file_id, "link_healthy": n.link_healthy, **build_drive_urls(n.drive_file_id)}
            for n in notes
        ],
        "papers": [
            {"id": p.id, "title": p.title, "exam_month": p.exam_month, "exam_year": p.exam_year, "status": p.status, **build_drive_urls(p.drive_file_id)}
            for p in papers
        ],
    }


@router.post("/resources")
def add_resource(req: ResourceReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not req.subject_id or not db.get(Subject, req.subject_id):
        raise HTTPException(status_code=404, detail="Subject not found")
    _check_resource(db, req, req.subject_id)
    ltype, did, url = parse_resource_link(req.url)
    r = SubjectResource(subject_id=req.subject_id, module_id=req.module_id, kind=req.kind, title=req.title.strip(),
                        link_type=ltype, drive_id=did, url=url, status=req.status)
    db.add(r)
    db.flush()
    mod_no = db.get(Module, req.module_id).module_number if req.module_id else None
    for sib in _siblings(db, req.subject_id):
        db.add(SubjectResource(subject_id=sib.id, module_id=_sib_module(db, sib.id, mod_no), kind=req.kind, title=r.title,
                               link_type=ltype, drive_id=did, url=url, status=req.status))
    log_edit(db, "subject_resources", r.id, "create", admin.id, None, {"title": r.title, "kind": r.kind})
    db.commit()
    return _res_out(r)


@router.put("/resources/{resource_id}")
def update_resource(resource_id: int, req: ResourceReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(SubjectResource, resource_id)
    if not r or r.is_deleted:
        raise HTTPException(status_code=404, detail="Resource not found")
    _check_resource(db, req, r.subject_id)
    ltype, did, url = parse_resource_link(req.url)
    old = {"title": r.title, "kind": r.kind, "drive_id": r.drive_id}
    twins = _counterparts(db, r)
    new_mod_no = db.get(Module, req.module_id).module_number if req.module_id else None
    for t in twins:
        t.kind, t.title, t.status = req.kind, req.title.strip(), req.status
        t.module_id = _sib_module(db, t.subject_id, new_mod_no)
        t.link_type, t.drive_id, t.url = ltype, did, url
    r.kind, r.title, r.module_id, r.status = req.kind, req.title.strip(), req.module_id, req.status
    if (r.link_type, r.drive_id) != (ltype, did):
        r.link_healthy = True
    r.link_type, r.drive_id, r.url = ltype, did, url
    log_edit(db, "subject_resources", r.id, "edit", admin.id, old, {"title": r.title, "kind": r.kind, "drive_id": r.drive_id})
    db.commit()
    return _res_out(r)


@router.delete("/resources/{resource_id}")
def delete_resource(resource_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(SubjectResource, resource_id)
    if not r or r.is_deleted:
        raise HTTPException(status_code=404, detail="Resource not found")
    for t in _counterparts(db, r):
        t.is_deleted, t.deleted_at, t.status = True, datetime.now(timezone.utc), "Hidden"
    r.is_deleted, r.deleted_at, r.status = True, datetime.now(timezone.utc), "Hidden"
    log_edit(db, "subject_resources", r.id, "delete", admin.id, {"is_deleted": False}, {"is_deleted": True})
    db.commit()
    return {"deleted": True}


# ------------------------------------------------------- credits + import / export

@router.post("/academic/sync-credits")
def sync_subject_credits(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Re-apply the official credits (subjects you edited by hand are left alone)."""
    from ..services.credits_sync import sync_credits
    return sync_credits(db)


_STUDENT_COLS = ["batch_year", "semester", "branch", "usn", "name", "phone", "email"]


@router.get("/export/students")
def export_students(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(_STUDENT_COLS + ["scheme"])
    names = {s.id: s.name for s in ensure_schemes(db).values()}
    for r in db.query(StudentRoster).order_by(StudentRoster.semester, StudentRoster.branch, StudentRoster.usn).all():
        w.writerow([r.batch_year, r.semester, r.branch, r.usn, r.name, r.phone, r.email, names.get(r.scheme_id, "")])
    return {"filename": "students.csv", "csv": buf.getvalue()}


@router.post("/students/import")
async def import_students(file: UploadFile = File(...), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Upload a CSV with columns batch_year,semester,branch,usn,name,phone,email and an optional scheme column
    ("VTU 2022" or "Autonomous 2025"; blank = VTU 2022). Existing students (same email or USN) are updated."""
    text = (await file.read()).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in _STUDENT_COLS if c not in (reader.fieldnames or [])]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing column(s): {', '.join(missing)}")
    added = updated = 0
    errors: list[str] = []
    by_kind = {s.kind: s.id for s in ensure_schemes(db).values()}
    for i, row in enumerate(reader, start=2):
        try:
            label = (row.get("scheme") or "").strip().lower()
            if not label:
                row_scheme = None  # keep the student's current scheme (new students get VTU 2022)
            elif "vtu" in label or "2022" in label:
                row_scheme = by_kind["VTU"]
            elif "auto" in label or "2025" in label:
                row_scheme = by_kind["Autonomous"]
            else:
                raise ValueError("scheme must be VTU 2022 or Autonomous 2025")
            email = _clean_email(row["email"])
            usn = row["usn"].strip().upper()
            sem, year = int(row["semester"]), int(row["batch_year"])
            if not (1 <= sem <= 8) or not usn or not row["name"].strip() or not row["phone"].strip() or not row["branch"].strip():
                raise ValueError("incomplete row")
        except (HTTPException, ValueError, KeyError) as e:
            errors.append(f"Row {i}: {getattr(e, 'detail', e)}")
            continue
        r = db.query(StudentRoster).filter(StudentRoster.email == email).first() or \
            db.query(StudentRoster).filter(func.upper(StudentRoster.usn) == usn).first()
        if r:
            r.batch_year, r.semester, r.branch = year, sem, row["branch"].strip().upper()
            if row_scheme:
                r.scheme_id = row_scheme
            r.usn, r.name, r.phone, r.email = usn, row["name"].strip(), row["phone"].strip(), email
            _sync_profile(db, r)
            updated += 1
        else:
            db.add(StudentRoster(batch_year=year, semester=sem, branch=row["branch"].strip().upper(), usn=usn, scheme_id=row_scheme or by_kind["VTU"],
                                 name=row["name"].strip(), phone=row["phone"].strip(), email=email))
            added += 1
        db.flush()
    db.commit()
    return {"added": added, "updated": updated, "errors": errors[:50]}


@router.get("/export/content")
def export_content(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """One row per module: subject, credits, module name/description, notes and video links, other resources."""
    br = {b.id: b.code for b in db.query(Branch).all()}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["branch", "semester", "subject_code", "subject_name", "credits", "subject_description",
                "module_no", "module_title", "module_description", "notes_links", "youtube_links", "other_resources"])
    for s in db.query(Subject).filter(Subject.is_deleted == False).order_by(Subject.semester, Subject.branch_id, Subject.code).all():  # noqa: E712
        mods = db.query(Module).filter(Module.subject_id == s.id, Module.is_deleted == False).order_by(Module.module_number).all()  # noqa: E712
        subj_res = db.query(SubjectResource).filter(SubjectResource.subject_id == s.id, SubjectResource.module_id.is_(None), SubjectResource.is_deleted == False).all()  # noqa: E712
        base = [br.get(s.branch_id), s.semester, s.code, s.name, s.credits, s.description]
        if not mods:
            w.writerow(base + ["", "", "", "", "", " | ".join(f"{r.title}: {_res_out(r)['open_url']}" for r in subj_res)])
        for i, m in enumerate(mods):
            o = _module_out(db, m)
            other = [f"{r['title']}: {r['open_url']}" for r in o["resources"]]
            if i == 0:
                other += [f"[subject] {r.title}: {_res_out(r)['open_url']}" for r in subj_res]
            w.writerow(base + [m.module_number, m.title, m.description,
                               " | ".join(f"{n['title']}: {n['preview_url']}" for n in o["notes"]),
                               " | ".join(f"{v['title']}: {v['url']}" for v in o["videos"]),
                               " | ".join(other)])
    return {"filename": "subjects_modules_links.csv", "csv": buf.getvalue()}
