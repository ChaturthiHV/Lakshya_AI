"""Subject-to-career skill mapping (feature 11) and the skill catalog."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.academics.career_goal import CareerGoal, CareerGoalSkill
from app.models.academics.skill import Skill, SubjectSkill
from app.contracts.academics_contract import GoalSkillDTO


def skill_catalog(db: Session) -> list[tuple[str, str]]:
    return [(s.skill_id, s.name) for s in db.scalars(select(Skill).order_by(Skill.name))]


def skill_names(db: Session, ids: list[str]) -> dict[str, str]:
    if not ids:
        return {}
    return {s.skill_id: s.name for s in db.scalars(select(Skill).where(Skill.skill_id.in_(ids)))}


def goal_skills(db: Session, goal_id: str) -> list[GoalSkillDTO]:
    rows = db.execute(
        select(CareerGoalSkill, Skill)
        .join(Skill, Skill.skill_id == CareerGoalSkill.skill_id)
        .where(CareerGoalSkill.goal_id == goal_id)
        .order_by(CareerGoalSkill.importance, Skill.name)
    ).all()
    return [GoalSkillDTO(g.skill_id, s.name, g.target_level, g.importance) for g, s in rows]


def skills_for_subjects(db: Session, subject_ids: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {sid: [] for sid in subject_ids}
    if not subject_ids:
        return out
    for m in db.scalars(select(SubjectSkill).where(SubjectSkill.subject_id.in_(subject_ids))):
        out[m.subject_id].append(m.skill_id)
    return out


def goal_available(db: Session, goal_id: str, branch: str | None) -> bool:
    goal = db.get(CareerGoal, goal_id)
    if goal is None:
        return False
    codes = [c.strip().upper() for c in (goal.branches or "*").split("|") if c.strip()]
    return "*" in codes or branch is None or branch.upper() in codes


def goals_for_branch(db: Session, branch: str | None) -> list[CareerGoal]:
    out = []
    for g in db.scalars(select(CareerGoal).order_by(CareerGoal.name)):
        codes = [c.strip().upper() for c in (g.branches or "*").split("|") if c.strip()]
        if "*" in codes or not branch or branch.upper() in codes:
            out.append(g)
    return out
