"""Risk status (feature 50). Rule-based and explainable: every status comes with its reasons."""
from __future__ import annotations

from dataclasses import dataclass, field

from planner import config as C


@dataclass
class RiskInputs:
    planned_tasks: int  # tasks due so far this window (buffer excluded)
    completed_tasks: int  # done, and half credit is NOT given to partly
    partly_tasks: int = 0
    missed_streak_days: int = 0
    attendance_alerts: int = 0
    days_to_nearest_exam: int | None = None
    exam_prep_fraction: float | None = None  # completed / planned minutes for subjects with a near exam


@dataclass
class RiskResult:
    status: str
    reasons: list[str] = field(default_factory=list)


def completion_rate(planned: int, completed: int, partly: int = 0) -> float | None:
    if planned <= 0:
        return None
    return min(1.0, (completed + 0.5 * partly) / planned)


def assess(inp: RiskInputs) -> RiskResult:
    level = 0  # 0 on track, 1 at risk, 2 critical
    reasons: list[str] = []

    rate = completion_rate(inp.planned_tasks, inp.completed_tasks, inp.partly_tasks)
    if rate is not None and inp.planned_tasks >= C.RISK_MIN_PLANNED_TASKS:
        if rate < C.RISK_COMPLETION_CRITICAL:
            level = max(level, 2)
            reasons.append(f"You completed {round(rate * 100)}% of your planned tasks recently.")
        elif rate < C.RISK_COMPLETION_AT_RISK:
            level = max(level, 1)
            reasons.append(f"You completed {round(rate * 100)}% of your planned tasks recently.")

    if inp.missed_streak_days >= C.RISK_MISSED_STREAK_CRITICAL:
        level = max(level, 2)
        reasons.append(f"Tasks were missed on {inp.missed_streak_days} days in a row.")
    elif inp.missed_streak_days >= C.RISK_MISSED_STREAK_AT_RISK:
        level = max(level, 1)
        reasons.append(f"Tasks were missed on {inp.missed_streak_days} days in a row.")

    if inp.attendance_alerts:
        level = max(level, 1)
        reasons.append(
            f"Attendance is below {int(C.ATTENDANCE_THRESHOLD)}% in {inp.attendance_alerts} subject"
            f"{'s' if inp.attendance_alerts != 1 else ''}."
        )

    if (
        inp.days_to_nearest_exam is not None
        and 0 <= inp.days_to_nearest_exam <= C.RISK_EXAM_DAYS
        and inp.exam_prep_fraction is not None
        and inp.exam_prep_fraction < C.RISK_EXAM_LOW_PREP
    ):
        level = max(level, 1)
        reasons.append(
            f"An exam is {inp.days_to_nearest_exam} day{'s' if inp.days_to_nearest_exam != 1 else ''} away and "
            f"only {round(inp.exam_prep_fraction * 100)}% of its planned study is done."
        )

    return RiskResult(["On Track", "At Risk", "Critical"][level], reasons)
