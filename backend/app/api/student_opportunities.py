"""Free courses, projects and internships: ONE AI-updated feed per kind.

Career goal and skills are not two lists: the server keeps one pool, the AI adds new finds every hour, and each student
gets the 20 that fit their career goal(s) and the skills they still need. Picking a goal or skills on screen narrows the same list.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.database import get_db
from ..core.security import get_current_user
from ..models import User
from ..services import opportunities_feed as feed

router = APIRouter(prefix="/api/student/opportunities", tags=["student-opportunities"])


def _reason(m: dict) -> str:
    if m["skills"] and m["goals"]:
        return f"Builds {', '.join(m['skills'][:3])} for your goal: {m['goals'][0]}"
    if m["skills"]:
        return f"Builds {', '.join(m['skills'][:3])}, which you still need"
    if m["goals"]:
        return f"Fits your goal: {m['goals'][0]}"
    return ""


def _row(r, m: dict) -> dict:
    return {
        "recommended": bool(m["skills"] or m["goals"]), "reason": _reason(m),
        "id": r.id, "kind": r.kind, "title": r.title, "provider": r.provider, "url": r.url, "description": r.description,
        "skills": r.skills or [], "level": r.level, "duration": r.duration, "location": r.location, "stipend": r.stipend,
        "deadline": r.deadline, "hours": r.hours,
        "verified_at": r.link_verified_at.isoformat() if r.link_verified_at else None,
        "matched_skills": m["skills"], "matched_goals": m["goals"],
    }


@router.get("")
def list_opportunities(
    kind: str,
    background: BackgroundTasks,
    goal_id: Optional[int] = None,
    focus_skills: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if kind not in feed.KINDS:
        raise HTTPException(status_code=400, detail="kind must be course, project or job")

    picked = [s.strip() for s in focus_skills.split(",") if s.strip()][:12]
    explicit = bool(goal_id or picked)
    if explicit:  # chosen on screen
        goals, goal_skills = feed.goal_skill_names(db, goal_id) if goal_id else ([], [])
        skills = picked or goal_skills
    else:  # default: this student's own career goals + the skills they are still missing for them
        goals, skills = feed.student_focus(db, user.id)

    try:
        feed.ensure_starter_items(db, kind)  # an empty list never makes the student wait on the AI
    except Exception:
        db.rollback()
    ai_ready = feed.sources_ready(kind)  # AI search OR (internships/jobs) the job APIs, which need no key
    stale = feed.is_stale(db, kind)  # per kind: an empty Internships list is stale even when Courses just updated
    refreshing = feed.is_running(kind)
    items = feed.list_items(db, kind, goals, skills, strict=explicit)
    none = {"skills": [], "goals": []}
    matches = [feed.explain_match(r, goals, skills) if (goals or skills) else none for r in items]
    matched_n = sum(1 for m in matches if m["skills"] or m["goals"])

    if ai_ready and not refreshing:
        MIN_MATCH = 8  # fewer goal/skill matches than this: search for THIS student's goals now, not the shared pool's
        if (goals or skills) and matched_n < MIN_MATCH and feed.focus_cooldown_ok([f"{kind}"] + goals, skills, minutes=10):
            background.add_task(feed.refresh_all_background, goals or None, skills or None, True, [kind])
            refreshing = True
        elif stale:
            background.add_task(feed.refresh_all_background, None, None, False, [kind])  # only this page's kind: faster
            refreshing = True
        elif len(items) < feed.TARGET and feed.focus_cooldown_ok([f"fill:{kind}"], []):
            background.add_task(feed.refresh_all_background, None, None, True, [kind])  # fewer than 20 to show: top up now
            refreshing = True

    lu = feed.last_updated(db, kind)
    return {
        "kind": kind, "target": feed.TARGET, "count": len(items), "items": [_row(r, m) for r, m in zip(items, matches)],
        "focus": {"goals": goals, "skills": skills[:12], "chosen_on_screen": explicit},
        "updated_at": lu.isoformat() if lu else None, "refreshing": refreshing, "ai_configured": ai_ready,
    }


_last_manual: dict[str, datetime] = {}
COOLDOWN_SECONDS = 45  # per kind; a friendly message instead of a hard 429


@router.post("/refresh")
async def refresh_now(
    background: BackgroundTasks,
    kind: Optional[str] = None,
    goal_id: Optional[int] = None,
    focus_skills: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if kind and kind not in feed.KINDS:
        raise HTTPException(status_code=400, detail="kind must be course, project or job")
    if not feed.sources_ready(kind):
        raise HTTPException(status_code=400, detail="AI search is not set up on the server (GEMINI_API_KEY).")
    if feed.is_running(kind):
        return {"started": False, "message": "A refresh is already running. New items appear here as they arrive."}
    now = datetime.now(timezone.utc)
    last = _last_manual.get(f"{user.id}:{kind or 'all'}")
    if last and (now - last).total_seconds() < COOLDOWN_SECONDS:
        wait = int(COOLDOWN_SECONDS - (now - last).total_seconds()) + 1
        return {"started": False, "message": f"Just refreshed. You can refresh again in {wait} seconds."}
    _last_manual[f"{user.id}:{kind or 'all'}"] = now
    picked = [x.strip() for x in focus_skills.split(",") if x.strip()][:12]
    if goal_id or picked:
        goals, goal_skills = feed.goal_skill_names(db, goal_id) if goal_id else ([], [])
        skills = picked or goal_skills
    else:
        goals, skills = feed.student_focus(db, user.id)  # the student's OWN career goals
    background.add_task(feed.refresh_all_background, goals or None, skills or None, True, [kind] if kind else None)
    return {"started": True, "message": "Looking for new ones. Items appear as soon as they are found."}
