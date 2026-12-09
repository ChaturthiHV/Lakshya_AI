"""Fill every empty stretch of the student's day, so the 24 hour wheel has no gaps.

Filled slots are suggestions worked out each time the day is opened. They are not saved: the moment the student drags one
(or keeps it) it becomes a normal task. Real tasks, classes, sleep and meals always come first.
"""
from __future__ import annotations

from typing import Optional

from .topic_key import topic_key

MIN_STUDY = 20  # anything shorter is just a breather
CLASS_BREAK_ONLY = 30  # a gap this short between classes stays a break
GENERIC_SKILLS = ["Aptitude practice", "Coding practice", "Communication practice", "Reading and current affairs"]


def _gaps(covered: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out, cur = [], 0
    for s, e in sorted(covered):
        if s > cur:
            out.append((cur, min(s, 1440)))
        cur = max(cur, e)
    if cur < 1440:
        out.append((cur, 1440))
    return [(a, b) for a, b in out if b > a]


def _sessions(start: int, end: int, session: int, rest: int) -> list[tuple[int, int, bool]]:
    """Cut a gap into (start, end, is_break) pieces that cover it completely."""
    out: list[tuple[int, int, bool]] = []
    cur = start
    while cur < end:
        stop = min(cur + session, end)
        if end - stop < rest + MIN_STUDY:  # what would be left is too small for another session: this one takes it
            out.append((cur, end, False))
            break
        out.append((cur, stop, False))
        if rest:
            out.append((stop, stop + rest, True))
        cur = stop + rest
    return out


def fill_day(
    blocks: list,
    academics: list[str],
    skills: list[str],
    day_number: int,
    session_minutes: int = 60,
    break_minutes: int = 15,
    unwell: bool = False,
    avoid: Optional[list[str]] = None,
) -> list[dict]:
    """blocks: the day's TimeBlocks (fixed things and tasks). Returns the filler pieces for everything they do not cover.

    No subject or skill is suggested twice in one day, and none that the day already has a task for (`avoid`: titles of
    the day's tasks). When every subject and skill is used up, the rest of the slot is left as free time."""
    # a holiday banner does not occupy time; the late-night "still awake" stretch is left as it is
    covered = [(b.start_min, b.end_min) for b in blocks if b.layer != "L5_calendar" or not (b.meta or {}).get("non_blocking")]
    classes = [(b.start_min, b.end_min) for b in blocks if b.layer == "L4_classes"]
    first_class: Optional[int] = min((s for s, _ in classes), default=None)
    last_class: Optional[int] = max((e for _, e in classes), default=None)
    skills = skills or GENERIC_SKILLS
    pools = [("academic", academics), ("skill", skills)] if academics else [("skill", skills)]
    taken = {topic_key(a) for a in (avoid or [])}
    turn = day_number % len(pools)
    out: list[dict] = []

    def add(s: int, e: int, kind: str, title: str, why: str) -> None:
        out.append({"start_min": s, "end_min": e, "title": title, "fill_kind": kind, "why": why})

    def study(s: int, e: int, why: str) -> None:
        nonlocal turn
        # next pool in turn that still has a topic the day has not used; rotate through the pool starting from today's offset
        for step in range(len(pools)):
            i = (turn + step) % len(pools)
            kind, pool = pools[i]
            for j in range(len(pool)):
                title = pool[(day_number + j) % len(pool)]
                if topic_key(title) not in taken:
                    taken.add(topic_key(title))
                    add(s, e, kind, title, why)
                    turn = i + 1
                    return
        add(s, e, "break", "Free time", "Everything for today is already planned")

    for a, b in _gaps(covered):
        in_college = first_class is not None and a >= first_class and b <= last_class
        if unwell:
            add(a, b, "break", "Rest", "You are unwell today")
        elif b - a < MIN_STUDY or (in_college and b - a <= CLASS_BREAK_ONLY):
            add(a, b, "break", "Break", "Between classes" if in_college else "Short breather")
        else:
            why = "Break between classes" if in_college else "Free slot"
            for s, e, is_break in _sessions(a, b, max(MIN_STUDY, session_minutes), max(0, break_minutes)):
                if is_break:
                    add(s, e, "break", "Break", "Between study sessions")
                else:
                    study(s, e, why)
    return out
