"""Backlog redistribution (feature 22): missed work goes into the free time left this week, buffer first.
Pure function: takes the missed work and the free slots, returns placements and what did not fit."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from planner import config as C
from planner.models import PlannedTask, SlackSlot


@dataclass
class MissedWork:
    title: str
    kind: str
    minutes: int
    subject_id: str | None = None
    subject_name: str = ""
    skill_id: str | None = None
    link: dict | None = None
    priority: float = 0.0
    carried_over: int = 0


@dataclass
class BacklogResult:
    placed: list[PlannedTask] = field(default_factory=list)
    overflow: list[MissedWork] = field(default_factory=list)  # carry to next week
    buffer_used: dict[date, int] = field(default_factory=dict)  # minutes taken out of each day's buffer
    flagged: list[MissedWork] = field(default_factory=list)  # carried too many times: tell the student


def redistribute(missed: list[MissedWork], buffer_slots: list[SlackSlot], free_slots: list[SlackSlot]) -> BacklogResult:
    """Highest priority first. Earlier days first, buffer minutes before other free minutes.
    A job may be split across days; each piece is at least DAY_SLOT_MINUTES."""
    res = BacklogResult()
    buffers = {s.day: s.minutes for s in buffer_slots}
    free = {s.day: s.minutes for s in free_slots}
    order = sorted(missed, key=lambda m: (-m.priority, m.title))

    for m in order:
        if m.carried_over >= C.BACKLOG_MAX_CARRY:
            res.flagged.append(m)
        remaining = m.minutes
        for pool, is_buffer in ((buffers, True), (free, False)):
            for day in sorted(pool):
                if remaining < C.DAY_SLOT_MINUTES:
                    break
                avail = (pool[day] // C.DAY_SLOT_MINUTES) * C.DAY_SLOT_MINUTES
                if avail < C.DAY_SLOT_MINUTES:
                    continue
                take = min(avail, remaining, C.SESSION_MAX_MINUTES)
                take = (take // C.DAY_SLOT_MINUTES) * C.DAY_SLOT_MINUTES
                if take <= 0:
                    continue
                pool[day] -= take
                remaining -= take
                if is_buffer:
                    res.buffer_used[day] = res.buffer_used.get(day, 0) + take
                res.placed.append(
                    PlannedTask(
                        day=day,
                        title=m.title,
                        kind=m.kind,
                        minutes=take,
                        subject_id=m.subject_id,
                        subject_name=m.subject_name,
                        skill_id=m.skill_id,
                        priority=m.priority,
                        link=m.link,
                        carried_over=m.carried_over + 1,
                    )
                )
        if remaining >= C.DAY_SLOT_MINUTES:
            res.overflow.append(
                MissedWork(m.title, m.kind, remaining, m.subject_id, m.subject_name, m.skill_id, m.link, m.priority, m.carried_over + 1)
            )
    res.placed.sort(key=lambda t: (t.day, -t.priority))
    return res
