"""Weekly scheduler (feature 14). Greedy and deterministic: for each day, repeatedly place the best
remaining item (priority x exam-shift factor) until the day's plannable minutes are used."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from planner import config as C
from planner.buffer import split_day
from planner.exam_shift import day_factor, exam_days_for, final_exam_days
from planner.models import PlannedTask, WorkItem


def week_days(week_start: date) -> list[date]:
    return [week_start + timedelta(days=i) for i in range(7)]


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _chunk(remaining: int, day_left: int) -> int:
    if remaining <= 0 or day_left <= 0:
        return 0
    size = min(remaining, C.SESSION_MAX_MINUTES, day_left)
    size = (size // C.DAY_SLOT_MINUTES) * C.DAY_SLOT_MINUTES
    if size < C.SESSION_MIN_MINUTES and remaining > size and remaining >= C.SESSION_MIN_MINUTES:
        return 0  # not enough room left today for a useful block
    if size < C.DAY_SLOT_MINUTES:
        # a short tail (e.g. 10 minutes of a 45 minute job) is allowed only when it is what is left
        return remaining if remaining <= day_left and remaining > 0 else 0
    return size


def schedule(
    items: list[WorkItem],
    capacities: dict[date, int],
    today: date | None = None,
) -> list[PlannedTask]:
    """items must already carry .priority. capacities: total study minutes per day (buffer is taken out here).
    Days before `today` are not planned. Items are copied, the inputs are not changed."""
    today = today or min(capacities)
    work = [replace(it) for it in items]
    exams = exam_days_for(work)
    finals = final_exam_days(work)
    plan: list[PlannedTask] = []

    for day in sorted(capacities):
        if day < today:
            continue
        plannable, buffer_min = split_day(capacities[day])
        left = plannable
        used_today: dict[str, int] = {}
        guard = 0
        while left >= C.DAY_SLOT_MINUTES and guard < 200:
            guard += 1
            best, best_score = None, 0.0
            for it in work:
                if it.minutes <= 0:
                    continue
                f = day_factor(it, day, exams, finals)
                if f <= 0:
                    continue
                score = max(it.priority, 0.01) * f
                score *= C.SECOND_BLOCK_PENALTY ** used_today.get(it.item_id, 0)
                if score > best_score or (score == best_score and best is not None and it.item_id < best.item_id):
                    best, best_score = it, score
            if best is None:
                break
            size = _chunk(best.minutes, left)
            if size <= 0:
                # this item does not fit in what is left today; try the others by hiding it for this loop
                best_minutes = best.minutes
                best.minutes = 0
                fits = any(_chunk(o.minutes, left) > 0 and day_factor(o, day, exams, finals) > 0 for o in work if o.minutes > 0)
                best.minutes = best_minutes
                if not fits:
                    break
                used_today[best.item_id] = used_today.get(best.item_id, 0) + 2  # skip it for this day's loop
                continue
            plan.append(
                PlannedTask(
                    day=day,
                    title=best.title,
                    kind=best.kind,
                    minutes=size,
                    item_id=best.item_id,
                    subject_id=best.subject_id,
                    subject_name=best.subject_name,
                    skill_id=best.skill_id,
                    priority=best.priority,
                    link=best.link,
                    why_parts=list(best.why_parts),
                    why_summary=best.why_summary,
                    carried_over=best.carried_over,
                )
            )
            best.minutes -= size
            left -= size
            used_today[best.item_id] = used_today.get(best.item_id, 0) + 1

        if buffer_min > 0:
            plan.append(PlannedTask(day=day, title="Buffer time", kind="buffer", minutes=buffer_min))
        # whatever is still in `left` is unplanned slack; backlog.py can use it later
    return sorted(plan, key=lambda t: (t.day, t.kind == "buffer", -t.priority, t.title))


def unscheduled_minutes(items: list[WorkItem], plan: list[PlannedTask]) -> dict[str, int]:
    placed: dict[str, int] = {}
    for t in plan:
        if t.item_id:
            placed[t.item_id] = placed.get(t.item_id, 0) + t.minutes
    return {it.item_id: max(0, it.minutes - placed.get(it.item_id, 0)) for it in items if it.minutes > placed.get(it.item_id, 0)}
