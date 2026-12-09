"""One rule for the whole day wheel: no block sits on another.

Editing a block postpones or prepones its neighbours. Classes, exams, busy events and finished tasks are walls.
frontend/src/dayFlow.js is the same algorithm for the live drag preview: change both together.
"""
from typing import Any, Optional

TOUCH = 5  # blocks this close count as back to back


def _forward(start: int, dur: int, walls: list[tuple[int, int]]) -> int:
    for a, b in sorted(walls):
        if start < b and a < start + dur:
            start = b
    return start


def _backward(end: int, dur: int, walls: list[tuple[int, int]]) -> int:
    for a, b in sorted(walls, reverse=True):
        if end - dur < b and a < end:
            end = a
    return end


def reflow(
    items: dict[Any, tuple[int, int]], key: Any, new_s: int, new_e: int, walls: list[tuple[int, int]], floor: int = 0
) -> Optional[dict[Any, tuple[int, int]]]:
    """New (start, end) of every movable item after `key` becomes new_s..new_e. None if the day has no room."""
    old_s, old_e = items[key]
    dur = new_e - new_s
    moving = dur == old_e - old_s and new_s != old_s
    pivot = new_s + new_e if moving else old_s + old_e
    others = sorted((k for k in items if k != key), key=lambda k: items[k])
    # a block that ends at midnight has nothing after it: everything else is preponed
    after = [k for k in others if sum(items[k]) >= pivot and new_e < 1440]
    before = [k for k in others if k not in after][::-1]

    # shrinking: whatever was back to back with the edge that moved follows it, so no hole opens
    want = dict(items)
    if new_e < old_e and not moving:
        edge, cursor = old_e, new_e
        for k in after:
            s, e = items[k]
            # upcoming tasks come all the way up to it; meals and travel only follow when back to back
            task = isinstance(k, int)
            if (s - edge > TOUCH and not task) or any(w < s and v > cursor for w, v in walls):
                break
            at = cursor if task else s - (old_e - new_e)
            edge, want[k], cursor = e, (at, at + e - s), at + e - s
    if new_s > old_s and not moving:
        edge = old_s
        for k in before:
            s, e = items[k]
            if edge - e > TOUCH:
                break
            edge, want[k] = s, (s + (new_s - old_s), e + (new_s - old_s))

    def attempt(s: int, jump: bool) -> tuple[dict, int, int]:
        out = {key: (s, s + dur)}
        late = early = 0
        cur = s + dur
        for k in after:
            a, b = want[k]
            d = b - a
            first = max(a, cur)
            at = _forward(first, d, walls)
            if at != first and not jump:
                late = max(late, first + d - min(w for w, v in walls if v > first))
                at = first
            late = max(late, at + d - 1440)
            out[k], cur = (at, at + d), at + d
        cur = s
        for k in before:
            a, b = want[k]
            d = b - a
            first = min(b, cur)
            end = _backward(first, d, walls)
            if end != first and not jump:
                early = max(early, max(v for w, v in walls if w < first) - (first - d))
                end = first
            early = max(early, floor - (end - d))
            out[k], cur = (end - d, end), end - d
        return out, late, early

    # the edited block itself never rests on a wall
    start = new_s
    for a, b in sorted(walls):
        if start < b and a < start + dur:
            start = a - dur if start + start + dur <= a + b else b
    start = max(floor, min(1440 - dur, start))
    for jump in (False, True):
        s = start
        for _ in range(8):
            out, late, early = attempt(s, jump)
            clear = _forward(s, dur, walls) == s and floor <= s <= 1440 - dur
            if not late and not early and clear:
                return out
            if late and early:
                break
            s += early - late
    return None


def _nearest(want: int, dur: int, taken: list[tuple[int, int]], floor: int) -> Optional[int]:
    """Free start closest to `want`."""
    edges = [want, floor, 1440 - dur] + [b for _, b in taken] + [a - dur for a, _ in taken]
    free = [s for s in edges if floor <= s <= 1440 - dur and all(s + dur <= a or s >= b for a, b in taken)]
    return min(free, key=lambda s: abs(s - want)) if free else None


def fit(items: dict[Any, tuple[int, int]], key: Any, new_s: int, new_e: int, walls: list[tuple[int, int]], floor: int = 0) -> Optional[dict[Any, tuple[int, int]]]:
    """reflow(), and when neighbours cannot simply slide, use any other free gap of the day."""
    out = reflow(items, key, new_s, new_e, walls, floor)
    if out:
        return out
    taken, out = list(walls), {}
    for k in [key] + sorted((k for k in items if k != key), key=lambda k: items[k]):
        s, e = (new_s, new_e) if k == key else items[k]
        at = _nearest(s, e - s, taken, floor)
        if at is None:
            return None
        out[k] = (at, at + e - s)
        taken.append(out[k])
    return out


def untangle(blocks: list[Any]) -> None:
    """Repair a saved routine whose meals / bath / travel already overlap: the earlier one is preponed."""
    movable = [b for b in blocks if (b.layer == "L2_routine" and b.title != "Wake up") or b.layer == "L3_travel"]
    limit = 1440
    for b in sorted(movable, key=lambda b: (b.start_min, b.end_min), reverse=True):
        dur = b.end_min - b.start_min
        end = min(b.end_min, limit)
        if end - dur < 0:
            continue
        b.start_min, b.end_min = end - dur, end
        limit = b.start_min
