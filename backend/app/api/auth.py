"""Authentication, consent & AI opt-out, student profile, and account deletion (S1-S3, A8, AD1)."""
from __future__ import annotations

from datetime import datetime, timezone
import secrets
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.config import SUPPORTED_LANGUAGES
from ..core.database import get_db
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
    DailyRoutineProfile,
    Scheme,
    StudentProfile,
    StudyPreference,
    User,
)
from ..services.graph_matching import match_goal_by_text
from .deps import limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])

CONSENT_TEXT = (
    "Lakshya AI uses Google Gemini (free tier) to explain saved notes, create module quizzes, "
    "translate study material, extract calendar/JD skills, and answer Copilot questions. "
    "Only a pseudonym ID and study/skill data are sent to Gemini—never your name, email, CGPA, or backlogs. "
    "Free-tier content sent to Gemini may be processed by Google under AI Studio terms. "
    "You can switch AI off at any time; planning, MCQs, and keyword matching keep working offline."
)


class RegisterReq(BaseModel):
    email: str = Field(min_length=4, max_length=255)
    name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=6, max_length=128)
    consent_accepted: bool = True
    ai_enabled: bool = True
    college_id: Optional[int] = None
    scheme_id: Optional[int] = None
    branch_id: Optional[int] = None
    semester: int = 4


class LoginReq(BaseModel):
    email: str
    password: str


class ConsentReq(BaseModel):
    consent_accepted: bool
    ai_enabled: bool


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
    career_goal_text: Optional[str] = None
    target_package_lpa: Optional[float] = Field(default=None, ge=0, le=200)


def _user_payload(user: User, db: Session) -> dict:
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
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
            "target_package_lpa": prof.target_package_lpa,
            "ics_token": prof.ics_token,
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


@router.post("/register", status_code=status.HTTP_201_CREATED)
@limiter.limit("12/minute")
def register_student(request: Request, req: RegisterReq = Body(...), db: Session = Depends(get_db)):
    """Register a student account only (admin accounts come from seed script, PDF AD1)."""
    email = req.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email is already registered")

    default_college = db.query(College).filter(College.is_deleted == False).first()
    default_scheme = db.query(Scheme).filter(Scheme.is_deleted == False).first()
    default_branch = db.query(Branch).filter(Branch.is_deleted == False).first()

    college_id = req.college_id or (default_college.id if default_college else None)
    scheme_id = req.scheme_id or (default_scheme.id if default_scheme else None)
    branch_id = req.branch_id or (default_branch.id if default_branch else None)

    user = User(
        email=email,
        name=req.name.strip(),
        password_hash=hash_password(req.password),
        role="student",
        college_id=college_id,
        pseudonym_id=generate_pseudonym_id(email),
    )
    db.add(user)
    db.flush()

    profile = StudentProfile(
        user_id=user.id,
        consent_accepted=req.consent_accepted,
        consent_at=datetime.now(timezone.utc) if req.consent_accepted else None,
        ai_enabled=req.ai_enabled,
        college_id=college_id,
        scheme_id=scheme_id,
        branch_id=branch_id,
        semester=req.semester,
        ics_token=secrets.token_urlsafe(24),
    )
    db.add(profile)
    db.add(DailyRoutineProfile(user_id=user.id, profile_kind="college_day"))
    db.add(StudyPreference(user_id=user.id))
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
    token = create_access_token(user.id, user.role, user.college_id)
    return {"access_token": token, "token_type": "bearer", "user": _user_payload(user, db)}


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
    prof.ai_enabled = req.ai_enabled
    if req.consent_accepted:
        prof.consent_at = datetime.now(timezone.utc)
    db.commit()
    return {"consent_accepted": prof.consent_accepted, "ai_enabled": prof.ai_enabled, "consent_text": CONSENT_TEXT}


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

    for k, v in data.items():
        setattr(prof, k, v)
    if "college_id" in data and data["college_id"]:
        user.college_id = data["college_id"]
    db.commit()
    return _user_payload(user, db)


@router.delete("/account")
def delete_my_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Student 'delete my account and data' control (PDF A8)."""
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Only student accounts can self-delete")
    db.delete(user)
    db.commit()
    return {"deleted": True}
