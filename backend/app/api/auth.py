"""Authentication, consent, student profile, and account deletion (S1-S3, A8, AD1)."""

from datetime import datetime, timezone
import secrets
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core.config import SUPPORTED_LANGUAGES
from ..core.config import get_settings
from ..core.database import Base, get_db
from ..core.security import (
    create_access_token,
    generate_pseudonym_id,
    get_current_user,
    hash_password,
    verify_password,
)
from ..models import (
    Branch,
    CareerGoal,
    College,
    Scheme,
    StudentProfile,
    StudentRoster,
    StudyPreference,
    User,
)
from ..services.email_service import check_otp, issue_otp, mask_email
from ..services.graph_matching import match_goal_by_text
from .deps import limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])

CONSENT_TEXT = (
    "Lakshya AI uses Google Gemini (free tier) to explain saved notes, create module quizzes, "
    "translate study material, extract calendar/JD skills, and answer Copilot questions. "
    "Only a pseudonym ID and study/skill data are sent to Gemini—never your name, email, CGPA, or backlogs. "
    "Free-tier content sent to Gemini may be processed by Google under AI Studio terms. "
    "AI is built into the app; if it is briefly unavailable, planning, MCQs, and keyword matching keep working offline."
)


class StudentRegisterReq(BaseModel):
    roster_id: int
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)
    consent_accepted: bool = True
    ai_enabled: bool = True


class StudentOtpReq(BaseModel):
    roster_id: int


class StudentVerifyOtpReq(BaseModel):
    roster_id: int
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AdminVerifyOtpReq(BaseModel):
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AdminRegisterReq(BaseModel):
    name: str
    email: str
    phone: str
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


# The one admin allowed to register through the sign-up page.
ALLOWED_ADMIN = {
    "name": "Chaturthi",
    "email": "chaturthihvphotos@gmail.com",
    "phone": "8105406326",
}


class LoginReq(BaseModel):
    email: str
    password: str
    portal: Optional[str] = None  # "student" | "admin" - which login tab was used


class ForgotPasswordReq(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    portal: str = Field(pattern=r"^(student|admin)$")


class ForgotVerifyReq(ForgotPasswordReq):
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class ForgotResetReq(ForgotVerifyReq):
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class ConsentReq(BaseModel):
    consent_accepted: bool
    ai_enabled: bool


class AccountUpdateReq(BaseModel):
    """Basic details every user (student or admin) can edit. Email and USN are fixed: they identify the account."""
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=20)


class PasswordChangeReq(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class ProfileUpdateReq(BaseModel):
    scheme_id: Optional[int] = None
    college_id: Optional[int] = None
    branch_id: Optional[int] = None
    semester: Optional[int] = Field(default=None, ge=1, le=8)
    section: Optional[str] = None
    lab_batch: Optional[str] = None
    elective_subject_ids: Optional[list[int]] = None
    preferred_language: Optional[str] = None
    keep_tech_terms_english: Optional[bool] = None
    weekly_study_hours: Optional[float] = Field(default=None, ge=1, le=80)
    cgpa: Optional[float] = Field(default=None, ge=0, le=10)
    backlogs: Optional[int] = Field(default=None, ge=0, le=30)
    placement_mode: Optional[str] = None
    career_goal_id: Optional[int] = None
    career_goal_ids: Optional[list[int]] = None
    career_goal_text: Optional[str] = None
    target_package_lpa: Optional[float] = Field(default=None, ge=0, le=200)
    profile_completed: Optional[bool] = None


def _user_payload(user: User, db: Session) -> dict:
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "phone": user.phone,
        "usn": user.usn,
        "role": user.role,
        "college_id": user.college_id,
        "pseudonym_id": user.pseudonym_id,
        "profile": {
            "consent_accepted": prof.consent_accepted,
            "ai_enabled": prof.ai_enabled,
            "scheme_id": prof.scheme_id,
            "college_id": prof.college_id,
            "branch_id": prof.branch_id,
            "semester": prof.semester,
            "section": prof.section,
            "lab_batch": prof.lab_batch,
            "elective_subject_ids": prof.elective_subject_ids,
            "preferred_language": prof.preferred_language,
            "keep_tech_terms_english": prof.keep_tech_terms_english,
            "weekly_study_hours": prof.weekly_study_hours,
            "cgpa": prof.cgpa,
            "backlogs": prof.backlogs,
            "placement_mode": prof.placement_mode,
            "career_goal_id": prof.career_goal_id,
            "career_goal_ids": prof.career_goal_ids if prof.career_goal_ids else ([prof.career_goal_id] if prof.career_goal_id else []),
            "target_package_lpa": prof.target_package_lpa,
            "ics_token": prof.ics_token,
            "profile_completed": prof.profile_completed,
        }
        if prof
        else None,
    }


@router.get("/meta")
def public_meta(db: Session = Depends(get_db)):
    """Public registration metadata: colleges, schemes, branches, goals, languages, consent note."""
    colleges = db.query(College).filter(College.is_deleted == False, College.status == "Published").all()
    schemes = db.query(Scheme).filter(Scheme.is_deleted == False, Scheme.status == "Published").all()
    branches = db.query(Branch).filter(Branch.is_deleted == False, Branch.status == "Published").all()
    goals = db.query(CareerGoal).filter(CareerGoal.is_deleted == False, CareerGoal.status == "Published").all()
    return {
        "consent_text": CONSENT_TEXT,
        "languages": SUPPORTED_LANGUAGES,
        "colleges": [{"id": c.id, "name": c.name, "code": c.code, "university_type": c.university_type} for c in colleges],
        "schemes": [{"id": s.id, "name": s.name, "kind": s.kind, "college_id": s.college_id, "scheme_year": s.scheme_year} for s in schemes],
        "branches": [{"id": b.id, "scheme_id": b.scheme_id, "code": b.code, "name": b.name, "cycle": b.cycle} for b in branches],
        "goals": [{"id": g.id, "name": g.name, "description": g.description} for g in goals],
    }


@router.get("/roster/options")
def roster_options(db: Session = Depends(get_db)):
    """Semesters, branches, and counts available in the college student list."""
    rows = (
        db.query(
            StudentRoster.semester,
            StudentRoster.batch_year,
            StudentRoster.branch,
            func.count(StudentRoster.id),
        )
        .group_by(StudentRoster.semester, StudentRoster.batch_year, StudentRoster.branch)
        .all()
    )
    by_sem: dict[int, dict] = {}
    branch_totals: dict[str, int] = {}
    total_students = 0
    for sem, batch_year, br, cnt in rows:
        total_students += cnt
        branch_totals[br] = branch_totals.get(br, 0) + cnt
        entry = by_sem.setdefault(
            sem,
            {"semester": sem, "batch_year": batch_year, "total": 0, "branches": [], "branch_counts": {}},
        )
        entry["total"] += cnt
        if br not in entry["branches"]:
            entry["branches"].append(br)
        entry["branch_counts"][br] = entry["branch_counts"].get(br, 0) + cnt

    semesters_out = []
    for k in sorted(by_sem):
        item = by_sem[k]
        item["branches"] = sorted(item["branches"])
        semesters_out.append(item)

    return {
        "total_students": total_students,
        "all_branches": sorted(branch_totals.keys()),
        "branch_totals": dict(sorted(branch_totals.items())),
        "semesters": semesters_out,
    }


@router.get("/roster/search")
@limiter.limit("60/minute")
def roster_search(
    request: Request,
    semester: Optional[int] = Query(None),
    branch: Optional[str] = Query(None),
    q: str = Query("", max_length=80),
    limit: int = Query(500, ge=1, le=2000),
    db: Session = Depends(get_db),
):
    """Search students across semester/branch (or all) by USN, name, or email. Contact details come only after one is picked."""
    query = db.query(StudentRoster)
    if semester is not None:
        query = query.filter(StudentRoster.semester == semester)
    if branch and branch.strip().upper() != "ALL":
        query = query.filter(StudentRoster.branch == branch.strip().upper())
    q = q.strip()
    if q:
        like = f"%{q}%"
        query = query.filter(
            (StudentRoster.usn.ilike(like))
            | (StudentRoster.name.ilike(like))
            | (StudentRoster.email.ilike(like))
        )
    rows = query.order_by(StudentRoster.semester, StudentRoster.branch, StudentRoster.usn, StudentRoster.name).limit(limit).all()
    return [
        {
            "id": r.id,
            "usn": r.usn,
            "name": r.name,
            "branch": r.branch,
            "semester": r.semester,
            "batch_year": r.batch_year,
            "registered": r.registered_user_id is not None,
        }
        for r in rows
    ]


@router.get("/roster/{roster_id}")
@limiter.limit("60/minute")
def roster_detail(request: Request, roster_id: int, db: Session = Depends(get_db)):
    r = db.get(StudentRoster, roster_id)
    if not r:
        raise HTTPException(status_code=404, detail="Student not found in the college list")
    return {
        "id": r.id, "usn": r.usn, "name": r.name, "phone": r.phone, "email": r.email,
        "semester": r.semester, "branch": r.branch, "registered": r.registered_user_id is not None,
    }


@router.post("/student/send-otp")
@limiter.limit("6/minute")
def student_send_otp(request: Request, req: StudentOtpReq = Body(...), db: Session = Depends(get_db)):
    """Email a 6-digit verification code to the address on the college list for this student."""
    r = db.get(StudentRoster, req.roster_id)
    if not r:
        raise HTTPException(status_code=404, detail="Student not found in the college list")
    if r.registered_user_id is not None or db.query(User).filter(User.email == r.email).first():
        raise HTTPException(status_code=400, detail="This student is already registered. Please sign in.")
    mins = issue_otp(db, r.email, r.name, "student_register")
    return {"sent": True, "email_hint": mask_email(r.email), "expires_in_minutes": mins}


@router.post("/student/verify-otp")
@limiter.limit("12/minute")
def student_verify_otp(request: Request, req: StudentVerifyOtpReq = Body(...), db: Session = Depends(get_db)):
    """Check the code before the student sets a password. It is consumed only on registration."""
    r = db.get(StudentRoster, req.roster_id)
    if not r:
        raise HTTPException(status_code=404, detail="Student not found in the college list")
    check_otp(db, r.email, "student_register", req.otp)
    return {"verified": True}


@router.post("/student/register", status_code=status.HTTP_201_CREATED)
@limiter.limit("12/minute")
def register_student(request: Request, req: StudentRegisterReq = Body(...), db: Session = Depends(get_db)):
    """Student registers by picking their own row from the college list; name/phone/email come from it."""
    if req.password != req.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    r = db.get(StudentRoster, req.roster_id)
    if not r:
        raise HTTPException(status_code=404, detail="Student not found in the college list")
    if r.registered_user_id is not None or db.query(User).filter(User.email == r.email).first():
        raise HTTPException(status_code=400, detail="This student is already registered. Please sign in.")
    otp_row = check_otp(db, r.email, "student_register", req.otp)

    default_college = db.query(College).filter(College.is_deleted == False).first()
    college_id = default_college.id if default_college else None
    branch = db.query(Branch).filter(Branch.code == r.branch, Branch.is_deleted == False).first()
    if not branch:
        scheme = db.query(Scheme).filter(Scheme.kind == "VTU", Scheme.is_deleted == False).first() or \
            db.query(Scheme).filter(Scheme.is_deleted == False).first()
        if scheme:
            branch = Branch(scheme_id=scheme.id, code=r.branch, name=r.branch)
            db.add(branch)
            db.flush()
    if not branch:
        branch = db.query(Branch).filter(Branch.is_deleted == False).first()
    scheme_id = branch.scheme_id if branch else None

    user = User(
        email=r.email,
        name=r.name,
        phone=r.phone,
        usn=r.usn if r.usn != "(NOT GIVEN)" else None,
        password_hash=hash_password(req.password),
        role="student",
        college_id=college_id,
        pseudonym_id=generate_pseudonym_id(r.email),
    )
    db.add(user)
    db.flush()
    r.registered_user_id = user.id
    otp_row.consumed = True

    db.add(StudentProfile(
        user_id=user.id,
        consent_accepted=req.consent_accepted,
        consent_at=datetime.now(timezone.utc) if req.consent_accepted else None,
        ai_enabled=True,
        college_id=college_id,
        scheme_id=scheme_id,
        branch_id=branch.id if branch else None,
        semester=r.semester,
        ics_token=secrets.token_urlsafe(24),
    ))
    db.add(StudyPreference(user_id=user.id))
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.role, user.college_id)
    return {"access_token": token, "token_type": "bearer", "user": _user_payload(user, db)}


@router.get("/admin/prefill")
def admin_prefill(db: Session = Depends(get_db)):
    """Details shown on the admin register page, and whether that admin already has an account."""
    exists = db.query(User).filter(User.email == ALLOWED_ADMIN["email"]).first() is not None
    return {**ALLOWED_ADMIN, "registered": exists}


@router.post("/admin/send-otp")
@limiter.limit("6/minute")
def admin_send_otp(request: Request, db: Session = Depends(get_db)):
    """Email a verification code to the approved admin's address."""
    if db.query(User).filter(User.email == ALLOWED_ADMIN["email"]).first():
        raise HTTPException(status_code=400, detail="Admin is already registered. Please sign in.")
    mins = issue_otp(db, ALLOWED_ADMIN["email"], ALLOWED_ADMIN["name"], "admin_register")
    return {"sent": True, "email_hint": mask_email(ALLOWED_ADMIN["email"]), "expires_in_minutes": mins}


@router.post("/admin/verify-otp")
@limiter.limit("12/minute")
def admin_verify_otp(request: Request, req: AdminVerifyOtpReq = Body(...), db: Session = Depends(get_db)):
    """Check the admin's code before she sets a password. It is consumed only on registration."""
    check_otp(db, ALLOWED_ADMIN["email"], "admin_register", req.otp)
    return {"verified": True}


@router.post("/admin/register", status_code=status.HTTP_201_CREATED)
@limiter.limit("6/minute")
def register_admin(request: Request, req: AdminRegisterReq = Body(...), db: Session = Depends(get_db)):
    """Only the pre-approved admin (Chaturthi) can register; she chooses the password."""
    if (
        req.email.strip().lower() != ALLOWED_ADMIN["email"]
        or req.name.strip().lower() != ALLOWED_ADMIN["name"].lower()
        or "".join(ch for ch in req.phone if ch.isdigit())[-10:] != ALLOWED_ADMIN["phone"]
    ):
        raise HTTPException(status_code=403, detail="Admin registration is only open to the approved admin.")
    if req.password != req.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    if db.query(User).filter(User.email == ALLOWED_ADMIN["email"]).first():
        raise HTTPException(status_code=400, detail="Admin is already registered. Please sign in.")
    otp_row = check_otp(db, ALLOWED_ADMIN["email"], "admin_register", req.otp)

    default_college = db.query(College).filter(College.is_deleted == False).first()
    otp_row.consumed = True
    user = User(
        email=ALLOWED_ADMIN["email"],
        name=ALLOWED_ADMIN["name"],
        phone=ALLOWED_ADMIN["phone"],
        password_hash=hash_password(req.password),
        role="college_admin",
        college_id=default_college.id if default_college else None,
        pseudonym_id=generate_pseudonym_id(ALLOWED_ADMIN["email"]),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.role, user.college_id)
    return {"access_token": token, "token_type": "bearer", "user": _user_payload(user, db)}


@router.post("/login")
@limiter.limit("20/minute")
def login(request: Request, req: LoginReq = Body(...), db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been removed by the admin.")
    is_admin = user.role in ("college_admin", "super_admin")
    if req.portal == "admin" and not is_admin:
        raise HTTPException(status_code=403, detail="This is a student account. Use the Student login.")
    if req.portal == "student" and is_admin:
        raise HTTPException(status_code=403, detail="This is an admin account. Use the Admin login.")
    token = create_access_token(user.id, user.role, user.college_id)
    return {"access_token": token, "token_type": "bearer", "user": _user_payload(user, db)}


def _reset_account(db: Session, req: ForgotPasswordReq) -> Optional[User]:
    """The active account with this email on this login tab (student or admin), if any."""
    user = db.query(User).filter(User.email == req.email.strip().lower()).first()
    if not user or not user.is_active:
        return None
    is_admin = user.role in ("college_admin", "super_admin")
    return user if is_admin == (req.portal == "admin") else None


@router.post("/password/send-otp")
@limiter.limit("6/minute")
def password_send_otp(request: Request, req: ForgotPasswordReq = Body(...), db: Session = Depends(get_db)):
    """Forgot password: email a code through Brevo. The answer is the same whether or not the account exists."""
    user = _reset_account(db, req)
    if user:
        try:
            issue_otp(db, user.email, user.name, "password_reset")
        except HTTPException as exc:
            if exc.status_code != 429:  # a code was sent moments ago: saying so would reveal the account exists
                raise
    return {"sent": True, "email_hint": mask_email(req.email.strip().lower()), "expires_in_minutes": get_settings().otp_expiry_minutes}


def _reset_code(db: Session, req: ForgotVerifyReq):
    user = _reset_account(db, req)
    if not user:
        raise HTTPException(status_code=400, detail="Incorrect or expired code.")
    return user, check_otp(db, user.email, "password_reset", req.otp)


@router.post("/password/verify-otp")
@limiter.limit("12/minute")
def password_verify_otp(request: Request, req: ForgotVerifyReq = Body(...), db: Session = Depends(get_db)):
    _reset_code(db, req)
    return {"verified": True}


@router.post("/password/reset")
@limiter.limit("6/minute")
def password_reset(request: Request, req: ForgotResetReq = Body(...), db: Session = Depends(get_db)):
    """Set a new password with the emailed code. The code works once."""
    if req.new_password != req.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    user, otp_row = _reset_code(db, req)
    user.password_hash = hash_password(req.new_password)
    otp_row.consumed = True
    db.commit()
    return {"changed": True}


@router.post("/logout")
def logout():
    return {"logged_out": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_payload(user, db)


@router.put("/consent")
def update_consent(req: ConsentReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Profile not found")
    prof.consent_accepted = req.consent_accepted
    prof.ai_enabled = True  # AI cannot be switched off
    if req.consent_accepted:
        prof.consent_at = datetime.now(timezone.utc)
    db.commit()
    return {"consent_accepted": prof.consent_accepted, "ai_enabled": prof.ai_enabled, "consent_text": CONSENT_TEXT}


@router.put("/account")
def update_account(req: AccountUpdateReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Edit name and phone (students and admins). The college list entry is kept in step for students."""
    data = req.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        name = " ".join(data["name"].split())
        if len(name) < 2:
            raise HTTPException(status_code=400, detail="Name is too short")
        user.name = name
    if "phone" in data and data["phone"] is not None:
        digits = "".join(ch for ch in data["phone"] if ch.isdigit())
        if digits and not (10 <= len(digits) <= 13):
            raise HTTPException(status_code=400, detail="Enter a valid phone number (10 digits)")
        user.phone = digits[-10:] if digits else None
    if user.role == "student":
        row = db.query(StudentRoster).filter(StudentRoster.registered_user_id == user.id).first()
        if row:
            row.name = user.name
            if user.phone:
                row.phone = user.phone
    db.commit()
    return _user_payload(user, db)


@router.put("/password")
@limiter.limit("10/minute")
def change_password(request: Request, req: PasswordChangeReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(req.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if req.new_password != req.confirm_password:
        raise HTTPException(status_code=400, detail="New passwords do not match")
    if req.new_password == req.current_password:
        raise HTTPException(status_code=400, detail="New password must be different from the current one")
    user.password_hash = hash_password(req.new_password)
    db.commit()
    return {"changed": True}


@router.put("/profile")
def update_profile(req: ProfileUpdateReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Profile not found")

    data = req.model_dump(exclude_unset=True)
    goal_text = data.pop("career_goal_text", None)
    if goal_text and not data.get("career_goal_id"):
        goals = [
            {"id": g.id, "name": g.name}
            for g in db.query(CareerGoal).filter(CareerGoal.is_deleted == False, CareerGoal.status == "Published").all()
        ]
        matched = match_goal_by_text(goal_text, goals)
        if matched:
            data["career_goal_id"] = matched["id"]

    if "career_goal_ids" in data and data["career_goal_ids"] is not None:
        cleaned_ids = []
        for gid in data["career_goal_ids"]:
            if int(gid) not in cleaned_ids:
                cleaned_ids.append(int(gid))
        data["career_goal_ids"] = cleaned_ids
        if "career_goal_id" not in data:
            data["career_goal_id"] = cleaned_ids[0] if cleaned_ids else None
    elif "career_goal_id" in data:
        gid = data["career_goal_id"]
        cur_ids = list(prof.career_goal_ids or [])
        if gid and gid not in cur_ids:
            data["career_goal_ids"] = [gid, *cur_ids]
        elif not gid:
            data["career_goal_ids"] = []

    for k, v in data.items():
        setattr(prof, k, v)
    if "college_id" in data and data["college_id"]:
        user.college_id = data["college_id"]
    db.commit()
    return _user_payload(user, db)


@router.delete("/account")
def delete_my_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Student 'delete my account and data' control (PDF A8).

    Removes the login, profile and all study data. The admin-added college-list entry (name, USN, phone,
    email) is kept and freed, so the student can register again later with a new password."""
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Only student accounts can self-delete")
    db.query(StudentRoster).filter(StudentRoster.registered_user_id == user.id).update({"registered_user_id": None})
    uid = user.id
    # Remove every row that belongs to this student (profile, plans, progress...). Done explicitly so nothing is
    # left behind even on databases that do not enforce ON DELETE CASCADE (SQLite), which would otherwise clash
    # with the next account that gets the same id.
    for table in reversed(Base.metadata.sorted_tables):
        if "user_id" in table.c and table.name != "users":
            db.execute(table.delete().where(table.c.user_id == uid))
    db.delete(user)
    db.commit()
    return {"deleted": True}