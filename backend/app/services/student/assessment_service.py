import random
import uuid
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.student.assessment import AssessmentAttempt, AssessmentQuestion
from app.models.student.profile import SkillLevel
from app.models.student.user import User, utcnow
from app.schemas.student.assessment import SubmitIn
from app.services.student.level_calculator import compute_level

QUESTIONS_PER_SKILL = 3  # named assumption: short enough to finish in one sitting


class AssessmentError(Exception):
    pass


def build_quiz(db: Session, user: User, goal_id: str) -> dict:
    from app.services.academics import public as academics

    goal_skills = academics.get_goal_skills(db, goal_id)
    if not goal_skills:
        raise AssessmentError("This career goal has no skills yet.")
    skill_ids = [g.skill_id for g in goal_skills]
    names = {g.skill_id: g.name for g in goal_skills}

    by_skill: dict[str, list[AssessmentQuestion]] = defaultdict(list)
    for q in db.scalars(select(AssessmentQuestion).where(AssessmentQuestion.skill_id.in_(skill_ids))):
        by_skill[q.skill_id].append(q)

    rng = random.Random()
    chosen: list[AssessmentQuestion] = []
    for sid in skill_ids:
        pool = sorted(by_skill.get(sid, []), key=lambda q: q.question_id)
        chosen += rng.sample(pool, min(QUESTIONS_PER_SKILL, len(pool)))

    attempt = AssessmentAttempt(
        user_id=user.id, goal_id=goal_id, question_ids=[q.question_id for q in chosen], skill_ids=skill_ids
    )
    db.add(attempt)
    db.commit()
    return {
        "attempt_id": attempt.id,
        "questions": [
            {
                "question_id": q.question_id,
                "skill_id": q.skill_id,
                "skill_name": names.get(q.skill_id, q.skill_id),
                "question": q.question,
                "options": {"a": q.option_a, "b": q.option_b, "c": q.option_c, "d": q.option_d},
            }
            for q in chosen
        ],
        "skills": [{"skill_id": s, "name": names[s]} for s in skill_ids],
    }


def submit(db: Session, user: User, data: SubmitIn) -> dict:
    attempt = db.get(AssessmentAttempt, data.attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise AssessmentError("This assessment was not found.")
    if attempt.submitted_at is not None:
        raise AssessmentError("This assessment was already submitted. Start a new one to retake it.")

    asked = set(attempt.question_ids)
    given = {a.question_id: a.option for a in data.answers}
    if not set(given) <= asked:
        raise AssessmentError("Some answers do not belong to this assessment.")
    ratings = {r.skill_id: r.rating for r in data.self_ratings}
    if not set(ratings) <= set(attempt.skill_ids):
        raise AssessmentError("Some ratings are for skills that are not part of this assessment.")

    questions = {q.question_id: q for q in db.scalars(select(AssessmentQuestion).where(AssessmentQuestion.question_id.in_(asked)))}
    correct: dict[str, int] = defaultdict(int)
    total: dict[str, int] = defaultdict(int)
    for qid in asked:
        q = questions.get(qid)
        if q is None:
            continue
        total[q.skill_id] += 1
        if given.get(qid) == q.correct_option:
            correct[q.skill_id] += 1

    from app.services.academics import public as academics

    names = academics.get_skill_names(db, list(attempt.skill_ids))
    levels = []
    for sid in attempt.skill_ids:
        lvl = compute_level(correct[sid], total[sid], ratings.get(sid))
        levels.append({"skill_id": sid, "name": names.get(sid, sid), "level": lvl})
        row = db.get(SkillLevel, (user.id, sid))
        if row is None:
            db.add(SkillLevel(user_id=user.id, skill_id=sid, level=lvl))
        else:
            row.level = lvl

    n_total = sum(total.values())
    score = round(100 * sum(correct.values()) / n_total, 1) if n_total else None
    attempt.submitted_at = utcnow()
    attempt.score = score
    attempt.levels = levels
    db.commit()

    from app.services.planning import public as planning

    planning.invalidate_future_plan(db, user.id)  # levels changed, so the plan should be rebuilt
    return {"score": score, "levels": levels}


def list_attempts(db: Session, user: User) -> list[dict]:
    rows = db.scalars(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.user_id == user.id, AssessmentAttempt.submitted_at.is_not(None))
        .order_by(AssessmentAttempt.submitted_at.desc())
        .limit(50)
    )
    return [
        {
            "attempt_id": a.id,
            "goal_id": a.goal_id,
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            "score": a.score,
        }
        for a in rows
    ]
