"""Minimum plan mode (feature 23): keep only the essentials when the student is overloaded or ill."""
from __future__ import annotations

from planner import config as C
from planner.models import PlannedTask


def apply_min_plan(tasks: list[PlannedTask]) -> list[PlannedTask]:
    """Keep the highest-priority tasks up to MIN_PLAN_FRACTION of the planned minutes.
    Career tasks below MIN_PLAN_KEEP_CAREER_ABOVE are dropped first. Buffer tasks are kept."""
    buffers = [t for t in tasks if t.kind == "buffer"]
    work = [t for t in tasks if t.kind != "buffer"]
    budget = int(sum(t.minutes for t in work) * C.MIN_PLAN_FRACTION)

    eligible = [t for t in work if t.kind == "academic" or t.priority >= C.MIN_PLAN_KEEP_CAREER_ABOVE]
    ranked = sorted(eligible, key=lambda t: (-t.priority, t.day))
    kept: list[PlannedTask] = []
    used = 0
    for t in ranked:
        if used + t.minutes > budget:
            continue
        kept.append(t)
        used += t.minutes
    kept_ids = {id(t) for t in kept}
    out = [t for t in tasks if t.kind == "buffer" or id(t) in kept_ids]
    return sorted(out, key=lambda t: (t.day, t.kind == "buffer", -t.priority))
