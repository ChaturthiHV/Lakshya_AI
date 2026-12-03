"""Pure-Python deterministic scheduler, priority engine, feasibility checker, and rescheduler.

Zero FastAPI or SQLAlchemy imports so it can be unit-tested standalone or reused in notebooks.
All dates and times operate in Indian Standard Time (Asia/Kolkata).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any, Optional
from zoneinfo import ZoneInfo

from dateutil.parser import isoparse

from .calendar_window import class_period

IST = ZoneInfo("Asia/Kolkata")


@dataclass
class PlannerConfig:
    w_urgency: float = 0.40
    w_difficulty: float = 0.20
    w_weakness: float = 0.20
    w_pending: float = 0.20
    career_urgency_weight: float = 0.45

    normal_academic_pct: int = 60
    normal_career_pct: int = 40
    exam_academic_pct: int = 75
    exam_career_pct: int = 25
    drive_academic_pct: int = 50
    drive_career_pct: int = 50

    exam_shift_days: int = 10
    drive_shift_days: int = 7
    default_buffer_minutes: int = 30
    min_study_block_minutes: int = 25
    estimate_scale_min: float = 0.7
    estimate_scale_max: float = 1.8


@dataclass
class TimeBlock:
    start_min: int  # minutes from 00:00 (0..1440)
    end_min: int
    title: str
    layer: str  # L1_sleep | L2_routine | L3_travel | L4_classes | L5_calendar | L6_life | L7_study_academic | L7_study_career | L7_buffer
    meta: dict[str, Any] = field(default_factory=dict)


def parse_date_ist(value: str | date) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return isoparse(str(value)).date()


def today_ist() -> date:
    return datetime.now(IST).date()


def hhmm_to_min(hhmm: str) -> int:
    parts = hhmm.strip().split(":")
    return int(parts[0]) * 60 + int(parts[1])


def min_to_hhmm(minutes: int) -> str:
    minutes = max(0, min(1440, minutes))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def days_until(target_date: Optional[str | date], ref_date: Optional[date] = None) -> Optional[int]:
    if not target_date:
        return None
    ref = ref_date or today_ist()
    d = parse_date_ist(target_date)
    return (d - ref).days


def compute_subject_priority(
    difficulty: str,
    internal_marks: Optional[float],
    exam_date: Optional[str | date],
    total_modules: int,
    completed_modules: int,
    weak_topics_count: int = 0,
    quiz_accuracy: Optional[float] = None,
    ref_date: Optional[date] = None,
    cfg: Optional[PlannerConfig] = None,
) -> float:
    """Compute subject priority score (0..10 scale) from urgency, difficulty, weakness, and pending modules."""
    cfg = cfg or PlannerConfig()
    diff_map = {"Easy": 1.0, "Medium": 2.0, "Hard": 3.0}
    diff_score = (diff_map.get(difficulty, 2.0) / 3.0) * 10.0

    d_left = days_until(exam_date, ref_date)
    if d_left is None or d_left < 0:
        urgency_score = 1.0 if exam_date is None else 0.0
    else:
        urgency_score = max(0.0, (1.0 - min(d_left, 30) / 30.0)) * 10.0

    if internal_marks is not None:
        marks_weak = max(0.0, min(10.0, (100.0 - float(internal_marks)) / 10.0))
    else:
        marks_weak = 5.0

    quiz_weak = (100.0 - float(quiz_accuracy)) / 10.0 if quiz_accuracy is not None else marks_weak
    topic_boost = min(2.5, weak_topics_count * 0.8)
    weakness_score = min(10.0, (marks_weak * 0.6 + quiz_weak * 0.4) + topic_boost)

    if total_modules > 0:
        pending_ratio = max(0, total_modules - completed_modules) / total_modules
        pending_score = pending_ratio * 10.0
    else:
        pending_score = 0.0

    total = (
        cfg.w_urgency * urgency_score
        + cfg.w_difficulty * diff_score
        + cfg.w_weakness * weakness_score
        + cfg.w_pending * pending_score
    )
    return round(min(10.0, max(0.0, total)), 2)


def compute_career_priority(
    drive_or_deadline: Optional[str | date],
    gap_ratio: float = 0.5,
    ref_date: Optional[date] = None,
    cfg: Optional[PlannerConfig] = None,
) -> float:
    """Registered drive or interview date raises career task priority like an exam date (X1)."""
    cfg = cfg or PlannerConfig()
    d_left = days_until(drive_or_deadline, ref_date)
    if d_left is None or d_left < 0:
        urgency = 2.0
    else:
        urgency = max(0.0, (1.0 - min(d_left, 30) / 30.0)) * 10.0
    gap_score = max(0.0, min(1.0, gap_ratio)) * 10.0
    return round(min(10.0, cfg.career_urgency_weight * urgency + (1.0 - cfg.career_urgency_weight) * gap_score + 1.5), 2)


def compute_balance_and_clash(
    exam_dates: list[str | date],
    drive_dates: list[str | date],
    ref_date: Optional[date] = None,
    cfg: Optional[PlannerConfig] = None,
) -> dict[str, Any]:
    """Determine academic/career balance ratio and detect exam-drive clash weeks (B3, B4, X2, X3)."""
    cfg = cfg or PlannerConfig()
    ref = ref_date or today_ist()

    upcoming_exams = [d for d in (days_until(x, ref) for x in exam_dates) if d is not None and d >= 0]
    upcoming_drives = [d for d in (days_until(x, ref) for x in drive_dates) if d is not None and d >= 0]

    min_exam = min(upcoming_exams) if upcoming_exams else None
    min_drive = min(upcoming_drives) if upcoming_drives else None

    clash = False
    for ed in upcoming_exams:
        for dd in upcoming_drives:
            if abs(ed - dd) <= 7 and min(ed, dd) <= 21:
                clash = True
                break
        if clash:
            break

    if clash:
        mode = "clash"
        academic_pct, career_pct = 55, 45
        note = "Exam and placement drive fall in the same week; lighter plan on both sides."
    elif min_exam is not None and min_exam <= cfg.exam_shift_days:
        mode = "exam"
        academic_pct, career_pct = cfg.exam_academic_pct, cfg.exam_career_pct
        note = f"Exam in {min_exam} days: academic share shifted up to {academic_pct}%."
    elif min_drive is not None and min_drive <= cfg.drive_shift_days:
        mode = "drive"
        academic_pct, career_pct = cfg.drive_academic_pct, cfg.drive_career_pct
        note = f"Registered drive in {min_drive} days: career share shifted up to {career_pct}%."
    else:
        mode = "normal"
        academic_pct, career_pct = cfg.normal_academic_pct, cfg.normal_career_pct
        note = f"Normal week balance: {academic_pct}% academic / {career_pct}% career."

    return {
        "mode": mode,
        "academic_pct": academic_pct,
        "career_pct": career_pct,
        "clash_warning": clash,
        "next_exam_days": min_exam,
        "next_drive_days": min_drive,
        "note": note,
    }


def merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Merge overlapping [start, end) minute intervals."""
    cleaned = sorted((max(0, s), min(1440, e)) for s, e in intervals if e > s)
    if not cleaned:
        return []
    merged = [cleaned[0]]
    for s, e in cleaned[1:]:
        ls, le = merged[-1]
        if s <= le:
            merged[-1] = (ls, max(le, e))
        else:
            merged.append((s, e))
    return merged


def subtract_intervals(base: tuple[int, int], blockers: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Return free intervals inside base after removing merged blockers."""
    bs, be = base
    free: list[tuple[int, int]] = []
    cur = bs
    for s, e in merge_intervals(blockers):
        if e <= cur:
            continue
        if s >= be:
            break
        if s > cur:
            free.append((cur, min(s, be)))
        cur = max(cur, e)
    if cur < be:
        free.append((cur, be))
    return free


def build_day_layers(
    target_date: date,
    routine: dict[str, Any],
    classes: list[dict[str, Any]],
    calendar_events: list[dict[str, Any]],
    life_events: list[dict[str, Any]],
    timetable_exceptions: list[dict[str, Any]] | None = None,
    per_day_override: dict[str, Any] | None = None,
    commute_revision: bool = True,
) -> dict[str, Any]:
    """Build all 7 layers of a day deterministically in IST (PDF A7)."""
    r = {**routine, **(per_day_override or {})}
    wake_m = hhmm_to_min(r.get("wake_time", "06:30"))
    sleep_m = hhmm_to_min(r.get("sleep_time", "22:30"))
    if sleep_m <= wake_m:
        sleep_m = 1350  # 22:30 fallback for day view; midnight crossing handled below

    blocks: list[TimeBlock] = []
    fixed_intervals: list[tuple[int, int]] = []

    # Layer 1: Sleep (crosses midnight: [0, wake_m) and [sleep_m, 1440))
    blocks.append(TimeBlock(0, wake_m, "Sleep (morning)", "L1_sleep"))
    blocks.append(TimeBlock(sleep_m, 1440, "Sleep (night)", "L1_sleep"))
    fixed_intervals.extend([(0, wake_m), (sleep_m, 1440)])

    # Layer 2: Routine (wake/bath/get ready + meals)
    bath_s = hhmm_to_min(r.get("bath_get_ready_start", "06:40"))
    bath_e = bath_s + int(r.get("bath_get_ready_mins", 35))
    bf_s = hhmm_to_min(r.get("breakfast_time", "07:15"))
    bf_e = bf_s + int(r.get("breakfast_mins", 20))
    lunch_s = hhmm_to_min(r.get("lunch_time", "13:00"))
    lunch_e = lunch_s + int(r.get("lunch_mins", 45))
    din_s = hhmm_to_min(r.get("dinner_time", "19:30"))
    din_e = din_s + int(r.get("dinner_mins", 45))

    routine_items = [
        (wake_m, min(wake_m + 10, bath_s), "Wake up"),
        (bath_s, bath_e, "Bath & get ready"),
        (bf_s, bf_e, "Breakfast"),
        (lunch_s, lunch_e, "Lunch"),
        (din_s, din_e, "Dinner"),
    ]
    for s, e, title in routine_items:
        if e > s:
            blocks.append(TimeBlock(s, e, title, "L2_routine"))
            fixed_intervals.append((s, e))

    # Check holiday/exam calendar blockers for target_date
    d_str = target_date.isoformat()
    is_holiday = False
    is_weekend = target_date.weekday() >= 5
    for ev in calendar_events:
        if ev["start_date"] <= d_str <= ev.get("end_date", ev["start_date"]):
            etype = ev.get("event_type", "other")
            if etype in ("holiday", "fest"):
                is_holiday = True
                blocks.append(TimeBlock(wake_m, sleep_m, f"Holiday: {ev['title']}", "L5_calendar", {"non_blocking": True}))
            elif etype in ("theory exam", "practical exam", "lab exam", "internal test"):
                blocks.append(TimeBlock(540, 720, f"{etype.title()}: {ev['title']}", "L5_calendar"))
                fixed_intervals.append((540, 720))

    # Layer 3 & 4: Travel and Classes (only if not holiday and not weekend, unless special working day)
    special_working = any(
        ev["start_date"] <= d_str <= ev.get("end_date", ev["start_date"]) and ev.get("event_type") == "special working day"
        for ev in calendar_events
    )
    cp_start, cp_end = class_period(calendar_events)
    in_class_period = (not cp_start or d_str >= cp_start) and (not cp_end or d_str <= cp_end)
    has_classes_today = ((not is_holiday and not is_weekend) and in_class_period) or special_working

    active_classes: list[tuple[int, int, str]] = []
    if has_classes_today:
        ex_list = [ex for ex in (timetable_exceptions or []) if ex.get("date_str") == d_str]
        cancelled_ranges = [(hhmm_to_min(x["start_time"]), hhmm_to_min(x["end_time"])) for x in ex_list if x["action"] == "cancelled"]
        for cl in classes:
            if cl.get("day_of_week") == target_date.weekday():
                cs = hhmm_to_min(cl["start_time"])
                ce = hhmm_to_min(cl["end_time"])
                if not any(abs(cs - rs) < 15 and abs(ce - re) < 15 for rs, re in cancelled_ranges):
                    active_classes.append((cs, ce, cl.get("label", "Class")))
        for ex in ex_list:
            if ex["action"] in ("extra", "swapped"):
                active_classes.append((hhmm_to_min(ex["start_time"]), hhmm_to_min(ex["end_time"]), ex["label"]))

    if active_classes:
        first_class = min(c[0] for c in active_classes)
        last_class = max(c[1] for c in active_classes)
        t_to = int(r.get("travel_to_mins", 45))
        t_from = int(r.get("travel_from_mins", 45))
        if t_to > 0:
            ts = max(wake_m, first_class - t_to - 15)
            blocks.append(TimeBlock(ts, ts + t_to, "Travel to college", "L3_travel"))
            fixed_intervals.append((ts, ts + t_to))
        for cs, ce, label in active_classes:
            blocks.append(TimeBlock(cs, ce, label, "L4_classes"))
            fixed_intervals.append((cs, ce))
        if t_from > 0:
            tf_s = last_class + 15
            lbl = "Travel home · light flashcard revision" if commute_revision else "Travel home"
            blocks.append(TimeBlock(tf_s, tf_s + t_from, lbl, "L3_travel"))
            fixed_intervals.append((tf_s, tf_s + t_from))

    # Layer 6: Life events
    for le in life_events:
        if le["start_date"] <= d_str <= le.get("end_date", le["start_date"]):
            ls = hhmm_to_min(le.get("start_time", "10:00"))
            le_m = hhmm_to_min(le.get("end_time", "18:00"))
            if le.get("kind") == "unwell":
                # Keep minimal capacity note; reduce free window
                blocks.append(TimeBlock(ls, min(le_m, sleep_m), f"Low-energy / Unwell: {le['title']}", "L6_life"))
                fixed_intervals.append((ls, min(le_m, sleep_m)))
            else:
                blocks.append(TimeBlock(ls, le_m, f"Life event: {le['title']}", "L6_life"))
                fixed_intervals.append((ls, le_m))

    # Layer 7: Free slots between wake_m and sleep_m (Health guard: never touches sleep, meals, or get-ready)
    free_slots = subtract_intervals((wake_m, sleep_m), fixed_intervals)
    total_free_mins = sum(e - s for s, e in free_slots)

    return {
        "date": d_str,
        "wake_min": wake_m,
        "sleep_min": sleep_m,
        "is_holiday": is_holiday,
        "is_weekend": is_weekend,
        "in_class_period": in_class_period,
        "class_period": {"start": cp_start, "end": cp_end},
        "has_classes": bool(active_classes),
        "fixed_blocks": sorted(blocks, key=lambda b: (b.start_min, b.end_min)),
        "free_slots": free_slots,
        "total_free_minutes": total_free_mins,
        "health_warning": total_free_mins < 60,
    }


def fill_free_slots_with_tasks(
    day_info: dict[str, Any],
    tasks: list[dict[str, Any]],
    max_study_hours: float = 4.5,
    buffer_minutes: int = 30,
    session_minutes: int = 60,
    break_minutes: int = 15,
    min_block_minutes: int = 25,
    minimum_plan_mode: bool = False,
) -> dict[str, Any]:
    """Place study tasks into free slots respecting buffer, max study hours, and health guard."""
    free_slots = list(day_info["free_slots"])
    blocks = list(day_info["fixed_blocks"])

    cap_mins = int(max_study_hours * 60)
    if minimum_plan_mode:
        cap_mins = min(cap_mins, 120)

    total_free = day_info["total_free_minutes"]
    # Health guard (PDF A7/A8): always reserve the full buffer first so free time is never filled to the brim
    reserved_buffer = min(buffer_minutes, total_free)
    usable_mins = min(cap_mins, max(0, total_free - reserved_buffer))

    ordered = sorted(
        [t for t in tasks if t.get("status") not in ("skipped",)],
        key=lambda t: (0 if t.get("pinned") else 1, -float(t.get("priority_score", 5.0))),
    )

    placed: list[dict[str, Any]] = []
    unplaced: list[dict[str, Any]] = []
    used_mins = 0

    slot_idx = 0
    cursor = free_slots[0][0] if free_slots else 0

    for task in ordered:
        dur = int(task.get("duration_minutes", session_minutes))
        if task.get("status") == "done" and task.get("start_time") and task.get("end_time"):
            s_m = hhmm_to_min(task["start_time"])
            e_m = hhmm_to_min(task["end_time"])
            layer = {"career": "L7_study_career", "learning": "L7_study_learning"}.get(task.get("kind"), "L7_study_academic")
            blocks.append(TimeBlock(s_m, e_m, task["title"], layer, {"task": task}))
            placed.append({**task, "start_time": min_to_hhmm(s_m), "end_time": min_to_hhmm(e_m)})
            continue

        if used_mins + min_block_minutes > usable_mins:
            unplaced.append(task)
            continue

        dur_to_fit = min(dur, usable_mins - used_mins)
        fitted = False
        while slot_idx < len(free_slots):
            s_start, s_end = free_slots[slot_idx]
            cursor = max(cursor, s_start)
            avail = s_end - cursor
            if avail >= min_block_minutes:
                actual_dur = min(dur_to_fit, avail)
                end_m = cursor + actual_dur
                layer = {"career": "L7_study_career", "learning": "L7_study_learning"}.get(task.get("kind"), "L7_study_academic")
                blocks.append(TimeBlock(cursor, end_m, task["title"], layer, {"task": task}))
                placed.append({**task, "start_time": min_to_hhmm(cursor), "end_time": min_to_hhmm(end_m), "duration_minutes": actual_dur})
                used_mins += actual_dur
                cursor = end_m + break_minutes
                fitted = True
                break
            slot_idx += 1
            if slot_idx < len(free_slots):
                cursor = free_slots[slot_idx][0]

        if not fitted:
            unplaced.append(task)

    # Add visible buffer block in remaining space if available
    if reserved_buffer > 0 and free_slots:
        last_s, last_e = free_slots[-1]
        buf_start = max(last_s, min(cursor, last_e - reserved_buffer))
        if last_e - buf_start >= 15:
            blocks.append(TimeBlock(buf_start, min(last_e, buf_start + reserved_buffer), "Buffer (overrun / recovery)", "L7_buffer"))

    overload_warning = len(unplaced) > 0 and day_info["total_free_minutes"] < cap_mins
    return {
        "date": day_info["date"],
        "blocks": sorted(blocks, key=lambda b: (b.start_min, b.end_min)),
        "placed_tasks": placed,
        "unplaced_tasks": unplaced,
        "used_study_minutes": used_mins,
        "reserved_buffer_minutes": reserved_buffer,
        "overload_warning": overload_warning or day_info["health_warning"],
    }


def preview_reschedule(
    event_title: str,
    start_date: date,
    days_horizon: int,
    day_builders: dict[str, dict[str, Any]],
    existing_tasks: list[dict[str, Any]],
    max_study_hours: float = 4.5,
    buffer_minutes: int = 30,
) -> dict[str, Any]:
    """Deterministic rescheduler preview (Rules 1-7 from PDF page 8)."""
    horizon_dates = [(start_date + timedelta(days=i)).isoformat() for i in range(days_horizon)]

    kept_done_or_pinned: list[dict[str, Any]] = []
    displaced_pool: list[dict[str, Any]] = []

    for task in existing_tasks:
        if task.get("status") == "done" or task.get("pinned"):
            kept_done_or_pinned.append(task)
        else:
            displaced_pool.append(task)

    # Sort displaced tasks by priority score descending + nearest hard deadline
    displaced_pool.sort(
        key=lambda t: (
            -float(t.get("priority_score", 5.0)),
            t.get("hard_deadline") or "9999-12-31",
        )
    )

    moved_tasks: list[dict[str, Any]] = []
    unfit_tasks: list[dict[str, Any]] = []
    remaining = list(displaced_pool)

    for d_str in horizon_dates:
        day_info = day_builders.get(d_str)
        if not day_info or not remaining:
            continue
        pinned_today = [t for t in kept_done_or_pinned if t.get("scheduled_date") == d_str]
        # Respect hard deadlines: do not place a task on a day past its hard_deadline
        eligible_today = [
            t for t in remaining
            if not t.get("hard_deadline") or d_str <= t["hard_deadline"]
        ]
        result = fill_free_slots_with_tasks(
            day_info,
            pinned_today + eligible_today,
            max_study_hours=max_study_hours,
            buffer_minutes=buffer_minutes,
        )
        placed_ids = {t.get("id") or t["title"] for t in result["placed_tasks"] if not t.get("pinned") and t.get("status") != "done"}
        for pt in result["placed_tasks"]:
            key = pt.get("id") or pt["title"]
            if key in placed_ids:
                orig_date = pt.get("scheduled_date")
                moved_tasks.append({
                    **pt,
                    "from_date": orig_date,
                    "to_date": d_str,
                    "moved": orig_date != d_str,
                })
        remaining = [t for t in remaining if (t.get("id") or t["title"]) not in placed_ids]

    for left in remaining:
        unfit_tasks.append({
            **left,
            "reason": (
                f"Cannot fit before hard deadline {left['hard_deadline']}"
                if left.get("hard_deadline")
                else "Not enough free slots within horizon"
            ),
            "options": [
                "Increase max daily study hours",
                "Use holidays or weekend slots",
                "Switch to minimum plan mode",
                "Drop a lower-priority soft target",
            ],
        })

    moved_count = sum(1 for m in moved_tasks if m.get("moved"))
    why_note = f"{event_title} moved {moved_count} task(s)."
    if unfit_tasks:
        why_note += f" {len(unfit_tasks)} task(s) cannot fit before their deadline."

    return {
        "moved_tasks": moved_tasks,
        "unfit_tasks": unfit_tasks,
        "why_changed": why_note,
        "has_hard_deadline_conflict": len(unfit_tasks) > 0,
    }


def compute_time_budget_feasibility(
    hours_needed: float,
    free_minutes_per_day: list[int],
    max_study_hours_per_day: float,
    buffer_minutes: int = 30,
    mode: str = "finish_in_days",
    target_value: float = 14.0,
) -> dict[str, Any]:
    """Compute whether a learning target fits within available study hours (PDF A7)."""
    usable_hours = 0.0
    for mins in free_minutes_per_day:
        avail = max(0, mins - buffer_minutes)
        capped = min(avail, int(max_study_hours_per_day * 60))
        usable_hours += capped / 60.0
    usable_hours = round(usable_hours, 1)
    hours_needed = round(hours_needed, 1)

    if usable_hours >= hours_needed * 1.15:
        status = "Feasible"
    elif usable_hours >= hours_needed:
        status = "Tight"
    else:
        status = "Not feasible"

    days_count = max(1, len(free_minutes_per_day))
    hours_per_day_needed = round(hours_needed / days_count, 2)
    if mode == "hours_per_week" and target_value > 0:
        weeks_needed = hours_needed / target_value
        estimated_days = max(1, int(round(weeks_needed * 7)))
    else:
        estimated_days = days_count

    options: list[str] = []
    if status != "Feasible":
        options = [
            "Extend the deadline (for soft targets)",
            "Add study hours or use holidays and weekends",
            "Reduce scope using minimum plan mode",
            "Drop a lower-priority target",
        ]

    return {
        "status": status,
        "hours_needed": hours_needed,
        "hours_available": usable_hours,
        "hours_per_day_needed": hours_per_day_needed,
        "estimated_days": estimated_days,
        "summary": f"Needs {hours_needed} h, you have {usable_hours} h available.",
        "options": options,
    }


def compute_estimate_correction(
    planned_minutes: list[int],
    actual_minutes: list[int],
    cfg: Optional[PlannerConfig] = None,
) -> float:
    """Adjust future estimate multiplier based on actual vs planned durations (DP25)."""
    cfg = cfg or PlannerConfig()
    if not planned_minutes or not actual_minutes or len(planned_minutes) != len(actual_minutes):
        return 1.0
    total_planned = sum(p for p in planned_minutes if p > 0)
    total_actual = sum(a for a in actual_minutes if a > 0)
    if total_planned <= 0:
        return 1.0
    ratio = total_actual / total_planned
    return round(max(cfg.estimate_scale_min, min(cfg.estimate_scale_max, ratio)), 2)
