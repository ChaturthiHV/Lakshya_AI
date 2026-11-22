"""Weekly and daily roadmap (feature 14): turns the student's data into WorkItems, asks planner.scheduler
to place them, and stores the result as Task rows. All numbers come from planner/config.py."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.contracts.profile_contract import ProfileDTO
from app.core.config import today_local
from app.models.planning.roadmap import RoadmapSetting
from app.models.planning.task import Task
from planner import config as C
from planner.allocation import allocate
from planner.buffer import round_down, split_day
from planner.exam_shift import shift_summary
from planner.explain import explain_item
from planner.min_plan import apply_min_plan
from planner.models import PlannedTask, WorkItem
from planner.priority import apply_priority
from planner.scheduler import monday_of, schedule, week_days


@dataclass
class GenerationResult:
    tasks_created: int = 0
    notes: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ settings
def get_setting(db: Session, user_id: uuid.UUID) -> RoadmapSetting:
    s = db.get(RoadmapSetting, user_id)
    if s is None:
        s = RoadmapSetting(user_id=user_id, min_plan=False)
        db.add(s)
        db.commit()
    return s


# ------------------------------------------------------------------ capacity
def capacities_for(db: Session, user_id: uuid.UUID, profile: ProfileDTO, week_start: date, today: date) -> dict[date, int]:
    """Study minutes per day from today on. Today's done work and kept backlog placements are taken out."""
    if not profile.weekly_hours:
        return {}
    per_day = round_down(profile.weekly_hours * 60 / 7)
    caps = {d: per_day for d in week_days(week_start) if d >= today}
    kept = db.scalars(
        select(Task).where(Task.user_id == user_id, Task.day >= max(today, week_start), Task.day <= week_start + timedelta(days=6), Task.kind != "buffer")
    )
    for t in kept:
        keeps = (t.status in ("done", "partly") and t.day == today) or (t.status == "pending" and t.carried_over > 0)
        if keeps and t.day in caps:
            caps[t.day] = max(0, caps[t.day] - t.minutes)
    return caps


def slack_after(db: Session, user_id: uuid.UUID, profile: ProfileDTO, week_start: date, today: date) -> tuple[dict[date, int], dict[date, int]]:
    """(buffer minutes per day, unplanned free minutes per day) from today on, for backlog placement."""
    if not profile.weekly_hours:
        return {}, {}
    per_day = round_down(profile.weekly_hours * 60 / 7)
    rows = list(db.scalars(select(Task).where(Task.user_id == user_id, Task.day >= max(today, week_start), Task.day <= week_start + timedelta(days=6))))
    buffer: dict[date, int] = {}
    free: dict[date, int] = {}
    for d in week_days(week_start):
        if d < today:
            continue
        mine = [t for t in rows if t.day == d and t.status != "missed"]
        buf = sum(t.minutes for t in mine if t.kind == "buffer")
        used = sum(t.minutes for t in mine if t.kind != "buffer")
        buffer[d] = buf
        free[d] = max(0, per_day - used - buf)
    return buffer, free


# ------------------------------------------------------------------ work items
def _fraction(score: float | None, max_marks: int | None) -> float | None:
    if score is None or not max_marks:
        return None
    return max(0.0, min(1.0, score / max_marks))


def _subject_items(db: Session, user_id: uuid.UUID, profile: ProfileDTO, levels: dict[str, int], today: date) -> list[WorkItem]:
    from app.services.academics import public as academics
    from app.services.learning import public as learning
    from app.services.planning import public as planning

    items: list[WorkItem] = []
    for s in academics.get_subjects(db, user_id):
        dates = [d for d in (s.exam_date, s.internal_date, s.assignment_date) if d and d >= today]
        final = s.exam_date if s.exam_date and s.exam_date >= today else None
        if final is None and profile.branch and profile.semester:
            final = planning.get_calendar_exam_date(db, profile.branch, profile.semester, today)
        nxt = min(dates + ([final] if final else []), default=None)
        fracs = [
            f
            for f in (
                _fraction(s.internal_score, planning.get_max_marks(db, s.scheme_year, "internal")),
                _fraction(s.assignment_score, planning.get_max_marks(db, s.scheme_year, "assignment")),
            )
            if f is not None
        ]
        lvl = int(round(sum(levels.get(k, 0) for k in s.skill_ids) / len(s.skill_ids))) if s.skill_ids else 0
        link = learning.get_link_for_task(db, lvl, subject_code=s.code)
        items.append(
            WorkItem(
                item_id=f"subject:{s.subject_id}", title=f"Study {s.name}", kind="academic", minutes=0,
                subject_id=s.subject_id, subject_name=s.name, exam_date=final, next_date=nxt,
                difficulty=s.difficulty, score_fraction=sum(fracs) / len(fracs) if fracs else None,
                credits=s.credits or None,  # 0 means "not on file": leave credits out of the priority score
                link=link.as_dict() if link else None,
            )
        )
    return items


def _career_items(db: Session, user_id: uuid.UUID) -> list[WorkItem]:
    from app.services.academics import public as academics
    from app.services.learning import public as learning

    _, gap = academics.get_skill_gap(db, user_id)
    items: list[WorkItem] = []
    for g in gap:
        if g.status == "ok" or g.blocked:
            continue  # blocked skills open once their prerequisites (also in the gap list) reach the minimum level
        link = learning.get_link_for_task(db, g.current_level, skill_id=g.skill_id)
        it = WorkItem(
            item_id=f"skill:{g.skill_id}", title=f"Learn {g.name}", kind="career", minutes=0, skill_id=g.skill_id,
            subject_name="Career skills", gap_fraction=(g.target_level - g.current_level) / C.MAX_LEVEL,
            link=link.as_dict() if link else None,
        )
        items.append(it)
    return items


def _career_caps(db: Session, items: list[WorkItem]) -> dict[str, int]:
    """Weekly minute cap per career skill: the shortest known course length, never more than the weekly maximum."""
    from app.services.learning import public as learning

    durations = learning.get_skill_durations(db, [i.skill_id for i in items if i.skill_id])
    return {i.item_id: min(C.CAREER_SKILL_MAX_WEEK_MINUTES, durations.get(i.skill_id or "", C.CAREER_SKILL_MAX_WEEK_MINUTES)) for i in items}


def _carried_counts(db: Session, user_id: uuid.UUID, week_start: date) -> dict[str, int]:
    out: dict[str, int] = {}
    rows = db.scalars(select(Task).where(Task.user_id == user_id, Task.day >= week_start, Task.day <= week_start + timedelta(days=6), Task.status == "missed"))
    for t in rows:
        key = f"subject:{t.subject_id}" if t.subject_id else f"skill:{t.skill_id}"
        out[key] = min(C.BACKLOG_MAX_CARRY, out.get(key, 0) + 1)
    return out


# ------------------------------------------------------------------ generation
def generate_week(db: Session, user_id: uuid.UUID, week_start: date, today: date | None = None) -> GenerationResult:
    from app.services.student import public as student

    today = today or today_local()
    week_start = monday_of(week_start)
    result = GenerationResult()
    profile = student.get_profile(db, user_id)

    # Pending work from today on is rebuilt. Done, partly and missed tasks are history; backlog placements stay.
    db.execute(
        delete(Task).where(
            Task.user_id == user_id, Task.status == "pending", Task.day >= max(today, week_start),
            Task.day <= week_start + timedelta(days=6), Task.carried_over == 0,
        )
    )
    db.execute(
        delete(Task).where(
            Task.user_id == user_id, Task.status == "pending", Task.kind == "buffer", Task.day >= max(today, week_start),
            Task.day <= week_start + timedelta(days=6),
        )
    )
    db.commit()

    caps = capacities_for(db, user_id, profile, week_start, today)
    if not caps:
        result.notes.append("Set your weekly study hours in your profile to get a plan.")
        return result

    levels = student.get_skill_levels(db, user_id)
    academic = _subject_items(db, user_id, profile, levels, today) if profile.branch and profile.semester else []
    career = _career_items(db, user_id) if profile.career_goal_id else []
    if not academic:
        result.notes.append("Choose your branch and semester (and import subjects) to get subject tasks.")
    if profile.career_goal_id and not career:
        result.notes.append("No open skill gaps to plan: either you meet every target or the goal has no skills yet.")

    pool = sum(split_day(m)[0] for m in caps.values())
    exam_soon = any(i.next_date and 0 <= (i.next_date - today).days <= C.EXAM_WINDOW_DAYS for i in academic)
    if academic and career:
        share = C.ACADEMIC_SHARE_EXAM_WINDOW if exam_soon else C.ACADEMIC_SHARE_DEFAULT
    else:
        share = 1.0 if academic else 0.0
    carried = _carried_counts(db, user_id, week_start)
    for it in academic + career:
        it.carried_over = carried.get(it.item_id, 0)

    apply_priority(academic, today)
    apply_priority(career, today)
    career = sorted(career, key=lambda i: (-i.priority, i.item_id))[: C.MAX_CAREER_SKILLS_PER_WEEK]

    for it, minutes in allocate(int(pool * share), {i.item_id: i.priority + 0.05 for i in academic}).items():
        next(i for i in academic if i.item_id == it).minutes = minutes
    career_alloc = allocate(
        pool - int(pool * share) if academic else pool,
        {i.item_id: i.priority + 0.05 for i in career},
        _career_caps(db, career),
    )
    for it, minutes in career_alloc.items():
        next(i for i in career if i.item_id == it).minutes = minutes

    items = [i for i in academic + career if i.minutes > 0]
    for i in items:
        i.why_summary, i.why_parts = explain_item(i, today)
    result.notes += shift_summary(items, today)[:3]

    planned = schedule(items, caps, today)
    if get_setting(db, user_id).min_plan:
        planned = apply_min_plan(planned)
        result.notes.append("Minimum plan mode is on: only the essential tasks are shown.")
    result.tasks_created = persist(db, user_id, planned)
    s = get_setting(db, user_id)
    from app.models.student.user import utcnow

    s.last_generated_at = utcnow()
    db.commit()
    return result


def persist(db: Session, user_id: uuid.UUID, planned: list[PlannedTask]) -> int:
    for t in planned:
        if t.kind == "buffer":
            why = {"summary": "Free time kept in every day so a missed task has somewhere to go.", "parts": [{"label": "Buffer share", "value": f"{int(C.BUFFER_FRACTION * 100)}% of the day"}]}
        else:
            why = {"summary": t.why_summary, "parts": [{"label": a, "value": b} for a, b in t.why_parts]}
        db.add(
            Task(
                user_id=user_id, day=t.day, title=t.title, subject_id=t.subject_id, subject_name=t.subject_name, skill_id=t.skill_id,
                kind=t.kind, minutes=t.minutes, priority=t.priority, link=t.link, why=why, carried_over=t.carried_over,
            )
        )
    db.commit()
    return len(planned)


def invalidate_future_plan(db: Session, user_id: uuid.UUID, today: date | None = None) -> None:
    """Drop pending tasks from today on (profile, scores or levels changed). The next roadmap view rebuilds them."""
    today = today or today_local()
    db.execute(delete(Task).where(Task.user_id == user_id, Task.status == "pending", Task.day >= today))
    db.commit()


# ------------------------------------------------------------------ reading
def _needs_generation(db: Session, user_id: uuid.UUID, week_start: date, today: date) -> bool:
    end = week_start + timedelta(days=6)
    if end < today:
        return False
    first = max(today, week_start)
    return db.scalar(select(Task.task_id).where(Task.user_id == user_id, Task.day >= first, Task.day <= end).limit(1)) is None


def week_view(db: Session, user_id: uuid.UUID, start: date | None) -> dict:
    today = today_local()
    week_start = monday_of(start or today)
    notes: list[str] = []
    if _needs_generation(db, user_id, week_start, today):
        notes = generate_week(db, user_id, week_start, today).notes
    end = week_start + timedelta(days=6)
    rows = list(
        db.scalars(select(Task).where(Task.user_id == user_id, Task.day >= week_start, Task.day <= end).order_by(Task.day, Task.kind == "buffer", Task.priority.desc(), Task.title))
    )
    days = []
    for d in week_days(week_start):
        days.append(
            {
                "date": d.isoformat(),
                "tasks": [
                    {"task_id": t.task_id, "title": t.title, "subject_name": t.subject_name, "kind": t.kind, "minutes": t.minutes, "status": t.status, "link": t.link}
                    for t in rows
                    if t.day == d
                ],
            }
        )
    return {
        "week_start": week_start.isoformat(),
        "buffer_minutes": sum(t.minutes for t in rows if t.kind == "buffer" and t.status == "pending"),
        "min_plan": get_setting(db, user_id).min_plan,
        "notes": notes,
        "days": days,
    }
