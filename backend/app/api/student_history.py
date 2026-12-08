"""Student AI & Quiz History API: view all AI explanations, flashcards, chats, recommendations, and quiz scores."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import get_current_user
from ..models import (
    AIInteractionHistory,
    QuizAttempt,
    Skill,
    StarredItem,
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
    module_id: Optional[int] = None,
    skill_id: Optional[int] = None,
    limit: int = 60,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return student's stored AI interactions and quiz attempts with scores and skill ranks."""
    cap = max(1, min(200, limit))

    ai_q = db.query(AIInteractionHistory).filter(
        AIInteractionHistory.user_id == user.id, AIInteractionHistory.feature != "translate"  # removed feature
    )
    if feature and feature != "ALL":
        ai_q = ai_q.filter(AIInteractionHistory.feature == feature)
    if subject_id:
        ai_q = ai_q.filter(AIInteractionHistory.subject_id == subject_id)
    if module_id:
        ai_q = ai_q.filter(AIInteractionHistory.module_id == module_id)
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
    if module_id:
        quiz_q = quiz_q.filter(QuizAttempt.module_id == module_id)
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
        db.query(AIInteractionHistory).filter(
            AIInteractionHistory.user_id == user.id, AIInteractionHistory.feature != "translate"
        ).count()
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


@router.delete("")
def clear_history(
    feature: Optional[str] = None,
    subject_id: Optional[int] = None,
    module_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete many history entries at once ("clear all").

    ``feature`` is ALL/None for everything, ``quiz`` for quiz attempts only, or any AI feature
    (explain, doubt_chat, flashcards). Narrow with subject_id / module_id (e.g. one chapter).
    Starred items are stored separately and are never removed here.
    """
    deleted_ai = 0
    deleted_quiz = 0
    if feature != "quiz":
        q = db.query(AIInteractionHistory).filter(AIInteractionHistory.user_id == user.id)
        if feature and feature != "ALL":
            q = q.filter(AIInteractionHistory.feature == feature)
        if subject_id:
            q = q.filter(AIInteractionHistory.subject_id == subject_id)
        if module_id:
            q = q.filter(AIInteractionHistory.module_id == module_id)
        deleted_ai = q.delete(synchronize_session=False)
    if not feature or feature in ("ALL", "quiz"):
        q = db.query(QuizAttempt).filter(QuizAttempt.user_id == user.id)
        if subject_id:
            q = q.filter(QuizAttempt.subject_id == subject_id)
        if module_id:
            q = q.filter(QuizAttempt.module_id == module_id)
        deleted_quiz = q.delete(synchronize_session=False)
    db.commit()
    return {"deleted": deleted_ai + deleted_quiz, "ai": deleted_ai, "quizzes": deleted_quiz}


# ---------------------------------------------------------------- Starred items

STAR_TYPES = {"doubt", "quiz_question", "flashcard", "course", "project"}


class StarToggleReq(BaseModel):
    item_type: str
    ref_key: str = Field(min_length=1, max_length=300)
    subject_id: Optional[int] = None
    module_id: Optional[int] = None
    title: str = Field(default="", max_length=300)
    payload: dict[str, Any] = Field(default_factory=dict)


def _star_out(r: StarredItem, subjects_map: dict, modules_map: dict) -> dict:
    return {
        "id": r.id,
        "item_type": r.item_type,
        "ref_key": r.ref_key,
        "subject_id": r.subject_id,
        "subject_label": subjects_map.get(r.subject_id) if r.subject_id else None,
        "module_id": r.module_id,
        "module_label": modules_map.get(r.module_id) if r.module_id else None,
        "title": r.title,
        "payload": r.payload or {},
        "created_at": r.created_at.isoformat(),
    }


@router.get("/starred")
def list_starred(
    item_type: Optional[str] = None,
    subject_id: Optional[int] = None,
    module_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(StarredItem).filter(StarredItem.user_id == user.id)
    if item_type and item_type != "ALL":
        q = q.filter(StarredItem.item_type == item_type)
    if subject_id:
        q = q.filter(StarredItem.subject_id == subject_id)
    if module_id:
        q = q.filter(StarredItem.module_id == module_id)
    rows = q.order_by(StarredItem.created_at.desc()).limit(500).all()
    from ..models import Module

    subjects_map = {s.id: f"{s.code} · {s.name}" for s in db.query(Subject).all()}
    modules_map = {m.id: f"Ch {m.module_number}: {m.title}" for m in db.query(Module).all()}
    return {"items": [_star_out(r, subjects_map, modules_map) for r in rows]}


@router.get("/starred/keys")
def starred_keys(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """ref_key -> starred id for the current user, so the UI can show which stars are filled."""
    rows = db.query(StarredItem.ref_key, StarredItem.id).filter(StarredItem.user_id == user.id).all()
    return {"keys": {k: i for k, i in rows}}


@router.post("/starred/toggle")
def toggle_starred(
    req: StarToggleReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Star the item if it is not starred yet, otherwise un-star it."""
    if req.item_type not in STAR_TYPES:
        raise HTTPException(status_code=422, detail="item_type must be doubt, quiz_question, flashcard, course or project")
    existing = db.query(StarredItem).filter(
        StarredItem.user_id == user.id, StarredItem.ref_key == req.ref_key
    ).first()
    if existing:
        db.delete(existing)
        db.commit()
        return {"starred": False, "id": None, "ref_key": req.ref_key}
    row = StarredItem(
        user_id=user.id,
        item_type=req.item_type,
        ref_key=req.ref_key,
        subject_id=req.subject_id,
        module_id=req.module_id,
        title=req.title[:300],
        payload=req.payload,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"starred": True, "id": row.id, "ref_key": req.ref_key}


@router.delete("/starred/{star_id}")
def delete_starred(
    star_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(StarredItem).filter(StarredItem.id == star_id, StarredItem.user_id == user.id).first()
    if row:
        db.delete(row)
        db.commit()
    return {"deleted": True}
