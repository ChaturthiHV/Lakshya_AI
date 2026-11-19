"""'Why this task' (feature 51): turns the score components into plain sentences. No invented reasons:
a part is shown only when its input exists."""
from __future__ import annotations

from datetime import date

from planner.models import WorkItem
from planner.priority import components


def explain_item(item: WorkItem, today: date) -> tuple[str, list[tuple[str, str]]]:
    comps = components(item, today)
    parts: list[tuple[str, str]] = []
    reasons: list[str] = []

    nxt = item.next_date or item.exam_date
    if nxt is not None:
        days = (nxt - today).days
        if days >= 0:
            parts.append(("Next exam or test in", f"{days} day{'s' if days != 1 else ''} ({nxt.isoformat()})"))
            if comps["exam"] and comps["exam"] >= 0.5:
                reasons.append("an exam is close")
    if item.score_fraction is not None:
        parts.append(("Your score so far", f"{round(item.score_fraction * 100)}%"))
        if item.score_fraction < 0.5:
            reasons.append("your score so far is low")
    if item.difficulty is not None:
        parts.append(("Difficulty you set", f"{item.difficulty} of 5"))
        if item.difficulty >= 4:
            reasons.append("you rated it hard")
    if item.gap_fraction is not None:
        parts.append(("Skill gap", f"{round(item.gap_fraction * 100)}% of the way to your target"))
        reasons.append("it closes a gap for your career goal")
    if item.carried_over:
        parts.append(("Moved from earlier", f"{item.carried_over} time{'s' if item.carried_over != 1 else ''}"))
        reasons.append("it was missed earlier")
    parts.append(("Priority score", f"{item.priority:.2f} (0 to 1)"))

    if reasons:
        summary = "Scheduled because " + ", ".join(reasons[:-1]) + (" and " if len(reasons) > 1 else "") + reasons[-1] + "."
    else:
        summary = "Scheduled to keep your weekly plan balanced. No exam date or score was available for it."
    return summary, parts
