"""Student AI & Quiz History API: view all AI explanations, flashcards, chats, recommendations, and quiz scores."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import get_current_user
from ..models import (
    AIInteractionHistory,
    QuizAttempt,
    Skill,
    StudentSkillState,
    Subject,
    User,
)

router = APIRouter(prefix="/api/student/history", tags=["student-history"])


@router.get("")
def get_student_history(
    feature: Optional[str] = None,
    quiz_type: Optional[str] = None,
    subject_id: Optional[int] = None,
    skill_id: Optional[int] = None,
    limit: int = 60,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return student's stored AI interactions and quiz attempts with scores and skill ranks."""
    cap = max(1, min(200, limit))

    ai_q = db.query(AIInteractionHistory).filter(AIInteractionHistory.user_id == user.id)
    if feature and feature != "ALL":
        ai_q = ai_q.filter(AIInteractionHistory.feature == feature)
    if subject_id:
        ai_q = ai_q.filter(AIInteractionHistory.subject_id == subject_id)
    if skill_id:
        ai_q = ai_q.filter(AIInteractionHistory.skill_id == skill_id)
    ai_rows = ai_q.order_by(AIInteractionHistory.created_at.desc()).limit(cap).all()

    quiz_q = db.query(QuizAttempt).filter(
        QuizAttempt.user_id == user.id, QuizAttempt.status == "completed"
    )
    if quiz_type and quiz_type != "ALL":
        quiz_q = quiz_q.filter(QuizAttempt.quiz_type == quiz_type)
    if subject_id:
        quiz_q = quiz_q.filter(QuizAttempt.subject_id == subject_id)
    if skill_id:
        quiz_q = quiz_q.filter(QuizAttempt.skill_id == skill_id)
    quiz_rows = quiz_q.order_by(QuizAttempt.completed_at.desc(), QuizAttempt.created_at.desc()).limit(cap).all()

    subjects_map = {s.id: f"{s.code} · {s.name}" for s in db.query(Subject).all()}
    skills_map = {s.id: s.name for s in db.query(Skill).all()}

    all_completed = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user.id, QuizAttempt.status == "completed")
        .all()
    )
    chapter_quizzes = [q for q in all_completed if q.quiz_type == "chapter_quiz"]
    skill_quizzes = [q for q in all_completed if q.quiz_type == "skill_diagnostic"]
    avg_chapter_pct = (
        round(sum(q.accuracy_pct for q in chapter_quizzes) / len(chapter_quizzes), 1)
        if chapter_quizzes
        else None
    )
    verified_skills_count = (
        db.query(StudentSkillState)
        .filter(StudentSkillState.user_id == user.id, StudentSkillState.verified_level != None)
        .count()
    )
    total_ai_count = (
        db.query(AIInteractionHistory).filter(AIInteractionHistory.user_id == user.id).count()
    )

    return {
        "stats": {
            "total_ai_interactions": total_ai_count,
            "total_quizzes": len(all_completed),
            "chapter_quizzes_count": len(chapter_quizzes),
            "skill_quizzes_count": len(skill_quizzes),
            "avg_chapter_accuracy": avg_chapter_pct,
            "verified_skills_count": verified_skills_count,
        },
        "ai_history": [
            {
                "id": r.id,
                "feature": r.feature,
                "title": r.title,
                "prompt_text": r.prompt_text,
                "response_text": r.response_text,
                "response_json": r.response_json,
                "source": r.source,
                "ai_used": r.ai_used,
                "subject_id": r.subject_id,
                "subject_label": subjects_map.get(r.subject_id) if r.subject_id else None,
                "module_id": r.module_id,
                "skill_id": r.skill_id,
                "skill_name": skills_map.get(r.skill_id) if r.skill_id else None,
                "created_at": r.created_at.isoformat(),
            }
            for r in ai_rows
        ],
        "quiz_history": [
            {
                "id": q.id,
                "quiz_type": q.quiz_type,
                "title": q.title,
                "source": q.source,
                "score": q.score,
                "total": q.total,
                "accuracy_pct": q.accuracy_pct,
                "assigned_tier": q.assigned_tier,
                "tier_breakdown": q.tier_breakdown,
                "weak_topics": q.weak_topics or [],
                "subject_id": q.subject_id,
                "subject_label": subjects_map.get(q.subject_id) if q.subject_id else None,
                "module_id": q.module_id,
                "skill_id": q.skill_id,
                "skill_name": skills_map.get(q.skill_id) if q.skill_id else None,
                "completed_at": (q.completed_at or q.created_at).isoformat(),
            }
            for q in quiz_rows
        ],
    }


@router.get("/quiz/{attempt_id}")
def get_quiz_attempt_detail(
    attempt_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return full question-by-question review for a completed quiz attempt."""
    q = db.query(QuizAttempt).filter(
        QuizAttempt.id == attempt_id, QuizAttempt.user_id == user.id
    ).first()
    if not q:
        raise HTTPException(status_code=404, detail="Quiz attempt not found")
    return {
        "id": q.id,
        "quiz_type": q.quiz_type,
        "title": q.title,
        "source": q.source,
        "score": q.score,
        "total": q.total,
        "accuracy_pct": q.accuracy_pct,
        "assigned_tier": q.assigned_tier,
        "tier_breakdown": q.tier_breakdown,
        "weak_topics": q.weak_topics or [],
        "details": q.details_json or [],
        "completed_at": (q.completed_at or q.created_at).isoformat(),
    }


@router.delete("/ai/{entry_id}")
def delete_ai_history_entry(
    entry_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(AIInteractionHistory).filter(
        AIInteractionHistory.id == entry_id, AIInteractionHistory.user_id == user.id
    ).first()
    if row:
        db.delete(row)
        db.commit()
    return {"deleted": True}


@router.delete("/quiz/{attempt_id}")
def delete_quiz_history_entry(
    attempt_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(QuizAttempt).filter(
        QuizAttempt.id == attempt_id, QuizAttempt.user_id == user.id
    ).first()
    if row:
        db.delete(row)
        db.commit()
    return {"deleted": True}
