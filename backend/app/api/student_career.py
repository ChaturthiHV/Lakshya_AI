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
    AIInteractionHistory,
    Branch,
    CareerGoal,
    Course,
    DiagnosticQuestion,
    Drive,
    GoalSkillReq,
    Module,
    OffCampusOpening,
    Project,
    QuizAttempt,
    Skill,
    SkillPrerequisite,
    StudentDriveRegistration,
    StudentProfile,
    StudentReport,
    StudentSavedJD,
    StudentSkillState,
    StudentSubjectState,
    Subject,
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
    recommend_courses_with_ai,
    recommend_projects_with_ai,
)
from ..services.graph_matching import (
    KNOWN_LEVEL_THRESHOLD,
    build_learning_roadmap,
    compute_prerequisite_state,
    compute_requirement_gap,
    compute_role_gap,
    extract_skills_with_rapidfuzz,
    resolve_requirement_terms,
)
from ..services.jobs_feed import sync_ai_openings
from ..services.scheduler import days_until, today_ist
from .deps import limiter

router = APIRouter(prefix="/api/student/career", tags=["student-career"])


def _get_profile(db: Session, user: User) -> StudentProfile:
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Profile not found")
    prof.ai_enabled = True  # AI is built into the app and always on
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


def _verified_levels(db: Session, user_id: int) -> tuple[dict[int, int], dict[int, str]]:
    """Levels that count towards skill gaps: ONLY quiz-verified ones.

    Ticking a skill ("I know this") does not close a gap. Passing its quiz does. Returns
    (verified_levels, status_by_skill) where status is new | pending_quiz | needs_practice | verified.
    """
    states = db.query(StudentSkillState).filter(StudentSkillState.user_id == user_id).all()
    levels = {s.skill_id: s.verified_level for s in states if s.verified_level is not None}
    return levels, {s.skill_id: skill_status(s) for s in states}


def skill_status(st: Optional[StudentSkillState]) -> str:
    if st is None or (st.claimed_level <= 0 and st.verified_level is None):
        return "new"  # never selected
    if st.verified_level is None:
        return "pending_quiz"  # selected as known, quiz not passed yet -> still a gap
    if st.verified_level >= KNOWN_LEVEL_THRESHOLD:
        return "verified"
    return "needs_practice"  # took the quiz, scored Beginner -> still a gap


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
    attempt_id: Optional[int] = None


# A skill the student moves out of their gap must pass this: overall score AND the hard questions.
VERIFY_MIN_ACCURACY = 0.60
VERIFY_MIN_HARD_ACCURACY = 0.40


class CustomProjectMilestonesReq(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    milestones: list[str] = Field(default_factory=list)
    estimated_hours: float = 20.0


class CustomProjectVerifyReq(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = ""
    skills_covered: list[str] = Field(default_factory=list)
    answers: list[str]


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


def _subject_skill_map(db: Session, prof: StudentProfile, skill_rows: list[dict]) -> list[dict]:
    """Subject -> skill mapping for the student's own subjects (scheme, branch, semester, chosen electives)."""
    q = db.query(Subject).filter(Subject.is_deleted == False, Subject.status == "Published")
    if prof.scheme_id:
        q = q.filter(Subject.scheme_id == prof.scheme_id)
    if prof.branch_id:
        q = q.filter(Subject.branch_id == prof.branch_id)
    if prof.semester:
        q = q.filter(Subject.semester == prof.semester)
    subjects = q.order_by(Subject.code).all()
    electives = set(prof.elective_subject_ids or [])
    subjects = [s for s in subjects if not s.is_elective or s.id in electives]
    if not subjects:
        return []
    by_skill = {r["id"]: r for r in skill_rows}
    maps = db.query(SubjectSkillMap).filter(
        SubjectSkillMap.subject_id.in_([s.id for s in subjects]), SubjectSkillMap.is_deleted == False
    ).all()
    per_subject: dict[int, list[dict]] = {}
    for m in maps:
        sk = by_skill.get(m.skill_id)
        if not sk:
            continue
        per_subject.setdefault(m.subject_id, []).append({
            "skill_id": sk["id"],
            "skill_name": sk["name"],
            "suggested_level": m.suggested_level,
            "status": sk["status"],
            "is_verified": sk["is_verified"],
        })
    return [
        {
            "subject_id": s.id,
            "code": s.code,
            "name": s.name,
            "semester": s.semester,
            "skills": sorted(per_subject.get(s.id, []), key=lambda x: x["skill_name"]),
        }
        for s in subjects
    ]


@router.get("/skills")
def get_skills_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K2, K5, K6, K7, X4: Skills claimed vs verified, skill bridge suggestions, goal gap, prerequisite graph."""
    prof = _get_profile(db, user)
    skills = db.query(Skill).filter(Skill.is_deleted == False, Skill.status == "Published").all()
    skills_by_id = {s.id: {"id": s.id, "name": s.name, "category": s.category} for s in skills}
    effective, states = _student_effective_levels(db, user.id)
    verified_levels, status_by_skill = _verified_levels(db, user.id)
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

    # Latest finished quiz per skill (score + the topics to focus on) and how many times it was attempted.
    last_attempt: dict[int, QuizAttempt] = {}
    attempt_count: dict[int, int] = {}
    for a in (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user.id, QuizAttempt.quiz_type == "skill_diagnostic",
                QuizAttempt.status == "completed", QuizAttempt.skill_id.isnot(None))
        .order_by(QuizAttempt.completed_at.desc())
        .all()
    ):
        last_attempt.setdefault(a.skill_id, a)
        attempt_count[a.skill_id] = attempt_count.get(a.skill_id, 0) + 1

    skill_rows = []
    for s in skills:
        st = states.get(s.id)
        la = last_attempt.get(s.id)
        claimed = st.claimed_level if st else 0
        verified = st.verified_level if st else None
        eff = verified if verified is not None else claimed
        skill_rows.append({
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "is_known": eff > 0 or claimed > 0,  # selected by the student (the picker's tick)
            "status": status_by_skill.get(s.id, "new"),  # new | pending_quiz | needs_practice | verified
            "is_verified": status_by_skill.get(s.id) == "verified",
            "claimed_level": claimed,
            "claimed_label": SKILL_LEVELS[claimed - 1] if claimed > 0 else "Not started",
            "verified_level": verified,
            "verified_label": SKILL_LEVELS[verified - 1] if verified else "Not tested",
            "verified_tier": tier_for_level(verified) if verified else "Not tested",
            "effective_level": eff,
            "effective_tier": tier_for_level(eff),
            "suggested_from_subjects": bridge_suggestions.get(s.id),
            "attempts": attempt_count.get(s.id, 0),
            "last_score_pct": round(la.accuracy_pct) if la else None,
            "last_score": la.score if la else None,
            "last_total": la.total if la else None,
            "last_attempt_at": (la.completed_at or la.created_at).isoformat() if la else None,
            "weak_topics": (la.weak_topics or []) if la else [],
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
            cur = verified_levels.get(r.skill_id, 0)  # only a passed quiz counts
            st_obj = states.get(r.skill_id)
            status = status_by_skill.get(r.skill_id, "new")
            is_known = cur >= KNOWN_LEVEL_THRESHOLD
            is_missing = not is_known
            item = {
                "skill_id": r.skill_id,
                "skill_name": sk["name"],
                "category": sk["category"],
                "required_level": r.required_level,
                "required_tier": tier_for_level(r.required_level),
                "current_level": cur,
                "current_tier": tier_for_level(cur) if cur > 0 else "Not verified",
                "verified_level": st_obj.verified_level if st_obj else None,
                "status": status,
                "is_known": is_known,
                "is_missing": is_missing,
                "below_required": is_known and cur < r.required_level,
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
    known_skill_ids = [s["id"] for s in skill_rows if s["is_verified"]]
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
        levels=verified_levels,
        goal_skill_ids=goal_skill_ids,
        known_skill_ids=known_skill_ids,
        hours_by_skill=hours_by_skill,
        extra_topics_by_skill=extra_topics_by_skill,
    )

    subject_map = _subject_skill_map(db, prof, skill_rows)
    subjects_by_skill: dict[int, list[str]] = {}
    for sm in subject_map:
        for sk in sm["skills"]:
            subjects_by_skill.setdefault(sk["skill_id"], []).append(f"{sm['code']}: {sm['name']}")
    for r in skill_rows:
        r["subjects"] = subjects_by_skill.get(r["id"], [])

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
        "subject_skill_map": subject_map,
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


@router.post("/skills/{skill_id}/claim")
def claim_skill_known(skill_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Student says 'I already know this' for a skill in their gap. It is recorded as selected, but the skill stays
    a gap until the verification quiz (GET /diagnostic/{id}?mode=verify) is passed."""
    sk = db.get(Skill, skill_id)
    if not sk or sk.is_deleted or sk.status != "Published":
        raise HTTPException(status_code=404, detail="Skill not found")
    st = db.query(StudentSkillState).filter(
        StudentSkillState.user_id == user.id, StudentSkillState.skill_id == skill_id
    ).first()
    if not st:
        st = StudentSkillState(user_id=user.id, skill_id=skill_id, claimed_level=1)
        db.add(st)
    elif st.claimed_level <= 0:
        st.claimed_level = 1
    db.commit()
    already = st.verified_level is not None and st.verified_level >= KNOWN_LEVEL_THRESHOLD
    return {
        "skill_id": skill_id,
        "skill_name": sk.name,
        "status": skill_status(st),
        "requires_quiz": not already,
        "quiz_mode": "level" if already else "verify",
        "message": f"{sk.name} is already verified." if already else f"Take the {sk.name} quiz to move it to your known skills.",
    }


@router.get("/diagnostic/{skill_id}")
async def get_diagnostic_quiz(
    skill_id: int,
    count: int = 30,
    refresh: bool = False,
    mode: str = "level",
    focus: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """K3: Up to 30 AI-generated questions for a skill; questions change on each attempt.

    mode=level  : skill the student already knows -> 10 easy / 10 medium / 10 hard, ranks Beginner/Intermediate/Advanced.
    mode=verify : student says they know a skill that is in their gap -> 6 easy / 9 medium / 15 hard.
                  Passing moves the skill to "known"; failing leaves it in the gap.

    focus       : optional comma-separated weak topics from an earlier attempt; the new quiz leans on them.
    """
    if mode not in ("level", "verify"):
        raise HTTPException(status_code=400, detail="mode must be 'level' or 'verify'")
    sk = db.get(Skill, skill_id)
    if not sk:
        raise HTTPException(status_code=404, detail="Skill not found")
    prof = _get_profile(db, user)

    recent_attempts = (
        db.query(QuizAttempt)
        .filter(
            QuizAttempt.user_id == user.id,
            QuizAttempt.quiz_type == "skill_diagnostic",
            QuizAttempt.skill_id == skill_id,
        )
        .order_by(QuizAttempt.created_at.desc())
        .limit(3)
        .all()
    )
    exclude_prompts: set[str] = set()
    for att in recent_attempts:
        for q in (att.questions_json or []):
            if q.get("prompt"):
                exclude_prompts.add(str(q["prompt"]).strip().lower())

    attempt_seed = len(recent_attempts) + (100 if refresh else 1)
    generated, source = await generate_skill_diagnostic_questions(
        prof.ai_enabled,
        sk.name,
        sk.category,
        count=count,
        exclude_prompts=exclude_prompts,
        attempt_seed=attempt_seed,
        refresh=refresh,
        mode=mode,
        focus_topics=[t.strip() for t in focus.split(",") if t.strip()][:6],
    )

    stored_qs = []
    for idx, item in enumerate(generated, start=1):
        stored_qs.append({
            "id": idx,
            "level": item["level"],
            "tier": tier_for_level(item["level"]),
            "q_type": item.get("q_type", "mcq"),
            "prompt": item["prompt"],
            "options": item.get("options", []),
            "correct_answer": item["correct_answer"],
            "explanation": item.get("explanation", ""),
            "topic": item.get("topic") or sk.name,
            "mode": mode,
        })

    attempt = QuizAttempt(
        user_id=user.id,
        quiz_type="skill_diagnostic",
        skill_id=skill_id,
        title=f"{sk.name} Skill Verification" if mode == "verify" else f"{sk.name} Skill Assessment",
        source=source,
        questions_json=stored_qs,
        total=len(stored_qs),
        status="in_progress",
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    past_completed = (
        db.query(QuizAttempt)
        .filter(
            QuizAttempt.user_id == user.id,
            QuizAttempt.quiz_type == "skill_diagnostic",
            QuizAttempt.skill_id == skill_id,
            QuizAttempt.status == "completed",
        )
        .order_by(QuizAttempt.completed_at.desc())
        .limit(5)
        .all()
    )

    return {
        "attempt_id": attempt.id,
        "skill_id": skill_id,
        "skill_name": sk.name,
        "mode": mode,
        "source": source,
        "total_questions": len(stored_qs),
        "difficulty_mix": {
            "easy": sum(1 for q in stored_qs if q["level"] <= 2),
            "medium": sum(1 for q in stored_qs if q["level"] == 3),
            "hard": sum(1 for q in stored_qs if q["level"] >= 4),
        },
        "questions": [
            {
                "id": q["id"],
                "level": q["level"],
                "tier": q["tier"],
                "q_type": q["q_type"],
                "prompt": q["prompt"],
                "options": q["options"],
            }
            for q in stored_qs
        ],
        "past_attempts": [
            {
                "id": p.id,
                "score": p.score,
                "total": p.total,
                "accuracy_pct": p.accuracy_pct,
                "assigned_tier": p.assigned_tier,
                "completed_at": p.completed_at.isoformat() if p.completed_at else None,
            }
            for p in past_completed
        ],
    }


@router.post("/diagnostic/submit")
async def submit_diagnostic_quiz(req: DiagnosticSubmitReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K4 & K5: Grades up to 30 skill questions, stores score history, ranks Beginner / Intermediate / Advanced."""
    prof = _get_profile(db, user)
    sk = db.get(Skill, req.skill_id)
    if not sk:
        raise HTTPException(status_code=404, detail="Skill not found")

    attempt = None
    if req.attempt_id:
        attempt = db.query(QuizAttempt).filter(
            QuizAttempt.id == req.attempt_id,
            QuizAttempt.user_id == user.id,
            QuizAttempt.skill_id == req.skill_id,
        ).first()
    if not attempt:
        attempt = (
            db.query(QuizAttempt)
            .filter(
                QuizAttempt.user_id == user.id,
                QuizAttempt.quiz_type == "skill_diagnostic",
                QuizAttempt.skill_id == req.skill_id,
                QuizAttempt.status == "in_progress",
            )
            .order_by(QuizAttempt.created_at.desc())
            .first()
        )

    if attempt and attempt.status == "completed":
        # Feedback shows the right answers, so a finished attempt must never be graded again.
        raise HTTPException(status_code=409, detail="This quiz was already submitted. Start a new attempt.")

    if attempt and attempt.questions_json:
        qs = attempt.questions_json
    else:
        db_qs = db.query(DiagnosticQuestion).filter(
            DiagnosticQuestion.skill_id == req.skill_id,
            DiagnosticQuestion.is_deleted == False,
            DiagnosticQuestion.status == "Published",
        ).all()
        if not db_qs:
            raise HTTPException(status_code=404, detail="No published questions for this skill")
        qs = [
            {
                "id": q.id,
                "level": q.level,
                "tier": tier_for_level(q.level),
                "q_type": q.q_type,
                "prompt": q.prompt,
                "options": q.options,
                "correct_answer": q.correct_answer,
                "explanation": q.explanation,
            }
            for q in db_qs
        ]
        attempt = QuizAttempt(
            user_id=user.id,
            quiz_type="skill_diagnostic",
            skill_id=req.skill_id,
            title=f"{sk.name} Skill Assessment",
            source="Saved Skill Questions",
            questions_json=qs,
            total=len(qs),
        )
        db.add(attempt)

    correct = 0
    tier_counts = {
        "beginner": {"correct": 0, "total": 0},
        "intermediate": {"correct": 0, "total": 0},
        "advanced": {"correct": 0, "total": 0},
    }
    feedback_list = []
    topic_stats: dict[str, dict[str, int]] = {}
    for q in qs:
        qid = q["id"]
        ans = req.answers.get(qid, "") or req.answers.get(str(qid), "")
        if q.get("q_type", "mcq") == "mcq":
            ok = ans.strip().lower() == str(q["correct_answer"]).strip().lower()
            fb = "Correct. " + (q.get("explanation") or "") if ok else (q.get("explanation") or "")
            fb = fb.strip()
        else:
            res = await grade_short_answer(prof.ai_enabled, q["prompt"], q["correct_answer"], ans, max_marks=5)
            ok = res["passed"]
            fb = res["feedback"]

        lvl = int(q.get("level") or 1)
        bucket = "beginner" if lvl <= 2 else ("intermediate" if lvl == 3 else "advanced")
        tier_counts[bucket]["total"] += 1
        if ok:
            correct += 1
            tier_counts[bucket]["correct"] += 1

        topic = str(q.get("topic") or sk.name).strip() or sk.name
        ts = topic_stats.setdefault(topic, {"correct": 0, "total": 0})
        ts["total"] += 1
        if ok:
            ts["correct"] += 1

        feedback_list.append({
            "question_id": qid,
            "tier": tier_for_level(lvl),
            "topic": topic,
            "prompt": q["prompt"],
            "options": q.get("options", []),
            "your_answer": ans,
            "correct_answer": q["correct_answer"],
            "correct": ok,
            "feedback": fb,
        })

    total = max(1, len(qs))
    ratio = correct / total
    accuracy = round(ratio * 100, 1)
    int_tot = tier_counts["intermediate"]["total"]
    adv_tot = tier_counts["advanced"]["total"]
    int_ratio = (tier_counts["intermediate"]["correct"] / int_tot) if int_tot else ratio
    adv_ratio = (tier_counts["advanced"]["correct"] / adv_tot) if adv_tot else ratio

    if ratio >= 0.75 and adv_ratio >= 0.5:
        verified_lvl = 5 if ratio >= 0.9 else 4
    elif ratio >= 0.45 and (int_ratio >= 0.4 or ratio >= 0.5):
        verified_lvl = 3 if ratio >= 0.6 else 2
    else:
        verified_lvl = 1

    mode = (qs[0].get("mode") if qs else None) or "level"
    passed = True
    if mode == "verify":
        hard_total = tier_counts["advanced"]["total"]
        hard_ratio = (tier_counts["advanced"]["correct"] / hard_total) if hard_total else ratio
        passed = ratio >= VERIFY_MIN_ACCURACY and hard_ratio >= VERIFY_MIN_HARD_ACCURACY
        if not passed:
            verified_lvl = 1  # tested, but not good enough to leave the gap

    assigned_tier = tier_for_level(verified_lvl)

    # Where the student went wrong: topics with at least one miss, worst first.
    topic_breakdown = sorted(
        (
            {"topic": t, "correct": v["correct"], "total": v["total"],
             "pct": round(v["correct"] / v["total"] * 100) if v["total"] else 0}
            for t, v in topic_stats.items()
        ),
        key=lambda r: (r["pct"], -r["total"], r["topic"]),
    )
    weak_topics = [r["topic"] for r in topic_breakdown if r["correct"] < r["total"]][:6]

    attempt.weak_topics = weak_topics
    attempt.answers_json = {str(k): v for k, v in req.answers.items()}
    attempt.details_json = feedback_list
    attempt.score = correct
    attempt.total = total
    attempt.accuracy_pct = accuracy
    attempt.assigned_tier = assigned_tier
    attempt.tier_breakdown = tier_counts
    attempt.status = "completed"
    attempt.completed_at = datetime.now(timezone.utc)

    st = db.query(StudentSkillState).filter(
        StudentSkillState.user_id == user.id, StudentSkillState.skill_id == req.skill_id
    ).first()
    if not st:
        st = StudentSkillState(user_id=user.id, skill_id=req.skill_id, claimed_level=1)
        db.add(st)
    # A weaker retake never takes away a skill the student already passed; it only adds to the history.
    prev_known = (st.verified_level or 0) >= KNOWN_LEVEL_THRESHOLD
    st.verified_level = max(st.verified_level or 0, verified_lvl)
    st.last_tested_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(attempt)

    moved_to_known = st.verified_level >= KNOWN_LEVEL_THRESHOLD
    if mode == "verify":
        next_step = (
            f"Passed. {sk.name} is now in your known skills ({assigned_tier})."
            if passed
            else (
                f"Not passed this time, but {sk.name} stays in your known skills from your earlier pass. Revise the topics below and retake."
                if prev_known
                else f"Not yet. You need {int(VERIFY_MIN_ACCURACY * 100)}% overall and {int(VERIFY_MIN_HARD_ACCURACY * 100)}% on the hard questions. "
                     f"{sk.name} stays in your skill gap. Learn it, then try again."
            )
        )
    else:
        next_step = f"{sk.name} ranked {assigned_tier}." + ("" if moved_to_known else " It is still counted as a gap until you reach Intermediate.")

    return {
        "attempt_id": attempt.id,
        "skill_id": req.skill_id,
        "skill_name": sk.name,
        "mode": mode,
        "passed": passed,
        "moved_to_known": moved_to_known,
        "next_step": next_step,
        "correct": correct,
        "total": total,
        "accuracy_pct": accuracy,
        "verified_level": verified_lvl,
        "verified_label": SKILL_LEVELS[verified_lvl - 1],
        "verified_tier": assigned_tier,
        "tier_breakdown": tier_counts,
        "topic_breakdown": topic_breakdown,
        "weak_topics": weak_topics,
        "feedback": feedback_list,
    }


def _singleton_groups(ids: list[int], skills_by_id: dict[int, dict]) -> list[dict]:
    return [{"label": skills_by_id[i]["name"], "skill_ids": [i], "any_of": False} for i in ids if i in skills_by_id]


def _merge_groups(*lists: list[dict]) -> list[dict]:
    seen: set[tuple[frozenset, bool]] = set()
    out: list[dict] = []
    for lst in lists:
        for g in lst:
            key = (frozenset(g["skill_ids"]), bool(g.get("any_of")))
            if key not in seen:
                seen.add(key)
                out.append(g)
    return out


def _drive_requirements(d: Drive, skill_list: list[dict]) -> tuple[list[dict], list[str]]:
    """Skills an on-campus drive needs: admin-picked skill ids + the free-text 'technical skills' column
    (e.g. 'Java or Python, SQL, DSA, OOP') matched to the catalog. Soft skills ('Aptitude, communication')
    stay in other_skills_text and are not scored."""
    by_id = {s["id"]: s for s in skill_list}
    resolved = resolve_requirement_terms(list(d.skills_text or []), skill_list)
    groups = _merge_groups(_singleton_groups(list(d.skill_ids or []), by_id), resolved["groups"])
    if not groups and d.jd_text:  # nothing listed: fall back to skills named in the job description
        groups = _singleton_groups(extract_skills_with_rapidfuzz(d.jd_text, skill_list)["matched_skill_ids"], by_id)
    return groups, resolved["unmapped"]


@router.get("/drives")
def list_on_campus_drives(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """K10-K12: On-campus drives, role-based gap, eligibility, and Campus Fit summary."""
    prof = _get_profile(db, user)
    skills = db.query(Skill).filter(Skill.is_deleted == False).all()
    skills_by_id = {s.id: {"id": s.id, "name": s.name} for s in skills}
    skill_list = list(skills_by_id.values())
    effective, status_by_skill = _verified_levels(db, user.id)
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
        groups, unmapped = _drive_requirements(d, skill_list)
        gap = compute_requirement_gap(groups, skills_by_id, effective, edges, status_by_skill=status_by_skill, unmapped=unmapped)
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
            "domain": d.domain,
            "skills_text": d.skills_text or [],
            "other_skills_text": d.other_skills_text or [],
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


def _student_goal_ids(prof: StudentProfile, goal_id: Optional[int]) -> list[int]:
    if goal_id:
        return [goal_id]
    ids = [int(i) for i in (prof.career_goal_ids or []) if i]
    if prof.career_goal_id and prof.career_goal_id not in ids:
        ids.append(prof.career_goal_id)
    return ids


@router.get("/openings")
def list_off_campus_openings(goal_id: Optional[int] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Off-campus openings for the student's career goal(s): package, JD, interview/closing dates, skill gap."""
    prof = _get_profile(db, user)
    goal_ids = _student_goal_ids(prof, goal_id)
    skills = db.query(Skill).filter(Skill.is_deleted == False).all()
    skills_by_id = {s.id: {"id": s.id, "name": s.name} for s in skills}
    skill_list = list(skills_by_id.values())
    effective, status_by_skill = _verified_levels(db, user.id)
    edges = _prereq_edges(db)

    today_iso = today_ist().isoformat()
    now = datetime.now(timezone.utc)
    rows = db.query(OffCampusOpening).filter(
        OffCampusOpening.is_deleted == False, OffCampusOpening.status == "Published"
    ).all()
    out = []
    for o in rows:
        if o.goal_id and goal_ids and o.goal_id not in goal_ids:
            continue  # tied to a different goal
        if o.source == "ai" and not o.link_verified_at:
            continue  # AI-found openings are shown only after their link has been opened and checked
        if (o.closing_date and o.closing_date < today_iso) or (o.interview_date and o.interview_date < today_iso):
            continue  # already over
        resolved = resolve_requirement_terms(list(o.skills_text or []), skill_list)
        groups = resolved["groups"]
        if not groups:  # posting lists no skills: use ids extracted from it, else match its text
            ids = o.extracted_skill_ids or extract_skills_with_rapidfuzz(o.description + " " + o.title, skill_list)["matched_skill_ids"]
            groups = _singleton_groups(list(ids), skills_by_id)
        gap = compute_requirement_gap(groups, skills_by_id, effective, edges, status_by_skill=status_by_skill, unmapped=resolved["unmapped"])
        created = o.created_at if o.created_at.tzinfo else o.created_at.replace(tzinfo=timezone.utc)
        out.append({
            "id": o.id,
            "source": o.source,
            "title": o.title,
            "company": o.company,
            "location": o.location,
            "salary_display": o.salary_display or "Not disclosed",
            "description": o.description,
            "required_skills": o.skills_text or [],
            "url": o.url,
            "closing_date": o.closing_date,
            "interview_date": o.interview_date,
            "is_new": (now - created).days <= 3,
            "matches_goal": bool(o.goal_id and o.goal_id in goal_ids),
            "goal_id": o.goal_id,
            "skill_match_pct": round(gap["matched_count"] / gap["total_count"] * 100) if gap["total_count"] else 0,
            "gap": gap,
        })
    # best skill match first, then nearest interview, then newest
    out.sort(key=lambda x: (-x["skill_match_pct"], x["interview_date"] is None, x["interview_date"] or "", -x["id"]))
    return out


@router.post("/openings/refresh")
@limiter.limit("6/hour")
async def refresh_off_campus_openings(request: Request, goal_id: Optional[int] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Look for new openings (and new interview dates) for this student's goal(s). Each goal is searched once a day."""
    prof = _get_profile(db, user)
    goals = db.query(CareerGoal).filter(CareerGoal.id.in_(_student_goal_ids(prof, goal_id)), CareerGoal.is_deleted == False).all()  # noqa: E712
    if not goals:
        raise HTTPException(status_code=400, detail="Pick a career goal first so we know which roles to search.")
    effective, _ = _verified_levels(db, user.id)
    names = {s.id: s.name for s in db.query(Skill).filter(Skill.is_deleted == False).all()}  # noqa: E712
    known = [names[sid] for sid, lvl in sorted(effective.items(), key=lambda kv: -kv[1]) if lvl >= 2 and sid in names][:10]
    res = await sync_ai_openings(db, goals, skills=known or None, skills_key=str(user.id))
    return {**res, "known_skills": known, "label": AI_LABEL}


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

    effective, status_by_skill = _verified_levels(db, user.id)
    edges = _prereq_edges(db)
    gap = compute_requirement_gap(
        _singleton_groups(matched["matched_skill_ids"], skills_by_id), skills_by_id, effective, edges,
        status_by_skill=status_by_skill, unmapped=matched["unknown_keywords"],
    )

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


class CustomCoursePlanReq(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    duration_hours: float = 10.0
    weeks: int = Field(default=3, ge=1, le=12)


def _goal_scope_and_skills(
    db: Session,
    prof: StudentProfile,
    effective: dict[int, int],
    skills: dict[int, Skill],
    goal_id: Optional[int] = None,
    focus_skills: Optional[str] = None,
) -> dict:
    """Resolve active career goal(s), goal skills, and skills the student wants to know for that goal."""
    sel_goal_ids = _selected_goal_ids(prof)
    all_goals = (
        db.query(CareerGoal)
        .filter(CareerGoal.is_deleted == False, CareerGoal.status == "Published")
        .all()
    )
    goals_by_id = {g.id: g for g in all_goals}
    available_goals = [
        {"id": gid, "name": goals_by_id[gid].name}
        for gid in sel_goal_ids
        if gid in goals_by_id
    ]

    if goal_id and goal_id in goals_by_id:
        active_goal_ids = [goal_id]
    else:
        active_goal_ids = [g["id"] for g in available_goals]

    goal_names = [goals_by_id[gid].name for gid in active_goal_ids if gid in goals_by_id]

    goal_skill_map: dict[int, int] = {}
    if active_goal_ids:
        reqs = (
            db.query(GoalSkillReq)
            .filter(GoalSkillReq.goal_id.in_(active_goal_ids), GoalSkillReq.is_deleted == False)
            .all()
        )
        for req in reqs:
            goal_skill_map[req.skill_id] = max(goal_skill_map.get(req.skill_id, 0), req.required_level)

    goal_skills = []
    for sid, req_lvl in goal_skill_map.items():
        sk = skills.get(sid)
        if not sk:
            continue
        cur = effective.get(sid, 0)
        wants = cur < req_lvl or cur == 0
        goal_skills.append({
            "id": sid,
            "name": sk.name,
            "required_level": req_lvl,
            "current_level": cur,
            "current_tier": tier_for_level(cur),
            "wants_to_learn": wants,
        })
    goal_skills.sort(key=lambda x: (not x["wants_to_learn"], x["current_level"], x["name"]))

    # Optional explicit skill filter (comma-separated skill IDs or names)
    requested_tokens = [t.strip().lower() for t in (focus_skills or "").split(",") if t.strip()]
    if requested_tokens:
        target_skill_ids = {
            sid
            for sid, sk in skills.items()
            if str(sid) in requested_tokens or sk.name.lower() in requested_tokens
        }
    else:
        target_skill_ids = {gs["id"] for gs in goal_skills if gs["wants_to_learn"]}
        if not target_skill_ids:
            target_skill_ids = {gs["id"] for gs in goal_skills}

    target_skill_names = [skills[sid].name for sid in sorted(target_skill_ids) if sid in skills]
    known_skills = [
        {"name": skills[sid].name, "level": lvl, "tier": tier_for_level(lvl)}
        for sid, lvl in effective.items()
        if lvl > 0 and sid in skills
    ]

    return {
        "available_goals": available_goals,
        "active_goal_id": goal_id if (goal_id and goal_id in goals_by_id) else None,
        "active_goal_ids": active_goal_ids,
        "goal_names": goal_names,
        "goal_skills": goal_skills,
        "goal_skill_ids": set(goal_skill_map.keys()),
        "target_skill_ids": target_skill_ids,
        "target_skill_names": target_skill_names,
        "known_skills": known_skills,
    }


@router.get("/courses")
async def suggest_top_courses(
    goal_id: Optional[int] = None,
    focus_skills: Optional[str] = None,
    refresh: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """K16-K17: AI-ranked FREE courses (strictly max 10 referred) for career goal & wanted skills; auto-updates when new free courses arrive."""
    import hashlib

    prof = _get_profile(db, user)
    effective, _ = _verified_levels(db, user.id)
    skills = {s.id: s for s in db.query(Skill).filter(Skill.is_deleted == False).all()}
    scope = _goal_scope_and_skills(db, prof, effective, skills, goal_id=goal_id, focus_skills=focus_skills)

    # Order newest courses first so newly added free courses are always included & detected
    courses = (
        db.query(Course)
        .filter(
            Course.is_deleted == False,
            Course.status == "Published",
            Course.is_free == True,
            Course.link_healthy == True,
        )
        .order_by(Course.id.desc())
        .all()
    )
    fp_raw = "|".join(
        f"{c.id}:{c.title}:{c.skill_id}:{c.start_date}:{c.updated_at.isoformat() if c.updated_at else ''}"
        for c in courses
    )
    catalog_fingerprint = hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()[:24]

    today_str = today_ist().isoformat()
    scored = []
    for c in courses:
        is_target = c.skill_id in scope["target_skill_ids"]
        is_goal_skill = c.skill_id in scope["goal_skill_ids"]
        sk_name = skills[c.skill_id].name if c.skill_id in skills else "Career Readiness"
        d_start = days_until(c.start_date) if c.start_date else None
        is_upcoming = bool(c.start_date and (d_start is None or d_start >= 0))
        score = (14 if is_target else 8 if is_goal_skill else 1) - abs(c.level - (effective.get(c.skill_id, 0) + 1))
        if is_upcoming and (is_target or is_goal_skill):
            score += 2
        goal_txt = ", ".join(scope["goal_names"]) or "your career goal"
        why = (
            f"Directly builds {sk_name} for {goal_txt} in {c.duration_hours} hours."
            if (is_target or is_goal_skill)
            else f"Free {sk_name} practice ({c.duration_hours} hrs)."
        )
        scored.append({
            "id": c.id,
            "title": c.title,
            "platform": c.platform,
            "url": c.url,
            "skill_name": sk_name,
            "level": c.level,
            "duration_hours": c.duration_hours,
            "is_free": True,
            "start_date": c.start_date,
            "days_until_start": d_start,
            "is_upcoming": is_upcoming,
            "matches_gap": is_target or is_goal_skill,
            "why": why,
            "score": score,
            "ai_suggested": False,
            "label": AI_LABEL,
        })

    # Pass top goal-relevant & newest free catalog courses to AI
    scored.sort(key=lambda x: (-x["score"], -x["id"]))

    ai_rec = await recommend_courses_with_ai(
        db,
        pseudonym_id=user.pseudonym_id,
        ai_enabled=prof.ai_enabled,
        career_goals=scope["goal_names"],
        known_skills=scope["known_skills"],
        missing_skills=scope["target_skill_names"],
        catalog_courses=scored[:20],
        today_iso=today_str,
        refresh=refresh,
        catalog_fingerprint=catalog_fingerprint,
    )

    reasons = ai_rec.get("catalog_reasons") or {}
    for c in scored:
        if str(c["id"]) in reasons:
            c["why"] = reasons[str(c["id"])]

    extra_courses = []
    for sc in (ai_rec.get("suggested_courses") or []):
        if sc.get("is_free") is False:
            continue
        sd = sc.get("start_date")
        d_start = days_until(sd) if sd else None
        is_up = bool(sc.get("is_upcoming") or (sd and (d_start is None or d_start >= 0)))
        extra_courses.append({
            **sc,
            "is_free": True,
            "days_until_start": d_start,
            "is_upcoming": is_up,
        })

    # Merge, enforce FREE-only, deduplicate by title, and strictly cap at 10 courses total
    merged = sorted(scored + extra_courses, key=lambda x: (-x["score"], x["duration_hours"]))
    deduped: list[dict] = []
    seen_titles: set[str] = set()
    for c in merged:
        if not c.get("is_free", True):
            continue
        norm_title = " ".join(str(c.get("title", "")).lower().split())
        if not norm_title or norm_title in seen_titles:
            continue
        seen_titles.add(norm_title)
        deduped.append(c)
        if len(deduped) >= 10:
            break

    upcoming = [c for c in deduped if c.get("is_upcoming") or c.get("start_date")]
    upcoming.sort(key=lambda x: str(x.get("start_date") or "9999-12-31"))

    if refresh or not db.query(AIInteractionHistory).filter(
        AIInteractionHistory.user_id == user.id, AIInteractionHistory.feature == "courses"
    ).first():
        db.add(
            AIInteractionHistory(
                user_id=user.id,
                feature="courses",
                title=f"AI Free Courses ({len(deduped)} referred · {len(upcoming)} upcoming)",
                prompt_text=f"Goal: {', '.join(scope['goal_names']) or 'General'} | Skills: {', '.join(scope['target_skill_names'])}",
                response_text=ai_rec.get("ai_summary", ""),
                response_json=deduped,
                source="AI Course Advisor",
                ai_used=bool(ai_rec.get("ai_used", False)),
            )
        )
        db.commit()

    return {
        "active_goal_id": scope["active_goal_id"],
        "available_goals": scope["available_goals"],
        "goal_skills": scope["goal_skills"],
        "target_skills": scope["target_skill_names"],
        "ai_summary": ai_rec.get("ai_summary", ""),
        "ai_used": bool(ai_rec.get("ai_used", False)),
        "fallback_reason": ai_rec.get("fallback_reason", ""),
        "web_checked": bool(ai_rec.get("web_checked", False)),
        "total_referred": len(deduped),
        "top_courses": deduped,
        "upcoming_courses": upcoming,
    }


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
            kind="learning",
            scheduled_date=d,
            duration_minutes=mins_per_week,
            priority_score=7.0,
            course_id=c.id,
        )
        db.add(t)
        created.append(t)
    db.commit()
    return {"created_tasks": len(created)}


@router.post("/courses/study-plan-custom")
def add_custom_course_to_roadmap(req: CustomCoursePlanReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Add an AI-suggested free course into weekly roadmap tasks."""
    base = today_ist()
    mins_per_week = max(30, min(120, int((req.duration_hours * 60) / req.weeks)))
    for w in range(req.weeks):
        d = (base + timedelta(days=w * 7 + 1)).isoformat()
        db.add(
            TaskItem(
                user_id=user.id,
                title=f"Course: {req.title} (Week {w + 1}/{req.weeks})",
                kind="learning",
                scheduled_date=d,
                duration_minutes=mins_per_week,
                priority_score=7.0,
            )
        )
    db.commit()
    return {"created_tasks": req.weeks}


@router.get("/projects")
async def recommend_projects(
    goal_id: Optional[int] = None,
    focus_skills: Optional[str] = None,
    refresh: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """K19: AI-generated + curated project recommendations matched to career goal, wanted skills, and semester."""
    import hashlib

    prof = _get_profile(db, user)
    effective, _ = _verified_levels(db, user.id)
    skills = {s.id: s for s in db.query(Skill).filter(Skill.is_deleted == False).all()}
    scope = _goal_scope_and_skills(db, prof, effective, skills, goal_id=goal_id, focus_skills=focus_skills)
    projects = (
        db.query(Project)
        .filter(Project.is_deleted == False, Project.status == "Published")
        .order_by(Project.id.desc())
        .all()
    )

    branch_obj = db.get(Branch, prof.branch_id) if prof.branch_id else None
    branch_name = branch_obj.name if branch_obj else "Engineering"

    existing_out = []
    for p in projects:
        sids = p.skill_ids or []
        role_match = (not scope["active_goal_ids"]) or (p.goal_id in scope["active_goal_ids"])
        skill_hits = [sid for sid in sids if sid in scope["target_skill_ids"]]
        if scope["active_goal_id"] and not role_match and not skill_hits:
            continue
        gap_hits = [sid for sid in sids if effective.get(sid, 0) < KNOWN_LEVEL_THRESHOLD]
        existing_out.append({
            "id": p.id,
            "db_project_id": p.id,
            "title": p.title,
            "description": p.description,
            "skills_covered": [skills[sid].name for sid in sids if sid in skills],
            "difficulty": p.difficulty,
            "estimated_hours": p.estimated_hours,
            "milestones": p.milestones or [],
            "semester_guideline": p.semester_guideline,
            "why_it_fits": (
                f"Matches {', '.join(scope['goal_names']) or 'your goal'} and builds {len(skill_hits or gap_hits)} wanted skill(s)."
                if (role_match or skill_hits)
                else "Cross-role portfolio project."
            ),
            "interview_tip": f"Demo the live architecture and explain trade-offs across {', '.join(skills[sid].name for sid in sids[:2] if sid in skills)}.",
            "ai_generated": False,
            "label": AI_PROJECT_LABEL,
        })

    fp_raw = "|".join(f"{p.id}:{p.title}:{p.goal_id}" for p in projects)
    projects_fingerprint = hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()[:24]

    rec = await recommend_projects_with_ai(
        db,
        pseudonym_id=user.pseudonym_id,
        ai_enabled=prof.ai_enabled,
        semester=prof.semester,
        branch_name=branch_name,
        career_goals=scope["goal_names"],
        known_skills=scope["known_skills"],
        missing_skills=scope["target_skill_names"],
        existing_projects=existing_out,
        refresh=refresh,
        projects_fingerprint=projects_fingerprint,
    )
    merged = rec.get("projects", existing_out)

    if refresh or not db.query(AIInteractionHistory).filter(
        AIInteractionHistory.user_id == user.id, AIInteractionHistory.feature == "projects"
    ).first():
        summary_lines = "\n".join(f"- {p['title']}: {p.get('why_it_fits', '')}" for p in merged[:4])
        db.add(
            AIInteractionHistory(
                user_id=user.id,
                feature="projects",
                title=f"AI Project Recommendations ({', '.join(scope['goal_names']) or 'Career'})",
                prompt_text=f"Goal: {', '.join(scope['goal_names']) or 'General'} | Skills: {', '.join(scope['target_skill_names'])}",
                response_text=summary_lines,
                response_json=merged[:5],
                source="AI Project Mentor",
                ai_used=bool(rec.get("ai_used", False)),
            )
        )
        db.commit()

    return merged


@router.post("/projects/add-custom-milestones")
def add_custom_project_milestones(
    req: CustomProjectMilestonesReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Turn an AI-recommended project into scheduled roadmap milestone tasks."""
    milestones = req.milestones or ["Design schema & architecture", "Build core features", "Testing & demo prep"]
    base = today_ist()
    for idx, ms in enumerate(milestones):
        db.add(
            TaskItem(
                user_id=user.id,
                title=f"Project ({req.title}): {ms}",
                kind="career",
                scheduled_date=(base + timedelta(days=idx * 3 + 1)).isoformat(),
                duration_minutes=90,
                priority_score=6.8,
            )
        )
    db.commit()
    return {"created_milestones": len(milestones)}


@router.post("/projects/verify-custom")
async def verify_custom_project(
    req: CustomProjectVerifyReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """3-question check on an AI-recommended project updates matching verified skills."""
    prof = _get_profile(db, user)
    combined = " ".join(req.answers)
    res = await grade_short_answer(
        prof.ai_enabled,
        f"Explain architecture, challenges and outcomes of {req.title}",
        f"{req.description} {' '.join(req.skills_covered)}",
        combined,
        max_marks=10,
    )
    if res["passed"] and req.skills_covered:
        all_skills = db.query(Skill).filter(Skill.is_deleted == False).all()
        by_lower = {s.name.lower(): s.id for s in all_skills}
        for s_name in req.skills_covered:
            sid = by_lower.get(s_name.strip().lower())
            if not sid:
                continue
            st = db.query(StudentSkillState).filter(
                StudentSkillState.user_id == user.id, StudentSkillState.skill_id == sid
            ).first()
            if not st:
                st = StudentSkillState(user_id=user.id, skill_id=sid, claimed_level=2)
                db.add(st)
            st.verified_level = max(st.verified_level or 0, 3)
        db.commit()
    return {**res, "skills_upgraded": res["passed"]}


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
