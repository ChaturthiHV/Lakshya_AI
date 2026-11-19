"""Priority score (feature 21). Pure function: same inputs, same score."""
from __future__ import annotations

from datetime import date

from planner import config as C
from planner.models import WorkItem


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def exam_urgency(exam_date: date | None, today: date) -> float | None:
    """1.0 on the exam day, falling to 0 at the horizon. None when there is no exam date."""
    if exam_date is None:
        return None
    days = (exam_date - today).days
    if days < 0:
        return 0.0  # already over
    return _clamp(1 - days / C.EXAM_URGENCY_HORIZON_DAYS)


def weakness(item: WorkItem) -> float | None:
    """Higher when scores are low or the student finds the subject hard. None when neither is known."""
    parts = []
    if item.score_fraction is not None:
        parts.append(1 - _clamp(item.score_fraction))
    if item.difficulty is not None:
        parts.append(_clamp((item.difficulty - 1) / 4))
    return sum(parts) / len(parts) if parts else None


def components(item: WorkItem, today: date) -> dict[str, float | None]:
    return {
        "exam": exam_urgency(item.next_date or item.exam_date, today),
        "weakness": weakness(item),
        "credits": _clamp((item.credits or 0) / C.MAX_CREDITS) if item.credits is not None else None,
        "gap": _clamp(item.gap_fraction) if item.gap_fraction is not None else None,
        "backlog": _clamp(item.carried_over / C.BACKLOG_MAX_CARRY) if item.carried_over else None,
    }


_WEIGHTS = {
    "exam": C.W_EXAM_URGENCY,
    "weakness": C.W_WEAKNESS,
    "credits": C.W_CREDITS,
    "gap": C.W_GAP,
    "backlog": C.W_BACKLOG,
}


def priority_score(item: WorkItem, today: date) -> float:
    """Weighted sum over the components that are known. Unknown components are left out and the
    remaining weights are rescaled, so missing data neither helps nor hurts an item."""
    comps = components(item, today)
    used = {k: v for k, v in comps.items() if v is not None}
    total_w = sum(_WEIGHTS[k] for k in used)
    if total_w == 0:
        return 0.0
    return round(sum(_WEIGHTS[k] * v for k, v in used.items()) / total_w, 4)


def apply_priority(items: list[WorkItem], today: date) -> list[WorkItem]:
    for it in items:
        it.priority = priority_score(it, today)
    return sorted(items, key=lambda i: (-i.priority, i.item_id))
