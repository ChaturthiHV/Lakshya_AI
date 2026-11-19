"""Goal feasibility check (feature 12). Uses REAL durations from the learning module's curated data;
a skill with no duration on file is reported as unknown, never guessed."""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.contracts.academics_contract import GapItemDTO
from planner import config as C


def check(db: Session, gap: list[GapItemDTO], weekly_hours: float | None, target: date, today: date) -> dict:
    from app.services.learning import public as learning

    if target <= today:
        return {"feasible": False, "required_hours": None, "available_hours": 0, "message": "Pick a date in the future."}
    open_items = [g for g in gap if g.status != "ok"]
    if not open_items:
        return {"feasible": True, "required_hours": 0, "available_hours": None, "message": "You already meet every target level."}
    if not weekly_hours:
        return {"feasible": None, "required_hours": None, "available_hours": None, "message": "Set your weekly study hours in your profile to check this."}

    minutes = learning.get_skill_durations(db, [g.skill_id for g in open_items])
    known = [g for g in open_items if minutes.get(g.skill_id)]
    unknown = [g for g in open_items if not minutes.get(g.skill_id)]
    required = round(sum(minutes[g.skill_id] for g in known) / 60, 1)

    weeks = (target - today).days / 7
    career_share = 1 - C.ACADEMIC_SHARE_DEFAULT  # named assumption in planner/config.py
    available = round(weeks * weekly_hours * career_share, 1)

    note = ""
    if unknown:
        note = f" {len(unknown)} skill(s) have no course or link duration on file, so they are not counted."
    if not known:
        return {"feasible": None, "required_hours": None, "available_hours": available,
                "message": "No course durations are on file for your gap skills yet, so this cannot be estimated." + note}
    if required > available:
        return {"feasible": False, "required_hours": required, "available_hours": available,
                "message": "The courses on file need more time than you have by that date." + note}
    return {"feasible": True if not unknown else None, "required_hours": required, "available_hours": available,
            "message": ("The courses on file fit in your available time." if not unknown else "The counted courses fit, but the estimate is incomplete.") + note}
