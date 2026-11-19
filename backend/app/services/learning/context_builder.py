"""Builds the only data the Gemini copilot may see (feature 53).

Rules, enforced by tests/learning/test_context_builder.py:
- the student is identified by the pseudonym id only;
- no name, email or USN, and no free text that the student typed except the chat message itself, which is
  scrubbed of those three values before it leaves the server.
"""
from __future__ import annotations

import re
import uuid

from sqlalchemy.orm import Session

from app.core.config import today_local
from app.models.student.user import User
from app.services.academics import public as academics
from app.services.planning import public as planning
from app.services.student import public as student

LEVEL_NAMES = ("none", "beginner", "developing", "competent", "proficient")


def build_context(db: Session, user_id: uuid.UUID) -> dict:
    today = today_local()
    p = student.get_profile(db, user_id)
    levels = student.get_skill_levels(db, user_id)
    goal_name, gap = academics.get_skill_gap(db, user_id)
    tasks = planning.get_tasks_for_day(db, user_id, today)
    risk = planning.get_risk(db, user_id, today)
    subjects = academics.get_subjects(db, user_id)
    return {
        "student_id": p.pseudonym_id,
        "today": today.isoformat(),
        "branch": p.branch,
        "semester": p.semester,
        "weekly_study_hours": p.weekly_hours,
        "career_goal": goal_name or None,
        "skill_gaps": [
            {"skill": g.name, "level": LEVEL_NAMES[g.current_level], "target": LEVEL_NAMES[g.target_level], "status": g.status, "blocked_by": g.blocked_by}
            for g in gap
            if g.status != "ok"
        ][:15],
        "todays_tasks": [{"title": t.title, "kind": t.kind, "minutes": t.minutes, "status": t.status} for t in tasks if t.kind != "buffer"],
        "risk_status": risk.status,
        "risk_reasons": risk.reasons,
        "attendance_alerts": [
            {"subject": a["subject_name"], "percentage": a["percentage"], "classes_needed": a["classes_needed"]}
            for a in academics.get_attendance_alerts(db, user_id)
        ],
        "upcoming_exams": sorted(
            [{"subject": s.name, "date": s.exam_date.isoformat()} for s in subjects if s.exam_date and s.exam_date >= today],
            key=lambda e: e["date"],
        ),
    }


def scrub(text: str, user: User) -> str:
    """Remove the student's own name parts, email and USN from text that will be sent to Gemini."""
    out = text
    secrets = [user.email, user.usn or "", *[w for w in re.split(r"\s+", user.name) if len(w) >= 3]]
    for s in sorted({s for s in secrets if s}, key=len, reverse=True):
        out = re.sub(re.escape(s), "[removed]", out, flags=re.IGNORECASE)
    return out
