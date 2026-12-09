"""Admin Dashboard API (Part B: AD1-AD19, AC1-AC14, ACL1-ACL4, ADP1-ADP3, B2, B6, B7)."""
from __future__ import annotations

from collections import Counter
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import require_admin, require_super_admin
from ..models import (
    Branch,
    CalendarEvent,
    CareerGoal,
    Company,
    Course,
    DiagnosticQuestion,
    Drive,
    EditHistory,
    GoalSkillReq,
    InAppNotice,
    JobFeedSettings,
    Module,
    NoteResource,
    OffCampusOpening,
    Project,
    QuestionItem,
    QuestionPaper,
    Scheme,
    Skill,
    SkillPrerequisite,
    StudentProfile,
    StudentReport,
    StudentSavedJD,
    StudentSkillState,
    Subject,
    TimetableSlot,
    User,
    YouTubeLink,
)
from ..services.ai_service import (
    extract_calendar_events_with_ai,
    extract_jd_skills_with_ai,
    extract_question_paper_with_ai,
)
from ..services.graph_matching import (
    KNOWN_LEVEL_THRESHOLD,
    extract_skills_with_rapidfuzz,
    map_question_to_module_number,
    would_create_cycle,
)
from ..services.jobs_feed import run_link_checker
from ..services.parsers import (
    build_drive_urls,
    build_youtube_embed_url,
    dry_run_subjects_csv,
    extract_drive_file_id,
    extract_text_from_pdf_bytes,
    extract_youtube_video_id,
    parse_calendar_csv_bytes,
    parse_ics_bytes,
    validate_calendar_row,
)
from .deps import (
    cascade_hide_subject,
    compute_dependents_summary,
    enforce_college_scope,
    log_edit,
    restore_record,
    soft_delete_record,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


# --- Overview, Anonymous Analytics, Coverage To-Do, Reports, Edit History ---

@router.get("/overview")
def admin_overview(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """B1, AC13, B7: Anonymous counts and percentages only—never names or individual profiles."""
    student_count = db.query(User).filter(User.role == "student", User.is_active == True).count()
    drives_q = db.query(Drive).filter(Drive.is_deleted == False)
    if admin.role == "college_admin" and admin.college_id:
        drives_q = drives_q.filter(Drive.college_id == admin.college_id)
    drives = drives_q.all()

    open_reports = db.query(StudentReport).filter(StudentReport.status == "open").count()
    pending_quiz_drafts = db.query(DiagnosticQuestion).filter(
        DiagnosticQuestion.is_deleted == False, DiagnosticQuestion.status == "Draft"
    ).count()
    pending_q_drafts = db.query(QuestionItem).filter(
        QuestionItem.is_deleted == False, QuestionItem.status == "Draft"
    ).count()
    pending_skill_drafts = db.query(Skill).filter(
        Skill.is_deleted == False, Skill.status == "Draft"
    ).count()
    pending_goal_drafts = db.query(CareerGoal).filter(
        CareerGoal.is_deleted == False, CareerGoal.status == "Draft"
    ).count()

    broken_notes = db.query(NoteResource).filter(NoteResource.is_deleted == False, NoteResource.link_healthy == False).count()
    broken_yt = db.query(YouTubeLink).filter(YouTubeLink.is_deleted == False, YouTubeLink.link_healthy == False).count()
    broken_courses = db.query(Course).filter(Course.is_deleted == False, Course.link_healthy == False).count()

    # Anonymous skill gap frequencies across students
    skills = {s.id: s.name for s in db.query(Skill).filter(Skill.is_deleted == False).all()}
    stu_states = db.query(StudentSkillState).all()
    missing_counter: Counter[str] = Counter()
    total_profiles = max(1, student_count)

    by_user: dict[int, dict[int, int]] = {}
    for st in stu_states:
        eff = st.verified_level if st.verified_level is not None else st.claimed_level
        by_user.setdefault(st.user_id, {})[st.skill_id] = eff

    for sid, sname in skills.items():
        below = sum(1 for uid, umap in by_user.items() if umap.get(sid, 0) < KNOWN_LEVEL_THRESHOLD)
        if below > 0:
            missing_counter[sname] = round(below / total_profiles * 100)

    # Anonymous drive readiness (AC13)
    profiles = db.query(StudentProfile).all()
    drive_readiness = []
    for d in drives:
        eligible = 0
        matched_role = 0
        req_skills = d.skill_ids or []
        for p in profiles:
            cgpa_ok = d.min_cgpa is None or (p.cgpa is not None and p.cgpa >= d.min_cgpa)
            bl_ok = d.max_backlogs is None or (p.backlogs is None or p.backlogs <= d.max_backlogs)
            if cgpa_ok and bl_ok:
                eligible += 1
            umap = by_user.get(p.user_id, {})
            if req_skills and all(umap.get(s, 0) >= KNOWN_LEVEL_THRESHOLD for s in req_skills):
                matched_role += 1
        drive_readiness.append({
            "drive_id": d.id,
            "company": d.company_name,
            "role": d.role,
            "domain": d.domain,
            "skills_text": d.skills_text or [],
            "other_skills_text": d.other_skills_text or [],
            "drive_date": d.drive_date,
            "eligible_pct": round(eligible / total_profiles * 100),
            "role_ready_pct": round(matched_role / total_profiles * 100),
            "missing_skills": [skills.get(s, "") for s in req_skills if s in skills],
        })

    # Coverage to-do list (AD17, ACL4, ADP3)
    todo: list[dict[str, str]] = []
    subjects = db.query(Subject).filter(Subject.is_deleted == False).all()
    mods_by_sub: dict[int, list] = {}
    for m in db.query(Module).filter(Module.is_deleted == False).all():  # noqa: E712
        mods_by_sub.setdefault(m.subject_id, []).append(m)
    notes_by_sub: dict[int, set] = {}
    for sid, mid in db.query(NoteResource.subject_id, NoteResource.module_id).filter(NoteResource.is_deleted == False).all():  # noqa: E712
        notes_by_sub.setdefault(sid, set()).add(mid)
    for sub in subjects:
        mods = mods_by_sub.get(sub.id, [])
        if not mods:
            todo.append({"type": "coverage", "message": f"{sub.name} ({sub.code}) has no modules yet"})
        else:
            note_mod_ids = notes_by_sub.get(sub.id, set())
            missing_m = [m.module_number for m in mods if m.id not in note_mod_ids]
            if missing_m:
                todo.append({"type": "notes", "message": f"{sub.name}: missing notes for module(s) {', '.join(map(str, missing_m))}"})

    if pending_quiz_drafts:
        todo.append({"type": "review", "message": f"{pending_quiz_drafts} diagnostic quiz question(s) wait for review"})
    if pending_q_drafts:
        todo.append({"type": "review", "message": f"{pending_q_drafts} extracted exam question(s) wait for approval"})
    if pending_skill_drafts:
        todo.append({"type": "review", "message": f"{pending_skill_drafts} student-proposed skill(s) wait for approval"})
    if pending_goal_drafts:
        todo.append({"type": "review", "message": f"{pending_goal_drafts} student-proposed career goal(s) wait for approval"})

    unknown_jd_terms = Counter()
    for jd in db.query(StudentSavedJD).all():
        for kw in (jd.unknown_keywords or []):
            unknown_jd_terms[kw] += 1

    # Curriculum & platform metrics for cleaner Admin Overview
    from ..models import Branch, Project, StudentRoster, SubjectResource
    unique_sub_codes = len({(s.scheme_id, s.code) for s in subjects})
    codes_with_mods = len({(s.scheme_id, s.code) for s in subjects if mods_by_sub.get(s.id)})
    modules_total = sum(len(v) for v in mods_by_sub.values())
    notes_total = db.query(NoteResource).filter(NoteResource.is_deleted == False).count()  # noqa: E712
    resources_total = db.query(SubjectResource).filter(SubjectResource.is_deleted == False).count()  # noqa: E712
    videos_total = db.query(YouTubeLink).filter(YouTubeLink.is_deleted == False).count()  # noqa: E712
    papers_total = db.query(QuestionPaper).filter(QuestionPaper.is_deleted == False).count()  # noqa: E712
    roster_total = db.query(StudentRoster).count()
    branches_count = db.query(Branch).count()
    goals_total = db.query(CareerGoal).filter(CareerGoal.is_deleted == False, CareerGoal.status == "Published").count()  # noqa: E712
    skills_total = db.query(Skill).filter(Skill.is_deleted == False, Skill.status == "Published").count()  # noqa: E712
    projects_total = db.query(Project).filter(Project.is_deleted == False, Project.status == "Published").count()  # noqa: E712
    coverage_pct = round(codes_with_mods * 100 / max(1, unique_sub_codes))

    # Students registered per company (drive)
    from ..models import StudentDriveRegistration
    drive_ids = [d.id for d in drives]
    regs_by_drive: dict[int, list] = {}
    if drive_ids:
        rows = (
            db.query(StudentDriveRegistration, User)
            .join(User, User.id == StudentDriveRegistration.user_id)
            .filter(StudentDriveRegistration.drive_id.in_(drive_ids))
            .order_by(StudentDriveRegistration.registered_at)
            .all()
        )
        for reg, u in rows:
            regs_by_drive.setdefault(reg.drive_id, []).append({"id": u.id, "name": u.name, "usn": u.usn, "email": u.email})
    company_registrations = [
        {
            "drive_id": d.id,
            "company": d.company_name,
            "role": d.role,
            "drive_date": d.drive_date,
            "students": regs_by_drive.get(d.id, []),
        }
        for d in drives
    ]
    companies_total = len({(d.company_name or "").strip().lower() for d in drives})

    return {
        "company_registrations": company_registrations,
        "counts": {
            "companies_total": companies_total,
            "subjects_total": unique_sub_codes,
            "students_anonymous": student_count,
            "roster_total": roster_total,
            "branches_count": branches_count,
            "upcoming_drives": len(drives),
            "pending_reviews": pending_quiz_drafts + pending_q_drafts + pending_skill_drafts + pending_goal_drafts,
            "broken_links": broken_notes + broken_yt + broken_courses,
            "open_reports": open_reports,
            "goals_total": goals_total,
            "skills_total": skills_total,
            "projects_total": projects_total,
        },
        "curriculum_coverage": {
            "unique_subjects": unique_sub_codes,
            "subjects_with_modules": codes_with_mods,
            "coverage_pct": coverage_pct,
            "modules_total": modules_total,
            "notes_total": notes_total,
            "resources_total": resources_total,
            "videos_total": videos_total,
            "papers_total": papers_total,
        },
        "common_missing_skills": [{"skill": k, "pct_students": v} for k, v in missing_counter.most_common(6)],
        "drive_readiness": drive_readiness,
        "unknown_jd_skills": [{"keyword": k, "mentions": v} for k, v in unknown_jd_terms.most_common(8)],
        "todo": todo[:12],
    }


@router.get("/alerts")
def admin_alerts(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Admin alerts: only open student reports and student-proposed skills / career goals.

    Each item disappears as soon as the admin accepts/rejects the request or resolves the report."""
    alerts: list[dict] = []
    open_reps = (
        db.query(StudentReport)
        .filter(StudentReport.status == "open")
        .order_by(StudentReport.created_at.desc())
        .limit(50)
        .all()
    )
    for r in open_reps:
        if r.target_type == "skill_request":
            kind, title, route = "skill_request", f"New skill request: {r.summary.replace('New skill request: ', '')[:90]}", "/admin/career"
        elif r.target_type == "goal_request":
            kind, title, route = "goal_request", f"New career goal request: {r.summary.replace('New career goal request: ', '')[:90]}", "/admin/career"
        else:
            kind, title, route = "report", f"Student report ({r.target_type}): {r.summary[:90]}", "/admin/reports"
        alerts.append({
            "id": f"rep_{r.id}",
            "kind": kind,
            "severity": "high" if kind == "report" else "medium",
            "title": title,
            "message": r.details or ("Accept or reject it in Career → Skills & goals." if route == "/admin/career" else "Needs admin review in Reports."),
            "route": route,
        })
    return {"alerts": alerts, "count": len(alerts)}


@router.get("/history")
def list_edit_history(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(EditHistory).order_by(EditHistory.created_at.desc()).limit(40).all()
    return [
        {
            "id": r.id,
            "table_name": r.table_name,
            "record_id": r.record_id,
            "action": r.action,
            "actor_user_id": r.actor_user_id,
            "old_value": r.old_value,
            "new_value": r.new_value,
            "undone": r.undone,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/history/undo-last")
def undo_last_admin_edit(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    last = db.query(EditHistory).filter(EditHistory.undone == False).order_by(EditHistory.created_at.desc()).first()
    if not last:
        return {"undone": False, "message": "No edit history to undo"}
    model_map = {
        "subjects": Subject,
        "modules": Module,
        "skills": Skill,
        "career_goals": CareerGoal,
        "drives": Drive,
        "courses": Course,
        "projects": Project,
        "calendar_events": CalendarEvent,
    }
    model = model_map.get(last.table_name)
    if model and last.old_value:
        obj = db.get(model, last.record_id)
        if obj:
            for k, v in last.old_value.items():
                if hasattr(obj, k):
                    setattr(obj, k, v)
    last.undone = True
    db.commit()
    return {"undone": True, "table_name": last.table_name, "record_id": last.record_id}


@router.get("/reports")
def list_reports(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(StudentReport).order_by(StudentReport.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "summary": r.summary,
            "details": r.details,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.put("/reports/{report_id}/resolve")
def resolve_report(report_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rep = db.get(StudentReport, report_id)
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found")
    rep.status = "resolved"
    if rep.user_id:
        db.add(InAppNotice(
            user_id=rep.user_id,
            title="Your report was resolved",
            message=f"Admin resolved your report: {rep.summary[:150]}",
            kind="report_resolved",
        ))
    db.commit()
    return {"resolved": True}


@router.post("/link-checker")
async def trigger_link_checker(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return await run_link_checker(db)


# --- Academic Admin CRUD: Schemes, Branches, Subjects, Modules, Notes, YouTube, Question Papers ---

class SchemeReq(BaseModel):
    name: str
    kind: str = "VTU"
    college_id: Optional[int] = None
    scheme_year: int = 2022
    status: str = "Published"


class BranchReq(BaseModel):
    scheme_id: int
    code: str
    name: str
    cycle: Optional[str] = None
    status: str = "Published"


class SubjectReq(BaseModel):
    scheme_id: int
    branch_id: int
    semester: int = Field(ge=1, le=8)
    code: str
    name: str
    credits: int = 4
    description: str = ""
    subject_type: str = "Theory"
    is_elective: bool = False
    priority: int = Field(default=5, ge=1, le=10)
    status: str = "Draft"


class ModuleReq(BaseModel):
    subject_id: int
    module_number: int = Field(ge=1, le=10)
    title: str
    description: str = ""
    topics: list[str] = []
    estimated_hours: float = 4.0
    status: str = "Published"


class NoteReq(BaseModel):
    subject_id: int
    module_id: int
    title: str
    drive_url: str
    diagram_note: str = "diagrams: see the PDF"
    extracted_text: str = ""
    status: str = "Published"


class YouTubeReq(BaseModel):
    subject_id: int
    module_id: Optional[int] = None
    title: str
    url: str
    status: str = "Published"


class QuestionPaperReq(BaseModel):
    subject_id: int
    title: str
    drive_url: str
    exam_month: str
    exam_year: int
    scheme_pattern: str = "VTU_5_MOD"
    raw_text: str = ""


class QuestionItemUpdateReq(BaseModel):
    module_id: Optional[int] = None
    q_number: Optional[str] = None
    part: Optional[str] = None
    text: Optional[str] = None
    marks: Optional[int] = None
    topic: Optional[str] = None
    status: Optional[str] = None


@router.get("/academic/subjects")
def admin_list_subjects(include_deleted: bool = False, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(Subject)
    if not include_deleted:
        q = q.filter(Subject.is_deleted == False)
    rows = q.all()
    out = []
    for s in rows:
        mods = db.query(Module).filter(Module.subject_id == s.id, Module.is_deleted == False).order_by(Module.module_number).all()
        notes = db.query(NoteResource).filter(NoteResource.subject_id == s.id, NoteResource.is_deleted == False).all()
        videos = db.query(YouTubeLink).filter(YouTubeLink.subject_id == s.id, YouTubeLink.is_deleted == False).all()
        papers = db.query(QuestionPaper).filter(QuestionPaper.subject_id == s.id, QuestionPaper.is_deleted == False).all()
        out.append({
            "id": s.id,
            "scheme_id": s.scheme_id,
            "branch_id": s.branch_id,
            "semester": s.semester,
            "code": s.code,
            "name": s.name,
            "credits": s.credits,
            "description": s.description,
            "subject_type": s.subject_type,
            "is_elective": s.is_elective,
            "priority": s.priority,
            "status": s.status,
            "is_deleted": s.is_deleted,
            "modules": [{"id": m.id, "module_number": m.module_number, "title": m.title, "description": m.description, "topics": m.topics, "estimated_hours": m.estimated_hours, "status": m.status} for m in mods],
            "notes": [{"id": n.id, "module_id": n.module_id, "title": n.title, "drive_file_id": n.drive_file_id, "has_extracted_text": bool(n.extracted_text.strip()), "link_healthy": n.link_healthy, "status": n.status, **build_drive_urls(n.drive_file_id)} for n in notes],
            "videos": [{"id": v.id, "module_id": v.module_id, "title": v.title, "url": v.url, "embed_url": build_youtube_embed_url(v.video_id), "status": v.status} for v in videos],
            "papers": [{"id": p.id, "title": p.title, "exam_month": p.exam_month, "exam_year": p.exam_year, "status": p.status, **build_drive_urls(p.drive_file_id)} for p in papers],
        })
    return out


@router.post("/academic/schemes")
def create_scheme(req: SchemeReq, admin: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    obj = Scheme(**req.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    log_edit(db, "schemes", obj.id, "create", admin.id, None, req.model_dump())
    db.commit()
    return {"id": obj.id}


@router.post("/academic/branches")
def create_branch(req: BranchReq, admin: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    obj = Branch(**req.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"id": obj.id}


@router.post("/academic/subjects")
def create_subject(req: SubjectReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(Subject).filter(Subject.code == req.code.strip(), Subject.branch_id == req.branch_id, Subject.is_deleted == False).first():
        raise HTTPException(status_code=409, detail=f"Subject code {req.code} already exists for this branch.")
    obj = Subject(**req.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    log_edit(db, "subjects", obj.id, "create", admin.id, None, req.model_dump())
    db.commit()
    return {"id": obj.id, "status": obj.status}


@router.put("/academic/subjects/{subject_id}")
def update_subject(subject_id: int, req: SubjectReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    obj = db.get(Subject, subject_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Subject not found")
    old = {"name": obj.name, "code": obj.code, "status": obj.status, "exam_date": obj.exam_date}
    for k, v in req.model_dump().items():
        setattr(obj, k, v)
    log_edit(db, "subjects", obj.id, "edit", admin.id, old, req.model_dump())
    db.commit()
    return {"updated": True}


@router.put("/academic/subjects/{subject_id}/visibility")
def toggle_subject_visibility(subject_id: int, hide: bool = Query(...), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    obj = db.get(Subject, subject_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Subject not found")
    old_status = obj.status
    obj.status = "Hidden" if hide else "Published"
    cascade_hide_subject(db, subject_id, hide)
    log_edit(db, "subjects", subject_id, "hide" if hide else "show", admin.id, {"status": old_status}, {"status": obj.status})
    db.commit()
    return {"id": subject_id, "status": obj.status}


@router.get("/dependents/{table_name}/{record_id}")
def check_dependents(table_name: str, record_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return compute_dependents_summary(db, table_name, record_id)


@router.delete("/academic/subjects/{subject_id}")
def delete_subject(subject_id: int, force: bool = False, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return soft_delete_record(db, Subject, subject_id, admin.id, "subjects", force=force)


@router.post("/academic/subjects/{subject_id}/restore")
def restore_subject(subject_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return restore_record(db, Subject, subject_id, admin.id, "subjects")


@router.post("/academic/subjects/bulk-csv-dry-run")
async def bulk_subjects_csv_dry_run(file: UploadFile = File(...), admin: User = Depends(require_admin)):
    data = await file.read()
    return dry_run_subjects_csv(data)


@router.post("/academic/subjects/bulk-csv-confirm")
def bulk_subjects_csv_confirm(rows: list[SubjectReq], admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    created = 0
    for r in rows:
        existing = db.query(Subject).filter(Subject.code == r.code, Subject.scheme_id == r.scheme_id, Subject.is_deleted == False).first()
        if existing:
            existing.name = r.name
            existing.semester = r.semester
            existing.credits = r.credits
        else:
            db.add(Subject(**r.model_dump()))
            created += 1
    db.commit()
    return {"created": created}


def _refuse_chapters_for_module_free(db: Session, subject_id: int | None) -> None:
    from ..services.subject_policy import is_module_free

    sub = db.get(Subject, subject_id) if subject_id else None
    if sub and is_module_free(sub.subject_type, sub.name):
        raise HTTPException(status_code=400, detail=f"{sub.name} has no chapters (labs, projects, internships and NSS/Yoga). Add its files under Additional resources instead.")


@router.post("/academic/modules")
def create_module(req: ModuleReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    _refuse_chapters_for_module_free(db, req.subject_id)
    obj = Module(**req.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"id": obj.id}


@router.post("/academic/notes")
def create_note(req: NoteReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    file_id = extract_drive_file_id(req.drive_url)
    if not file_id:
        raise HTTPException(status_code=400, detail="Only valid Google Drive links or Drive file IDs are accepted. Set sharing to 'Anyone with the link'.")
    obj = NoteResource(
        subject_id=req.subject_id,
        module_id=req.module_id,
        title=req.title,
        drive_file_id=file_id,
        diagram_note=req.diagram_note,
        extracted_text=req.extracted_text,
        status=req.status,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"id": obj.id, "drive_file_id": file_id, **build_drive_urls(file_id)}


@router.post("/academic/notes/{note_id}/extract-text")
async def extract_note_text_from_pdf(
    note_id: int,
    file: Optional[UploadFile] = File(default=None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """AD7: Extract text for AI from uploaded PDF (or Drive public export) and save in DB."""
    note = db.get(NoteResource, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    if file is not None:
        raw_bytes = await file.read()
        text = extract_text_from_pdf_bytes(raw_bytes)
        if not text.strip():
            raise HTTPException(status_code=400, detail="No selectable text found in PDF.")
        note.extracted_text = text[:40000]
        db.commit()
        return {"extracted_chars": len(note.extracted_text), "note_id": note.id}
    return {"extracted_chars": len(note.extracted_text), "note_id": note.id}


@router.post("/academic/youtube")
def create_youtube_link(req: YouTubeReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    vid = extract_youtube_video_id(req.url)
    if not vid:
        raise HTTPException(status_code=400, detail="Only valid YouTube links are accepted.")
    obj = YouTubeLink(
        subject_id=req.subject_id,
        module_id=req.module_id,
        title=req.title,
        url=req.url,
        video_id=vid,
        status=req.status,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"id": obj.id, "video_id": vid, "embed_url": build_youtube_embed_url(vid)}


@router.post("/academic/question-papers")
async def create_and_extract_paper(req: QuestionPaperReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """AD9-AD10: Save paper as Draft, run one-time AI extraction & VTU module mapping for review."""
    file_id = extract_drive_file_id(req.drive_url)
    if not file_id:
        raise HTTPException(status_code=400, detail="Valid Google Drive link required for question paper")
    paper = QuestionPaper(
        subject_id=req.subject_id,
        title=req.title,
        drive_file_id=file_id,
        exam_month=req.exam_month,
        exam_year=req.exam_year,
        scheme_pattern=req.scheme_pattern,
        raw_text=req.raw_text,
        status="Draft",
    )
    db.add(paper)
    db.flush()

    mods = db.query(Module).filter(Module.subject_id == req.subject_id, Module.is_deleted == False).all()
    mod_by_num = {m.module_number: m.id for m in mods}

    extracted = await extract_question_paper_with_ai(True, req.raw_text) if req.raw_text.strip() else []
    created_items = []
    for item in extracted:
        mod_num = map_question_to_module_number(str(item.get("q_number", "1")), req.scheme_pattern)
        qi = QuestionItem(
            paper_id=paper.id,
            subject_id=req.subject_id,
            module_id=mod_by_num.get(mod_num),
            q_number=str(item.get("q_number", "1")),
            part=str(item.get("part", "a")),
            text=str(item.get("text", "")),
            marks=int(item.get("marks", 10)),
            topic=str(item.get("topic", "General")),
            status="Draft",
        )
        db.add(qi)
        created_items.append(qi)
    db.commit()
    return {"paper_id": paper.id, "extracted_draft_count": len(created_items)}


@router.get("/academic/question-papers/{paper_id}/review")
def get_paper_review(paper_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    paper = db.get(QuestionPaper, paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")
    items = db.query(QuestionItem).filter(QuestionItem.paper_id == paper_id, QuestionItem.is_deleted == False).all()
    return {
        "paper": {"id": paper.id, "title": paper.title, "status": paper.status, **build_drive_urls(paper.drive_file_id)},
        "questions": [
            {"id": q.id, "module_id": q.module_id, "q_number": q.q_number, "part": q.part, "text": q.text, "marks": q.marks, "topic": q.topic, "status": q.status}
            for q in items
        ],
    }


@router.put("/academic/question-items/{item_id}")
def update_extracted_question(item_id: int, req: QuestionItemUpdateReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.get(QuestionItem, item_id)
    if not q:
        raise HTTPException(status_code=404, detail="Question item not found")
    for k, v in req.model_dump(exclude_unset=True).items():
        setattr(q, k, v)
    db.commit()
    return {"updated": True}


@router.post("/academic/question-papers/{paper_id}/approve")
def approve_question_paper(paper_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    paper = db.get(QuestionPaper, paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")
    paper.status = "Published"
    db.query(QuestionItem).filter(QuestionItem.paper_id == paper_id, QuestionItem.is_deleted == False).update({"status": "Published"})
    db.commit()
    return {"published": True}


# --- Career Admin CRUD (AC1-AC14) ---

class SkillReq(BaseModel):
    name: str
    category: str = "Technical"
    estimated_hours_per_level: float = 6.0
    prerequisite_ids: list[int] = []


class GoalReq(BaseModel):
    name: str
    description: str = ""
    skill_reqs: list[dict[str, int]] = []  # [{"skill_id": 1, "required_level": 3}]


class CompanyReq(BaseModel):
    name: str
    company_type: str = "Product"
    website: str = ""


class DriveReq(BaseModel):
    college_id: Optional[int] = None
    company_id: Optional[int] = None
    company_name: str
    role: str
    goal_id: Optional[int] = None
    jd_text: str = ""
    skill_ids: list[int] = []
    drive_date: Optional[str] = None
    package_lpa: Optional[float] = None
    min_cgpa: Optional[float] = None
    max_backlogs: Optional[int] = None
    rounds: list[str] = []
    registration_link: str = ""
    domain: str = ""
    skills_text: list[str] = []
    other_skills_text: list[str] = []
    status: str = "Draft"


class OpeningReq(BaseModel):
    title: str
    company: str
    location: str = "India"
    salary_display: str = "Not listed"
    url: str = ""
    description: str = ""
    closing_date: Optional[str] = None
    interview_date: Optional[str] = None
    status: str = "Published"


class CourseReq(BaseModel):
    skill_id: Optional[int] = None
    title: str
    platform: str
    url: str
    level: int = 1
    duration_hours: float = 12.0
    is_free: bool = True
    start_date: Optional[str] = None
    status: str = "Published"


class ProjectReq(BaseModel):
    goal_id: Optional[int] = None
    title: str
    description: str = ""
    skill_ids: list[int] = []
    difficulty: str = "Medium"
    estimated_hours: float = 20.0
    milestones: list[str] = []
    semester_guideline: str = ""
    status: str = "Published"


class JDExtractDraftReq(BaseModel):
    jd_text: str


class JobFeedUpdateReq(BaseModel):
    goals: list[str]
    keywords: list[str]
    cities: list[str]


@router.get("/career/all")
def admin_career_data(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    skills = db.query(Skill).filter(Skill.is_deleted == False).all()
    prereqs = db.query(SkillPrerequisite).filter(SkillPrerequisite.is_deleted == False).all()
    goals = db.query(CareerGoal).filter(CareerGoal.is_deleted == False).all()
    goal_reqs = db.query(GoalSkillReq).filter(GoalSkillReq.is_deleted == False).all()
    companies = db.query(Company).filter(Company.is_deleted == False).all()
    drives_q = db.query(Drive).filter(Drive.is_deleted == False)
    if admin.role == "college_admin" and admin.college_id:
        drives_q = drives_q.filter(Drive.college_id == admin.college_id)
    drives = drives_q.all()
    courses = db.query(Course).filter(Course.is_deleted == False).all()
    projects = db.query(Project).filter(Project.is_deleted == False).all()
    openings = db.query(OffCampusOpening).filter(OffCampusOpening.is_deleted == False).all()
    # Load Draft diagnostic questions first + cap to keep /career/all response instant
    quiz_qs = (
        db.query(DiagnosticQuestion)
        .filter(DiagnosticQuestion.is_deleted == False)
        .order_by((DiagnosticQuestion.status == "Draft").desc(), DiagnosticQuestion.id.desc())
        .limit(120)
        .all()
    )
    jf = db.query(JobFeedSettings).first()
    settings = get_settings()

    return {
        "skills": [
            {
                "id": s.id,
                "name": s.name,
                "category": s.category,
                "estimated_hours_per_level": s.estimated_hours_per_level,
                "prerequisite_ids": [p.prerequisite_skill_id for p in prereqs if p.skill_id == s.id],
                "status": s.status,
            }
            for s in skills
        ],
        "goals": [
            {
                "id": g.id,
                "name": g.name,
                "description": g.description,
                "skill_reqs": [{"skill_id": r.skill_id, "required_level": r.required_level} for r in goal_reqs if r.goal_id == g.id],
                "status": g.status,
            }
            for g in goals
        ],
        "companies": [{"id": c.id, "name": c.name, "company_type": c.company_type, "website": c.website} for c in companies],
        "drives": [
            {
                "id": d.id,
                "college_id": d.college_id,
                "company_id": d.company_id,
                "company_name": d.company_name,
                "role": d.role,
                "goal_id": d.goal_id,
                "skill_ids": d.skill_ids,
                "jd_text": d.jd_text,
                "domain": d.domain,
                "skills_text": d.skills_text or [],
                "other_skills_text": d.other_skills_text or [],
                "rounds": d.rounds or [],
                "registration_link": d.registration_link,
                "drive_date": d.drive_date,
                "package_lpa": d.package_lpa,
                "min_cgpa": d.min_cgpa,
                "max_backlogs": d.max_backlogs,
                "status": d.status,
            }
            for d in drives
        ],
        "openings": [{"id": o.id, "title": o.title, "company": o.company, "location": o.location, "salary_display": o.salary_display, "source": o.source, "status": o.status} for o in openings],
        "courses": [{"id": c.id, "title": c.title, "platform": c.platform, "url": c.url, "skill_id": c.skill_id, "level": c.level, "duration_hours": c.duration_hours, "is_free": c.is_free, "link_healthy": c.link_healthy, "status": c.status} for c in courses],
        "projects": [{"id": p.id, "title": p.title, "difficulty": p.difficulty, "estimated_hours": p.estimated_hours, "milestones": p.milestones, "status": p.status} for p in projects],
        "diagnostic_questions": [{"id": q.id, "skill_id": q.skill_id, "level": q.level, "q_type": q.q_type, "prompt": q.prompt, "status": q.status} for q in quiz_qs],
        "job_feed_settings": {
            "goals": jf.goals if jf else [],
            "keywords": jf.keywords if jf else [],
            "cities": jf.cities if jf else [],
            "calls_remaining": max(0, settings.adzuna_monthly_limit - (jf.calls_used_this_month if jf else 0)),
        },
    }


@router.post("/career/skills")
def create_skill(req: SkillReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    sk = Skill(name=req.name, category=req.category, estimated_hours_per_level=req.estimated_hours_per_level)
    db.add(sk)
    db.flush()

    all_skills = [{"id": s.id, "name": s.name} for s in db.query(Skill).filter(Skill.is_deleted == False).all()]
    edges = [(p.prerequisite_skill_id, p.skill_id) for p in db.query(SkillPrerequisite).filter(SkillPrerequisite.is_deleted == False).all()]

    for pid in req.prerequisite_ids:
        if would_create_cycle(all_skills, edges, pid, sk.id):
            db.rollback()
            raise HTTPException(status_code=400, detail="Rejected: adding this prerequisite creates a dependency cycle.")
        db.add(SkillPrerequisite(skill_id=sk.id, prerequisite_skill_id=pid))
        edges.append((pid, sk.id))
    db.commit()
    return {"id": sk.id}


def _notify_request_result(db: Session, target_type: str, target_id: int, name: str, label: str, accepted: bool) -> None:
    """Tell the student who proposed a skill / career goal whether the admin accepted it."""
    uids = {
        r.user_id
        for r in db.query(StudentReport).filter(StudentReport.target_type == target_type, StudentReport.target_id == target_id).all()
        if r.user_id
    }
    for uid in uids:
        db.add(InAppNotice(
            user_id=uid,
            title=f"Your {label} request was {'accepted' if accepted else 'declined'}",
            message=f"'{name}' was {'accepted by admin. It is now available to all students.' if accepted else 'declined by admin.'}",
            kind="request_accepted" if accepted else "request_declined",
        ))


@router.put("/career/skills/{skill_id}/review")
def review_student_skill(
    skill_id: int,
    status_val: str = Query("Published"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Accept (Publish) or reject (Hide/delete) a student-proposed skill so all students can see valid ones."""
    sk = db.get(Skill, skill_id)
    if not sk:
        raise HTTPException(status_code=404, detail="Skill not found")
    if status_val == "Published":
        sk.status = "Published"
        sk.is_deleted = False
    else:
        sk.status = "Hidden"
        sk.is_deleted = True
    _notify_request_result(db, "skill_request", skill_id, sk.name, "skill", status_val == "Published")
    db.query(StudentReport).filter(
        StudentReport.target_type == "skill_request", StudentReport.target_id == skill_id
    ).update({"status": "resolved"})
    log_edit(db, "skills", skill_id, f"review_{status_val.lower()}", admin.id, None, {"status": sk.status})
    db.commit()
    return {"id": sk.id, "status": sk.status}


@router.post("/career/skills/{skill_id}/prerequisites/{prereq_id}")
def add_skill_prerequisite(skill_id: int, prereq_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    """AC2: Cycle-checked prerequisite insertion using NetworkX."""
    all_skills = [{"id": s.id, "name": s.name} for s in db.query(Skill).filter(Skill.is_deleted == False).all()]
    edges = [(p.prerequisite_skill_id, p.skill_id) for p in db.query(SkillPrerequisite).filter(SkillPrerequisite.is_deleted == False).all()]
    if would_create_cycle(all_skills, edges, prereq_id, skill_id):
        raise HTTPException(status_code=400, detail="Rejected: prerequisite cycle detected.")
    db.add(SkillPrerequisite(skill_id=skill_id, prerequisite_skill_id=prereq_id))
    db.commit()
    return {"added": True}


@router.delete("/career/skills/{skill_id}")
def delete_skill(skill_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    return soft_delete_record(db, Skill, skill_id, admin.id, "skills")


@router.post("/career/goals")
def create_goal(req: GoalReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    g = CareerGoal(name=req.name, description=req.description)
    db.add(g)
    db.flush()
    for sr in req.skill_reqs:
        db.add(GoalSkillReq(goal_id=g.id, skill_id=sr["skill_id"], required_level=sr.get("required_level", 3)))
    db.commit()
    return {"id": g.id}


@router.put("/career/goals/{goal_id}")
def update_goal(goal_id: int, req: GoalReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    g = db.get(CareerGoal, goal_id)
    if not g or g.is_deleted:
        raise HTTPException(status_code=404, detail="Career goal not found")
    g.name = req.name
    g.description = req.description
    db.query(GoalSkillReq).filter(GoalSkillReq.goal_id == goal_id).delete(synchronize_session=False)
    for sr in req.skill_reqs:
        db.add(GoalSkillReq(goal_id=g.id, skill_id=sr["skill_id"], required_level=sr.get("required_level", 3), status="Published"))
    log_edit(db, "career_goals", goal_id, "update", admin.id, None, {"name": g.name})
    db.commit()
    return {"id": g.id, "updated": True}


@router.delete("/career/goals/{goal_id}")
def delete_goal(goal_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return soft_delete_record(db, CareerGoal, goal_id, admin.id, "career_goals")


@router.put("/career/goals/{goal_id}/review")
def review_student_goal(
    goal_id: int,
    status_val: str = Query("Published"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Accept (Publish) or reject (Hide/delete) a student-proposed career goal so all students can see valid ones."""
    g = db.get(CareerGoal, goal_id)
    if not g:
        raise HTTPException(status_code=404, detail="Career goal not found")
    if status_val == "Published":
        g.status = "Published"
        g.is_deleted = False
        db.query(GoalSkillReq).filter(GoalSkillReq.goal_id == goal_id, GoalSkillReq.is_deleted == False).update({"status": "Published"})
    else:
        g.status = "Hidden"
        g.is_deleted = True
    _notify_request_result(db, "goal_request", goal_id, g.name, "career goal", status_val == "Published")
    db.query(StudentReport).filter(
        StudentReport.target_type == "goal_request", StudentReport.target_id == goal_id
    ).update({"status": "resolved"})
    log_edit(db, "career_goals", goal_id, f"review_{status_val.lower()}", admin.id, None, {"status": g.status})
    db.commit()
    return {"id": g.id, "status": g.status}


@router.post("/career/companies")
def create_company(req: CompanyReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = Company(**req.model_dump())
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id}


@router.post("/career/drives")
def create_drive(req: DriveReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target_college = req.college_id or admin.college_id or 1
    enforce_college_scope(admin, target_college)
    data = req.model_dump()
    data["college_id"] = target_college
    d = Drive(**data)
    db.add(d)
    db.commit()
    db.refresh(d)
    log_edit(db, "drives", d.id, "create", admin.id, None, data)
    db.commit()
    return {"id": d.id, "status": d.status}


@router.put("/career/drives/{drive_id}")
def update_drive(drive_id: int, req: DriveReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(Drive, drive_id)
    if not d:
        raise HTTPException(status_code=404, detail="Drive not found")
    enforce_college_scope(admin, d.college_id)
    old_date = d.drive_date
    for k, v in req.model_dump(exclude={"college_id"}).items():
        setattr(d, k, v)
    # B2: When a drive date changes, notify affected students
    if req.drive_date and req.drive_date != old_date:
        db.add(
            InAppNotice(
                college_id=d.college_id,
                title=f"Drive date updated: {d.company_name}",
                message=f"{d.company_name} ({d.role}) drive date changed from {old_date or 'TBD'} to {req.drive_date}.",
                kind="drive_update",
            )
        )
    db.commit()
    return {"updated": True}


@router.put("/career/drives/{drive_id}/visibility")
def toggle_drive_visibility(drive_id: int, hide: bool = Query(...), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(Drive, drive_id)
    if not d:
        raise HTTPException(status_code=404, detail="Drive not found")
    enforce_college_scope(admin, d.college_id)
    d.status = "Hidden" if hide else "Published"
    db.commit()
    return {"status": d.status}


@router.delete("/career/drives/{drive_id}")
def delete_drive(drive_id: int, force: bool = False, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(Drive, drive_id)
    if d:
        enforce_college_scope(admin, d.college_id)
    return soft_delete_record(db, Drive, drive_id, admin.id, "drives", force=force)


@router.post("/career/jd-to-skills-draft")
async def ai_jd_to_skills_draft(req: JDExtractDraftReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """AC7: Gemini lists JD skills as a Draft for admin review."""
    skills = [{"id": s.id, "name": s.name} for s in db.query(Skill).filter(Skill.is_deleted == False).all()]
    ai_terms = await extract_jd_skills_with_ai(db, True, req.jd_text)
    matched = extract_skills_with_rapidfuzz(req.jd_text, skills, ai_terms)
    return {"status": "Draft", **matched}


@router.post("/career/openings")
def create_manual_opening(req: OpeningReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    obj = OffCampusOpening(source="admin", **req.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"id": obj.id}


@router.post("/career/courses")
def create_course(req: CourseReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    obj = Course(**req.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"id": obj.id}


@router.post("/career/projects")
def create_project(req: ProjectReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    obj = Project(**req.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return {"id": obj.id}


@router.put("/career/diagnostic-questions/{qid}/status")
def review_diagnostic_question(qid: int, status_val: str = Query(...), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.get(DiagnosticQuestion, qid)
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    q.status = status_val
    db.commit()
    return {"id": q.id, "status": q.status}


@router.put("/career/job-feed-settings")
def update_job_feed_settings(req: JobFeedUpdateReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    cfg = db.query(JobFeedSettings).first()
    if not cfg:
        cfg = JobFeedSettings()
        db.add(cfg)
    cfg.goals = req.goals
    cfg.keywords = req.keywords
    cfg.cities = req.cities
    db.commit()
    return {"updated": True}


# --- College Calendar & Section Timetables (ACL1-ACL4, ADP1-ADP3) ---

class AdminCalEventReq(BaseModel):
    college_id: Optional[int] = None
    scheme_id: Optional[int] = None
    semester: Optional[int] = None
    title: str
    event_type: str = "other"
    start_date: str
    end_date: Optional[str] = None
    subject_code: Optional[str] = None


class AdminCalPublishReq(BaseModel):
    college_id: Optional[int] = None
    events: list[AdminCalEventReq]


class SectionSlotReq(BaseModel):
    college_id: Optional[int] = None
    branch_id: int
    semester: int
    section: str = "A"
    day_of_week: int = Field(ge=0, le=6)
    start_time: str
    end_time: str
    label: str
    lab_batch: Optional[str] = None


@router.get("/calendar")
def admin_get_college_calendar(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(CalendarEvent).filter(CalendarEvent.scope == "college", CalendarEvent.is_deleted == False)
    if admin.role == "college_admin" and admin.college_id:
        q = q.filter(CalendarEvent.college_id == admin.college_id)
    rows = q.all()
    return [
        {
            "id": e.id,
            "college_id": e.college_id,
            "semester": e.semester,
            "title": e.title,
            "event_type": e.event_type,
            "start_date": e.start_date,
            "end_date": e.end_date,
            "subject_code": e.subject_code,
            "status": e.status,
            "version": e.version,
        }
        for e in rows
    ]


@router.post("/calendar/upload-preview")
async def admin_upload_calendar_preview(file: UploadFile = File(...), admin: User = Depends(require_admin)):
    """Admin calendar upload: PDF, Word, Excel, CSV, ICS or a photo/scan (printed or handwritten)."""
    from ..services.doc_reader import UnsupportedDocument
    from ..services.upload_pipeline import calendar_rows_from_upload

    data = await file.read()
    try:
        rows, _text, notes = await calendar_rows_from_upload(data, file.filename or "", True)
    except UnsupportedDocument as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    return {"rows": [r if "valid" in r else validate_calendar_row(r) for r in rows], "notes": notes}


@router.post("/section-timetable/upload-preview")
async def admin_section_timetable_preview(file: UploadFile = File(...), admin: User = Depends(require_admin)):
    """Read a section timetable from PDF, Word, Excel, CSV or a photo; the admin reviews, then adds slots one by one or in bulk."""
    from ..services.doc_reader import UnsupportedDocument
    from ..services.upload_pipeline import timetable_from_upload

    data = await file.read()
    try:
        return await timetable_from_upload(data, file.filename or "", True)
    except UnsupportedDocument as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.post("/calendar/publish")
def admin_publish_college_calendar(req: AdminCalPublishReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target_college = req.college_id or admin.college_id or 1
    enforce_college_scope(admin, target_college)
    saved = 0
    for item in req.events:
        v = validate_calendar_row(item.model_dump())
        if not v["valid"]:
            continue
        db.add(
            CalendarEvent(
                scope="college",
                college_id=target_college,
                scheme_id=item.scheme_id,
                semester=item.semester,
                title=v["title"],
                event_type=v["event_type"],
                start_date=v["start_date"],
                end_date=v["end_date"],
                subject_code=v["subject_code"],
                status="Published",
            )
        )
        saved += 1
    db.add(
        InAppNotice(
            college_id=target_college,
            title=f"College calendar updated ({saved} change(s))",
            message="Review the updated college calendar events; affected study days will replan automatically.",
            kind="calendar_update",
        )
    )
    db.commit()
    return {"published": saved}


@router.post("/section-timetable")
def admin_add_section_slot(req: SectionSlotReq, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target_college = req.college_id or admin.college_id or 1
    enforce_college_scope(admin, target_college)
    slot = TimetableSlot(
        scope="section",
        college_id=target_college,
        branch_id=req.branch_id,
        semester=req.semester,
        section=req.section,
        day_of_week=req.day_of_week,
        start_time=req.start_time,
        end_time=req.end_time,
        label=req.label,
        lab_batch=req.lab_batch,
        status="Published",
    )
    db.add(slot)
    db.commit()
    return {"id": slot.id}
