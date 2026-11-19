"""Buffer time (feature 24): a share of every day stays free so a missed task has somewhere to go."""
from __future__ import annotations

from planner import config as C


def round_down(minutes: float, step: int = C.DAY_SLOT_MINUTES) -> int:
    return int(minutes // step) * step


def buffer_for_day(day_minutes: int) -> int:
    if day_minutes < C.BUFFER_MIN_DAY_MINUTES:
        return 0
    return round_down(day_minutes * C.BUFFER_FRACTION)


def split_day(day_minutes: int) -> tuple[int, int]:
    """(plannable minutes, buffer minutes)"""
    buf = buffer_for_day(day_minutes)
    return day_minutes - buf, buf
