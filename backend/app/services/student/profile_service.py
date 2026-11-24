import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.student.profile import SkillLevel, StudentProfile
from app.models.student.user import User
from app.schemas.student.profile import ProfileIn


class ProfileError(Exception):
    pass


def _new_pseudonym() -> str:
    return "S-" + secrets.token_hex(5)  # random, not derived from the user id, name, email or USN


def ensure_profile(db: Session, user: User) -> StudentProfile:
    profile = db.get(StudentProfile, user.id)
    if profile:
        return profile
    for _ in range(5):
        profile = StudentProfile(user_id=user.id, interests=[], pseudonym_id=_new_pseudonym())
        db.add(profile)
        try:
            db.commit()
            return profile
        except IntegrityError:
            db.rollback()
            if db.get(StudentProfile, user.id):
                return db.get(StudentProfile, user.id)
    raise RuntimeError("Could not create a profile.")


def _goal_ids(profile: StudentProfile) -> list[str]:
    ids = list(profile.career_goal_ids or [])
    if not ids and profile.career_goal_id:  # a profile saved before multiple goals existed
        ids = [profile.career_goal_id]
    return ids


def profile_dict(profile: StudentProfile, user: User) -> dict:
    return {
        "branch": profile.branch,
        "semester": profile.semester,
        "interests": list(profile.interests or []),
        "weekly_hours": profile.weekly_hours,
        "career_goal_id": profile.career_goal_id,
        "career_goal_ids": _goal_ids(profile),
        "skill_ids": list(profile.skill_ids or []),
        "pseudonym_id": profile.pseudonym_id,
        "gemini_allowed": user.gemini_allowed,
    }


def update_profile(db: Session, user: User, data: ProfileIn) -> StudentProfile:
    from app.services.academics import public as academics  # lazy: academics.public imports student.public

    if data.branch and not academics.branch_exists(db, data.branch):
        raise ProfileError("That branch is not available yet. Its data has not been imported.")
    for goal_id in data.career_goal_ids or []:
        if not academics.goal_exists(db, goal_id, data.branch):
            raise ProfileError("That career goal is not available for the selected branch.")
    if data.skill_ids:
        known = academics.get_skill_names(db, data.skill_ids)
        if any(s not in known for s in data.skill_ids):
            raise ProfileError("One of the selected skills is not in the skill list.")

    profile = ensure_profile(db, user)
    plan_inputs_changed = (
        profile.branch != data.branch
        or profile.semester != data.semester
        or profile.weekly_hours != data.weekly_hours
        or profile.career_goal_id != data.career_goal_id
        or _goal_ids(profile) != list(data.career_goal_ids or [])
    )
    profile.branch = data.branch
    profile.semester = data.semester
    profile.interests = data.interests
    profile.weekly_hours = data.weekly_hours
    profile.career_goal_id = data.career_goal_id
    profile.career_goal_ids = list(data.career_goal_ids or [])
    profile.skill_ids = data.skill_ids
    db.add(profile)
    db.commit()

    if plan_inputs_changed:
        from app.services.planning import public as planning

        planning.invalidate_future_plan(db, user.id)  # the next roadmap view rebuilds it
    return profile


def skill_levels_for(db: Session, user: User) -> list[dict]:
    """Stored levels, limited to the goal's skills when a goal is set. Names come from academics."""
    from app.services.academics import public as academics

    profile = ensure_profile(db, user)
    rows = {r.skill_id: r.level for r in db.scalars(select(SkillLevel).where(SkillLevel.user_id == user.id))}
    if profile.career_goal_id:
        wanted = [g.skill_id for g in academics.get_goal_skills(db, profile.career_goal_id)]
        rows = {k: v for k, v in rows.items() if k in wanted}
    names = academics.get_skill_names(db, list(rows))
    return [{"skill_id": k, "name": names.get(k, k), "level": v} for k, v in sorted(rows.items(), key=lambda kv: names.get(kv[0], kv[0]))]
