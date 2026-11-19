"""Splits a pool of minutes between items by weight. Pure function, shared by the roadmap service and the simulation."""
from __future__ import annotations

from planner import config as C


def allocate(pool: int, weights: dict[str, float], caps: dict[str, int] | None = None) -> dict[str, int]:
    """Split `pool` minutes by weight in 15 minute units. A share smaller than one session is dropped and
    its minutes go to the others. `caps` limits an item's minutes (the surplus is not given to others)."""
    active = {k: w for k, w in weights.items() if w > 0}
    units = pool // C.DAY_SLOT_MINUTES
    while active and units > 0:
        total = sum(active.values())
        raw = {k: units * w / total for k, w in active.items()}
        alloc = {k: int(v) for k, v in raw.items()}
        left = units - sum(alloc.values())
        for k in sorted(active, key=lambda k: (-(raw[k] - alloc[k]), k))[:left]:
            alloc[k] += 1
        if caps:
            alloc = {k: min(v, caps.get(k, 10**9) // C.DAY_SLOT_MINUTES) for k, v in alloc.items()}
        small = {k: v for k, v in alloc.items() if v * C.DAY_SLOT_MINUTES < C.SESSION_MIN_MINUTES}
        if not small:
            return {k: v * C.DAY_SLOT_MINUTES for k, v in alloc.items()}
        del active[min(small, key=lambda k: (small[k], k))]
    return {}
