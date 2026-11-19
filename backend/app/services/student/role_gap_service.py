"""Role-specific gap (feature 84): saved JD skills against the student's current levels."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.student.jd_analysis import JDAnalysis
from app.models.student.profile import SkillLevel
from planner import config as C


def role_gap(db: Session, analysis: JDAnalysis) -> dict:
    levels = {r.skill_id: r.level for r in db.scalars(select(SkillLevel).where(SkillLevel.user_id == analysis.user_id))}
    out: dict[str, list[dict]] = {"must_have": [], "good_to_have": [], "covered": []}
    for s in analysis.skills or []:
        ref = {"skill_id": s["skill_id"], "name": s["name"]}
        if levels.get(s["skill_id"], 0) >= C.ROLE_GAP_COVERED_LEVEL:
            out["covered"].append(ref)
        elif s["importance"] == "must":
            out["must_have"].append(ref)
        else:
            out["good_to_have"].append(ref)
    return out
