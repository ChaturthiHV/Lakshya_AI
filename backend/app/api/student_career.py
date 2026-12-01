"""Student Career features (K1-K22): Skills, Diagnostic quiz, Prerequisite graph, Drives, Campus Fit, Off-campus, Paste JD, Courses, Projects."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.config import SKILL_LEVELS
from ..core.database import get_db
from ..core.security import get_current_user
from ..models import (
    CareerGoal,
    Course,
    DiagnosticQuestion,
    Drive,
    GoalSkillReq,
    Module,
    OffCampusOpening,
    Project,
    Skill,
    SkillPrerequisite,
    StudentDriveRegistration,
    StudentProfile,
    StudentReport,
    StudentSavedJD,
    StudentSkillState,
    StudentSubjectState,
    SubjectSkillMap,
    TaskItem,
    User,
)
from ..services.ai_service import (
    AI_LABEL,
    AI_PROJECT_LABEL,
    extract_jd_skills_with_ai,
    generate_skill_diagnostic_questions,
    grade_short_answer,
)
from ..services.graph_matching import (
    KNOWN_LEVEL_THRESHOLD,
    build_learning_roadmap,
    compute_prerequisite_state,
    compute_role_gap,
    extract_skills_with_rapidfuzz,
)
from ..services.scheduler import days_until, today_ist
from .deps import limiter

router = APIRouter(prefix="/api/student/career", tags=["student-career"])


def _get_profile(db: Session, user: User) -> StudentProfile:
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Profile not found")
    return prof


def _student_effective_levels(db: Session, user_id: int) -> tuple[dict[int, int], dict[int, StudentSkillState]]:
    """Verified level always overrides claimed level (PDF K5)."""
    states = {
        s.skill_id: s
        for s in db.query(StudentSkillState).filter(StudentSkillState.user_id == user_id).all()
    }
    effective = {
        sid: (st.verified_level if st.verified_level is not None else st.claimed_level)
        for sid, st in states.items()
    }
    return effective, states


def _prereq_edges(db: Session) -> list[tuple[int, int]]:
    rows = db.query(SkillPrerequisite).filter(SkillPrerequisite.is_deleted == False, SkillPrerequisite.status == "Published").all()
    return [(r.prerequisite_skill_id, r.skill_id) for r in rows]


def tier_for_level(level: Optional[int]) -> str:
    if not level or level <= 0:
        return "Not started"
    if level == 1:
        return "Beginner"
    if level <= 3:
        return "Intermediate"
    return "Advanced"


def _selected_goal_ids(prof: StudentProfile) -> list[int]:
    ids = [int(g) for g in (prof.career_goal_ids or []) if g]
    if not ids and prof.career_goal_id:
        ids = [int(prof.career_goal_id)]
    return ids


class ClaimSkillsReq(BaseModel):
    claims: dict[int, int]  # skill_id -> claimed_level (0..5)


class KnownSkillsReq(BaseModel):
    skill_ids: list[int]


class SuggestSkillReq(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    category: str = Field(default="Technical", max_length=80)


class SuggestGoalReq(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    description: str = Field(default="", max_length=500)
    skill_ids: list[int] = []


class DiagnosticSubmitReq(BaseModel):
    skill_id: int
    answers: dict[int, str]  # question_id -> answer


class PasteJDReq(BaseModel):
    title: str = "Custom JD"
    jd_text: str = Field(min_length=10)


class CoursePlanReq(BaseModel):
    course_id: int
    weeks: int = Field(default=3, ge=1, le=12)


class ProjectCheckReq(BaseModel):
    project_id: int
    answers: list[str]


class MockAnswerReq(BaseModel):
    prompt: str
    skills: list[str]
    answer: str


@router.get("/skills")
def get_skills_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K2, K5, K6, K7, X4: Skills claimed vs verified, skill bridge suggestions, goal gap, prerequisite graph."""
    prof = _get_profile(db, user)
    skills = db.query(Skill).filter(Skill.is_deleted == False, Skill.status == "Published").all()
    skills_by_id = {s.id: {"id": s.id, "name": s.name, "category": s.category} for s in skills}
    effective, states = _student_effective_levels(db, user.id)
    edges = _prereq_edges(db)

    # Subject-to-skill suggestions from studied subjects (X4)
    studied = db.query(StudentSubjectState).filter(StudentSubjectState.user_id == user.id).all()
    studied_sub_ids = [s.subject_id for s in studied if s.completed_module_ids]
    bridge_suggestions: dict[int, int] = {}
    if studied_sub_ids:
        maps = db.query(SubjectSkillMap).filter(
            SubjectSkillMap.subject_id.in_(studied_sub_ids), SubjectSkillMap.is_deleted == False
        ).all()
        for m in maps:
            bridge_suggestions[m.skill_id] = max(bridge_suggestions.get(m.skill_id, 0), m.suggested_level)

    skill_rows = []
    for s in skills:
        st = states.get(s.id)
        claimed = st.claimed_level if st else 0
        verified = st.verified_level if st else None
        eff = verified if verified is not None else claimed
        skill_rows.append({
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "is_known": eff > 0 or claimed > 0,
            "claimed_level": claimed,
            "claimed_label": SKILL_LEVELS[claimed - 1] if claimed > 0 else "Not started",
            "verified_level": verified,
            "verified_label": SKILL_LEVELS[verified - 1] if verified else "Not tested",
            "verified_tier": tier_for_level(verified) if verified else "Not tested",
            "effective_level": eff,
            "effective_tier": tier_for_level(eff),
            "suggested_from_subjects": bridge_suggestions.get(s.id),
            "comparison_note": (
                f"You said {SKILL_LEVELS[claimed - 1]}, quiz says {tier_for_level(verified)} ({SKILL_LEVELS[verified - 1]})"
                if verified and claimed > 0 and verified != claimed
                else None
            ),
        })

    # Multiple career goals gap breakdown (K6)
    selected_goal_ids = _selected_goal_ids(prof)
    goal_gaps = []
    for gid in selected_goal_ids:
        goal = db.get(CareerGoal, gid)
        if not goal or goal.is_deleted:
            continue
        reqs = db.query(GoalSkillReq).filter(GoalSkillReq.goal_id == gid, GoalSkillReq.is_deleted == False).all()
        required_skills = []
        known_skills = []
        missing_skills = []
        for r in reqs:
            sk = skills_by_id.get(r.skill_id)
            if not sk:
                continue
            cur = effective.get(r.skill_id, 0)
            st_obj = states.get(r.skill_id)
            is_known = cur > 0 or (st_obj is not None and st_obj.claimed_level > 0)
            is_missing = not is_known
            cur_tier = tier_for_level(cur) if cur > 0 else ("Beginner" if is_known else "New")
            item = {
                "skill_id": r.skill_id,
                "skill_name": sk["name"],
                "category": sk["category"],
                "current_level": cur,
                "current_tier": cur_tier,
                "verified_level": st_obj.verified_level if st_obj else None,
                "is_known": is_known,
                "is_missing": is_missing,
            }
            required_skills.append(item)
            if is_missing:
                missing_skills.append(item)
            else:
                known_skills.append(item)
        total_req = len(required_skills)
        goal_gaps.append({
            "goal_id": gid,
            "goal_name": goal.name,
            "description": goal.description,
            "total_required": total_req,
            "ready_count": len(known_skills),
            "missing_count": len(missing_skills),
            "readiness_pct": round((len(known_skills) / total_req) * 100) if total_req else 100,
            "required_skills": required_skills,
            "skills_i_know": known_skills,
            "skills_to_learn": missing_skills,
            "known_skills": known_skills,
            "missing_skills": missing_skills,
            "gaps": missing_skills,
        })

    goal_gap = goal_gaps[0] if goal_gaps else None

    # Focused prerequisite graph + staged learning roadmap with topics to study
    goal_skill_ids = [
        rk["skill_id"]
        for gg in goal_gaps
        for rk in gg["required_skills"]
    ]
    known_skill_ids = [s["id"] for s in skill_rows if s["is_known"]]
    hours_by_skill = {s.id: s.estimated_hours_per_level for s in skills}

    extra_topics_by_skill: dict[int, list[str]] = {}
    sub_maps = db.query(SubjectSkillMap).filter(SubjectSkillMap.is_deleted == False).all()
    if sub_maps:
        mods_by_sub: dict[int, list[str]] = {}
        for m in db.query(Module).filter(Module.is_deleted == False).all():
            for tp in (m.topics or []):
                mods_by_sub.setdefault(m.subject_id, []).append(str(tp))
        for mp in sub_maps:
            if mp.subject_id in mods_by_sub:
                extra_topics_by_skill.setdefault(mp.skill_id, []).extend(mods_by_sub[mp.subject_id])

    roadmap = build_learning_roadmap(
        skills=list(skills_by_id.values()),
        edges=edges,
        levels=effective,
        goal_skill_ids=goal_skill_ids,
        known_skill_ids=known_skill_ids,
        hours_by_skill=hours_by_skill,
        extra_topics_by_skill=extra_topics_by_skill,
    )

    pending_skills = [
        {"id": s.id, "name": s.name, "category": s.category, "status": s.status}
        for s in db.query(Skill).filter(Skill.is_deleted == False, Skill.status == "Draft").all()
    ]
    pending_goals = [
        {"id": g.id, "name": g.name, "description": g.description, "status": g.status}
        for g in db.query(CareerGoal).filter(CareerGoal.is_deleted == False, CareerGoal.status == "Draft").all()
    ]

    return {
        "levels": SKILL_LEVELS,
        "selected_goal_ids": selected_goal_ids,
        "skills": skill_rows,
        "goal_gap": goal_gap,
        "goal_gaps": goal_gaps,
        "pending_requests": {"skills": pending_skills, "goals": pending_goals},
        "prerequisite_graph": {"nodes": roadmap["nodes"], "edges": roadmap["edges"], "learning_order": roadmap["learning_order"]},
        "learning_roadmap": roadmap,
    }


@router.post("/skills/suggest")
def suggest_skill(req: SuggestSkillReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Student proposes a new skill; stays Draft until Admin accepts it for all students."""
    clean = " ".join(req.name.strip().split())
    if len(clean) < 2:
        raise HTTPException(status_code=400, detail="Skill name must be at least 2 characters")
    existing = db.query(Skill).filter(Skill.name.ilike(clean), Skill.is_deleted == False).first()
    if existing:
        if existing.status == "Published":
            st = db.query(StudentSkillState).filter(
                StudentSkillState.user_id == user.id, StudentSkillState.skill_id == existing.id
            ).first()
            if not st:
                db.add(StudentSkillState(user_id=user.id, skill_id=existing.id, claimed_level=1))
                db.commit()
            return {"status": "already_published", "message": f"'{existing.name}' already exists and was added to your skills.", "skill": {"id": existing.id, "name": existing.name, "category": existing.category}}
        return {"status": "pending_approval", "message": f"'{existing.name}' is already waiting for admin approval.", "skill": {"id": existing.id, "name": existing.name, "category": existing.category}}

    sk = Skill(name=clean, category=(req.category or "Technical").strip(), status="Draft")
    db.add(sk)
    db.flush()
    db.add(
        StudentReport(
            user_id=user.id,
            target_type="skill_request",
            target_id=sk.id,
            summary=f"New skill request: {sk.name} ({sk.category})",
            details="Proposed by student; awaiting admin approval.",
            status="open",
        )
    )
    db.commit()
    db.refresh(sk)
    return {
        "status": "pending_approval",
        "message": f"'{sk.name}' sent to admin for approval. Once accepted, all students can see it.",
        "skill": {"id": sk.id, "name": sk.name, "category": sk.category, "status": sk.status},
    }


@router.post("/goals/suggest")
def suggest_goal(req: SuggestGoalReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Student proposes a new career goal with optional skills; stays Draft until Admin accepts it."""
    clean = " ".join(req.name.strip().split())
    if len(clean) < 2:
        raise HTTPException(status_code=400, detail="Career goal name must be at least 2 characters")
    existing = db.query(CareerGoal).filter(CareerGoal.name.ilike(clean), CareerGoal.is_deleted == False).first()
    if existing:
        if existing.status == "Published":
            return {"status": "already_published", "message": f"'{existing.name}' already exists.", "goal": {"id": existing.id, "name": existing.name}}
        return {"status": "pending_approval", "message": f"'{existing.name}' is already waiting for admin approval.", "goal": {"id": existing.id, "name": existing.name}}

    g = CareerGoal(name=clean, description=req.description.strip(), status="Draft")
    db.add(g)
    db.flush()
    for sid in set(int(x) for x in (req.skill_ids or [])):
        if db.get(Skill, sid):
            db.add(GoalSkillReq(goal_id=g.id, skill_id=sid, required_level=2, status="Draft"))
    db.add(
        StudentReport(
            user_id=user.id,
            target_type="goal_request",
            target_id=g.id,
            summary=f"New career goal request: {g.name}",
            details=req.description.strip() or "Proposed by student; awaiting admin approval.",
            status="open",
        )
    )
    db.commit()
    db.refresh(g)
    return {
        "status": "pending_approval",
        "message": f"'{g.name}' sent to admin for approval. Once accepted, all students can see it.",
        "goal": {"id": g.id, "name": g.name, "description": g.description, "status": g.status},
    }


@router.put("/skills/known")
def save_known_skills(req: KnownSkillsReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Select multiple skills the student knows (defaults to Beginner until quiz verifies Beginner/Intermediate/Advanced)."""
    selected = {int(sid) for sid in req.skill_ids}
    existing = {
        st.skill_id: st
        for st in db.query(StudentSkillState).filter(StudentSkillState.user_id == user.id).all()
    }
    for sid in selected:
        st = existing.get(sid)
        if not st:
            db.add(StudentSkillState(user_id=user.id, skill_id=sid, claimed_level=1))
        elif st.claimed_level <= 0:
            st.claimed_level = 1
    for sid, st in existing.items():
        if sid not in selected:
            st.claimed_level = 0
            if st.verified_level is None:
                db.delete(st)
    db.commit()
    return {"saved": True, "selected_count": len(selected)}


@router.put("/skills/claims")
def save_skill_claims(req: ClaimSkillsReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for sid, lvl in req.claims.items():
        st = db.query(StudentSkillState).filter(
            StudentSkillState.user_id == user.id, StudentSkillState.skill_id == int(sid)
        ).first()
        clamped = max(0, min(5, int(lvl)))
        if not st:
            st = StudentSkillState(user_id=user.id, skill_id=int(sid), claimed_level=clamped)
            db.add(st)
        else:
            st.claimed_level = clamped
    db.commit()
    return {"saved": True}


@router.get("/diagnostic/{skill_id}")
async def get_diagnostic_quiz(
    skill_id: int,
    refresh: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """K3: Approved diagnostic questions for a skill; generates AI questions when requested or missing."""
    sk = db.get(Skill, skill_id)
    if not sk:
        raise HTTPException(status_code=404, detail="Skill not found")
    prof = _get_profile(db, user)
    qs = db.query(DiagnosticQuestion).filter(
        DiagnosticQuestion.skill_id == skill_id,
        DiagnosticQuestion.is_deleted == False,
        DiagnosticQuestion.status == "Published",
    ).order_by(DiagnosticQuestion.level).all()

    has_old_boilerplate = any("primary first step when starting to use" in (q.prompt or "") for q in qs)
    source = "Saved Skill Questions"
    if not qs or refresh or has_old_boilerplate:
        if refresh or has_old_boilerplate:
            for old_q in qs:
                old_q.is_deleted = True
            db.flush()
        generated, source = await generate_skill_diagnostic_questions(prof.ai_enabled, sk.name, sk.category)
        for item in generated:
            db.add(
                DiagnosticQuestion(
                    skill_id=skill_id,
                    level=item["level"],
                    q_type=item["q_type"],
                    prompt=item["prompt"],
                    options=item["options"],
                    correct_answer=item["correct_answer"],
                    explanation=item.get("explanation", ""),
                    status="Published",
                )
            )
        db.commit()
        qs = db.query(DiagnosticQuestion).filter(
            DiagnosticQuestion.skill_id == skill_id,
            DiagnosticQuestion.is_deleted == False,
            DiagnosticQuestion.status == "Published",
        ).order_by(DiagnosticQuestion.level).all()
    return {
        "skill_id": skill_id,
        "skill_name": sk.name,
        "source": source,
        "questions": [
            {"id": q.id, "level": q.level, "tier": tier_for_level(q.level), "q_type": q.q_type, "prompt": q.prompt, "options": q.options}
            for q in qs
        ],
    }


@router.post("/diagnostic/submit")
async def submit_diagnostic_quiz(req: DiagnosticSubmitReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K4 & K5: Code grades MCQs, AI grades short answers; verified Beginner/Intermediate/Advanced overrides claim."""
    prof = _get_profile(db, user)
    qs = db.query(DiagnosticQuestion).filter(
        DiagnosticQuestion.skill_id == req.skill_id,
        DiagnosticQuestion.is_deleted == False,
        DiagnosticQuestion.status == "Published",
    ).all()
    if not qs:
        raise HTTPException(status_code=404, detail="No published questions for this skill")

    correct = 0
    highest_passed_lvl = 1
    feedback_list = []
    for q in qs:
        ans = req.answers.get(q.id, "") or req.answers.get(str(q.id), "")
        if q.q_type == "mcq":
            ok = ans.strip().lower() == q.correct_answer.strip().lower()
            fb = "Correct" if ok else (q.explanation or f"Correct answer: {q.correct_answer}")
        else:
            res = await grade_short_answer(prof.ai_enabled, q.prompt, q.correct_answer, ans, max_marks=5)
            ok = res["passed"]
            fb = res["feedback"]
        if ok:
            correct += 1
            highest_passed_lvl = max(highest_passed_lvl, q.level)
        feedback_list.append({"question_id": q.id, "correct": ok, "feedback": fb})

    ratio = correct / len(qs)
    if ratio < 0.4:
        verified_lvl = 1
    elif ratio < 0.8:
        verified_lvl = max(2, min(3, highest_passed_lvl))
    else:
        verified_lvl = min(5, max(4, highest_passed_lvl + (1 if ratio >= 0.95 else 0)))

    st = db.query(StudentSkillState).filter(
        StudentSkillState.user_id == user.id, StudentSkillState.skill_id == req.skill_id
    ).first()
    if not st:
        st = StudentSkillState(user_id=user.id, skill_id=req.skill_id, claimed_level=1)
        db.add(st)
    st.verified_level = verified_lvl
    st.last_tested_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "skill_id": req.skill_id,
        "correct": correct,
        "total": len(qs),
        "verified_level": verified_lvl,
        "verified_label": SKILL_LEVELS[verified_lvl - 1],
        "verified_tier": tier_for_level(verified_lvl),
        "feedback": feedback_list,
    }


@router.get("/drives")
def list_on_campus_drives(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K10-K12: On-campus drives, role-based gap, eligibility, and Campus Fit summary."""
    prof = _get_profile(db, user)
    skills = db.query(Skill).filter(Skill.is_deleted == False).all()
    skills_by_id = {s.id: {"id": s.id, "name": s.name} for s in skills}
    effective, _ = _student_effective_levels(db, user.id)
    edges = _prereq_edges(db)

    q = db.query(Drive).filter(Drive.is_deleted == False, Drive.status == "Published")
    if prof.college_id:
        q = q.filter(Drive.college_id == prof.college_id)
    drives = q.all()
    regs = {r.drive_id for r in db.query(StudentDriveRegistration).filter(StudentDriveRegistration.user_id == user.id).all()}

    drive_cards = []
    goal_match_count = 0
    pkg_match_count = 0
    eligible_count = 0

    for d in drives:
        gap = compute_role_gap(d.skill_ids or [], skills_by_id, effective, edges)
        d_left = days_until(d.drive_date)

        eligible = True
        reasons = []
        if d.min_cgpa is not None:
            if prof.cgpa is None:
                eligible = False
                reasons.append(f"Needs CGPA >= {d.min_cgpa} (add CGPA in profile)")
            elif prof.cgpa < d.min_cgpa:
                eligible = False
                reasons.append(f"CGPA {prof.cgpa} below {d.min_cgpa}")
        if d.max_backlogs is not None and prof.backlogs is not None and prof.backlogs > d.max_backlogs:
            eligible = False
            reasons.append(f"Max {d.max_backlogs} backlogs allowed")

        if d.goal_id and d.goal_id in _selected_goal_ids(prof):
            goal_match_count += 1
        if prof.target_package_lpa and d.package_lpa and d.package_lpa >= prof.target_package_lpa:
            pkg_match_count += 1
        if eligible:
            eligible_count += 1

        drive_cards.append({
            "id": d.id,
            "company_name": d.company_name,
            "role": d.role,
            "goal_id": d.goal_id,
            "jd_text": d.jd_text,
            "drive_date": d.drive_date,
            "days_left": d_left,
            "package_display": f"₹{d.package_lpa} LPA" if d.package_lpa else "Not listed",
            "package_lpa": d.package_lpa,
            "rounds": d.rounds or [],
            "registration_link": d.registration_link,
            "eligible": eligible,
            "eligibility_note": "; ".join(reasons) if reasons else "Eligible",
            "registered": d.id in regs,
            "gap": gap,
        })

    summary_text = (
        f"{goal_match_count} of {len(drives)} drives match your goal, "
        f"{pkg_match_count} meet your target package, and you are eligible for {eligible_count}."
    )

    return {
        "campus_fit": {
            "total_drives": len(drives),
            "goal_matches": goal_match_count,
            "package_matches": pkg_match_count,
            "eligible_count": eligible_count,
            "summary": summary_text,
            "label": AI_LABEL,
        },
        "drives": drive_cards,
    }


@router.post("/drives/{drive_id}/register")
def toggle_drive_registration(drive_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    drive = db.get(Drive, drive_id)
    if not drive or drive.is_deleted:
        raise HTTPException(status_code=404, detail="Drive not found")
    existing = db.query(StudentDriveRegistration).filter(
        StudentDriveRegistration.user_id == user.id, StudentDriveRegistration.drive_id == drive_id
    ).first()
    if existing:
        db.delete(existing)
        db.commit()
        return {"registered": False}
    db.add(StudentDriveRegistration(user_id=user.id, drive_id=drive_id))
    db.commit()
    return {"registered": True}


@router.get("/openings")
def list_off_campus_openings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K13-K14: Live off-campus openings + admin manual walk-ins with role-based gap."""
    skills = db.query(Skill).filter(Skill.is_deleted == False).all()
    skills_by_id = {s.id: {"id": s.id, "name": s.name} for s in skills}
    effective, _ = _student_effective_levels(db, user.id)
    edges = _prereq_edges(db)

    rows = db.query(OffCampusOpening).filter(
        OffCampusOpening.is_deleted == False, OffCampusOpening.status == "Published"
    ).all()
    out = []
    for o in rows:
        req_ids = o.extracted_skill_ids or extract_skills_with_rapidfuzz(o.description + " " + o.title, list(skills_by_id.values()))["matched_skill_ids"]
        gap = compute_role_gap(req_ids, skills_by_id, effective, edges)
        out.append({
            "id": o.id,
            "source": o.source,
            "title": o.title,
            "company": o.company,
            "location": o.location,
            "salary_display": o.salary_display or "Not listed",
            "url": o.url,
            "closing_date": o.closing_date,
            "gap": gap,
        })
    return out


@router.post("/paste-jd")
@limiter.limit("20/minute")
async def analyze_pasted_jd(request: Request, req: PasteJDReq = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K15: Gemini extracts candidate terms, RapidFuzz matches to admin skill list, gap shown."""
    prof = _get_profile(db, user)
    skills = db.query(Skill).filter(Skill.is_deleted == False, Skill.status == "Published").all()
    skill_list = [{"id": s.id, "name": s.name} for s in skills]
    skills_by_id = {s["id"]: s for s in skill_list}

    ai_terms = await extract_jd_skills_with_ai(db, prof.ai_enabled, req.jd_text)
    matched = extract_skills_with_rapidfuzz(req.jd_text, skill_list, ai_terms)

    effective, _ = _student_effective_levels(db, user.id)
    edges = _prereq_edges(db)
    gap = compute_role_gap(matched["matched_skill_ids"], skills_by_id, effective, edges)

    saved = StudentSavedJD(
        user_id=user.id,
        title=req.title,
        raw_text=req.jd_text[:4000],
        matched_skill_ids=matched["matched_skill_ids"],
        unknown_keywords=matched["unknown_keywords"],
    )
    db.add(saved)
    db.commit()

    return {
        "title": req.title,
        "matched_skills": matched["matched_skill_names"],
        "unknown_keywords": matched["unknown_keywords"],
        "gap": gap,
        "label": AI_LABEL,
    }


@router.get("/courses")
def suggest_top_courses(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K16-K17: Filter verified free healthy courses for student's biggest gaps; rank and explain."""
    prof = _get_profile(db, user)
    effective, _ = _student_effective_levels(db, user.id)
    skills = {s.id: s for s in db.query(Skill).filter(Skill.is_deleted == False).all()}

    gap_skill_ids: set[int] = set()
    sel_goals = _selected_goal_ids(prof)
    if sel_goals:
        for req in db.query(GoalSkillReq).filter(GoalSkillReq.goal_id.in_(sel_goals), GoalSkillReq.is_deleted == False).all():
            if effective.get(req.skill_id, 0) < req.required_level:
                gap_skill_ids.add(req.skill_id)

    courses = db.query(Course).filter(
        Course.is_deleted == False,
        Course.status == "Published",
        Course.is_free == True,
        Course.link_healthy == True,
    ).all()

    scored = []
    for c in courses:
        is_gap = c.skill_id in gap_skill_ids
        sk_name = skills[c.skill_id].name if c.skill_id in skills else "Career Readiness"
        score = (10 if is_gap else 2) - abs(c.level - (effective.get(c.skill_id, 0) + 1))
        why = (
            f"Directly closes your {sk_name} gap for your target role in {c.duration_hours} hours."
            if is_gap
            else f"Strengthens {sk_name} at level {c.level} with free hands-on practice."
        )
        scored.append({
            "id": c.id,
            "title": c.title,
            "platform": c.platform,
            "url": c.url,
            "skill_name": sk_name,
            "level": c.level,
            "duration_hours": c.duration_hours,
            "is_free": c.is_free,
            "start_date": c.start_date,
            "matches_gap": is_gap,
            "why": why,
            "score": score,
            "label": AI_LABEL,
        })

    scored.sort(key=lambda x: (-x["score"], x["duration_hours"]))
    return {"top_courses": scored[:10], "upcoming_courses": [c for c in scored if c["start_date"]]}


@router.post("/courses/study-plan")
def add_course_to_roadmap(req: CoursePlanReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K18: Turns a chosen course into weekly tasks in the roadmap."""
    c = db.get(Course, req.course_id)
    if not c or c.is_deleted:
        raise HTTPException(status_code=404, detail="Course not found")
    base = today_ist()
    mins_per_week = max(30, min(120, int((c.duration_hours * 60) / req.weeks)))
    created = []
    for w in range(req.weeks):
        d = (base + timedelta(days=w * 7 + 1)).isoformat()
        t = TaskItem(
            user_id=user.id,
            title=f"Course: {c.title} (Week {w + 1}/{req.weeks})",
            kind="career",
            scheduled_date=d,
            duration_minutes=mins_per_week,
            priority_score=7.0,
            course_id=c.id,
        )
        db.add(t)
        created.append(t)
    db.commit()
    return {"created_tasks": len(created)}


@router.get("/projects")
def recommend_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K19: Project ideas matched to gaps, target role, and semester guidelines."""
    prof = _get_profile(db, user)
    effective, _ = _student_effective_levels(db, user.id)
    skills = {s.id: s.name for s in db.query(Skill).filter(Skill.is_deleted == False).all()}
    projects = db.query(Project).filter(Project.is_deleted == False, Project.status == "Published").all()

    out = []
    for p in projects:
        sids = p.skill_ids or []
        gap_hits = [sid for sid in sids if effective.get(sid, 0) < KNOWN_LEVEL_THRESHOLD]
        role_match = prof.career_goal_id is None or p.goal_id == prof.career_goal_id
        out.append({
            "id": p.id,
            "title": p.title,
            "description": p.description,
            "skills_covered": [skills.get(sid, "") for sid in sids if sid in skills],
            "difficulty": p.difficulty,
            "estimated_hours": p.estimated_hours,
            "milestones": p.milestones or [],
            "semester_guideline": p.semester_guideline,
            "why_it_fits": f"Covers {len(gap_hits)} gap skill(s) and aligns with your role." if role_match else "Good cross-role portfolio project.",
            "interview_tip": f"Demo the live architecture and explain trade-offs across {', '.join(skills.get(sid, '') for sid in sids[:2])}.",
            "label": AI_PROJECT_LABEL,
        })
    return out


@router.post("/projects/{project_id}/add-milestones")
def add_project_milestones_to_plan(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K20: Splits a chosen project into milestones that become roadmap tasks."""
    p = db.get(Project, project_id)
    if not p or p.is_deleted:
        raise HTTPException(status_code=404, detail="Project not found")
    milestones = p.milestones or ["Design schema & architecture", "Build core features", "Testing & demo prep"]
    base = today_ist()
    for idx, ms in enumerate(milestones):
        db.add(
            TaskItem(
                user_id=user.id,
                title=f"Project ({p.title}): {ms}",
                kind="career",
                scheduled_date=(base + timedelta(days=idx * 3 + 1)).isoformat(),
                duration_minutes=90,
                priority_score=6.8,
                project_id=p.id,
            )
        )
    db.commit()
    return {"created_milestones": len(milestones)}


@router.post("/projects/verify-check")
async def verify_project_completion(req: ProjectCheckReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K20: 3-question check on student's project updates verified skill levels."""
    prof = _get_profile(db, user)
    p = db.get(Project, req.project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    combined = " ".join(req.answers)
    res = await grade_short_answer(prof.ai_enabled, f"Explain architecture, challenges and outcomes of {p.title}", p.description, combined, max_marks=10)
    if res["passed"]:
        for sid in (p.skill_ids or []):
            st = db.query(StudentSkillState).filter(StudentSkillState.user_id == user.id, StudentSkillState.skill_id == sid).first()
            if not st:
                st = StudentSkillState(user_id=user.id, skill_id=sid, claimed_level=2)
                db.add(st)
            st.verified_level = max(st.verified_level or 0, 3)
        db.commit()
    return {**res, "skills_upgraded": res["passed"]}


@router.post("/mock-interview")
async def mock_interview_feedback(req: MockAnswerReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K22: Feedback on typed practice interview answers."""
    prof = _get_profile(db, user)
    return await grade_short_answer(prof.ai_enabled, req.prompt, ", ".join(req.skills), req.answer, max_marks=10)
