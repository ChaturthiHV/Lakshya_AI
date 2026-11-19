"""Exam-aware shifting (feature 28): before an exam, the exam subject gets most of the minutes and
work for other subjects (and career tasks) moves away from those days. Pure functions on WorkItems."""
from __future__ import annotations

from datetime import date, timedelta

from planner import config as C
from planner.models import WorkItem


def exam_days_for(items: list[WorkItem]) -> dict[str, date]:
    """subject_id -> nearest exam, internal test or assignment date (drives the pre-exam shift)."""
    out: dict[str, date] = {}
    for it in items:
        d = it.next_date or it.exam_date
        if it.kind == "academic" and it.subject_id and d:
            if it.subject_id not in out or d < out[it.subject_id]:
                out[it.subject_id] = d
    return out


def final_exam_days(items: list[WorkItem]) -> dict[str, date]:
    """subject_id -> final semester exam date (nothing is planned for the subject after it)."""
    out: dict[str, date] = {}
    for it in items:
        if it.kind == "academic" and it.subject_id and it.exam_date:
            if it.subject_id not in out or it.exam_date < out[it.subject_id]:
                out[it.subject_id] = it.exam_date
    return out


def in_shift_window(day: date, exam: date) -> bool:
    return exam - timedelta(days=C.EXAM_SHIFT_DAYS) <= day <= exam


def day_factor(item: WorkItem, day: date, exams: dict[str, date], finals: dict[str, date] | None = None) -> float:
    """Multiplier on an item's priority for a given day. 0 means do not place it on that day."""
    finals = finals if finals is not None else exams
    if item.kind == "academic" and item.subject_id in finals and day > finals[item.subject_id]:
        return 0.0
    factor = 1.0
    for subject_id, exam in exams.items():
        if not in_shift_window(day, exam):
            continue
        if item.kind == "academic" and item.subject_id == subject_id:
            factor = max(factor, 1.0 + C.EXAM_SHIFT_SUBJECT_SHARE * 3)  # strongly favoured
        else:
            factor = min(factor, 1.0 - C.EXAM_SHIFT_SUBJECT_SHARE)  # pushed away, never fully excluded
    return max(factor, 0.0)


def shift_summary(items: list[WorkItem], today: date) -> list[str]:
    """Plain sentences for the plan banner."""
    notes = []
    for subject_id, exam in sorted(exam_days_for(items).items(), key=lambda kv: kv[1]):
        if exam >= today:
            name = next((i.subject_name for i in items if i.subject_id == subject_id), subject_id)
            start = max(today, exam - timedelta(days=C.EXAM_SHIFT_DAYS))
            notes.append(f"{name}: extra study from {start.isoformat()} to {exam.isoformat()}.")
    return notes
