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

from .day_flow import untangle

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
    bare: bool = False,
) -> dict[str, Any]:
    """Build all 7 layers of a day deterministically in IST (PDF A7).

    bare=True is the student's own wheel: no sleep, wake-up, bath, meals, travel or holiday block is invented. Only the
    college timetable (classes), exams and events the student entered are fixed; the whole 0-24h day is otherwise open.
    """
    r = {**routine, **(per_day_override or {})}
    hidden = {str(x) for x in (r.get("hidden_items") or [])}  # blocks the student removed for this day (sleep, a meal, travel ...)
    wake_m = hhmm_to_min(r.get("wake_time", "06:30"))
    sleep_m = hhmm_to_min(r.get("sleep_time", "22:30"))
    if bare:
        wake_m, sleep_m = 0, 1440
    # Bedtime after midnight (00:00-03:59): the evening stays open until 24:00, and the small hours of this date are
    # the tail of last night: still awake until bedtime, then asleep until wake-up.
    late_bedtime = (not bare) and sleep_m < 240 and sleep_m < wake_m
    if late_bedtime:
        late_end, sleep_m = sleep_m, 1440
    elif sleep_m <= wake_m and not bare:
        sleep_m = 1350  # 22:30 fallback for day view

    blocks: list[TimeBlock] = []
    fixed_intervals: list[tuple[int, int]] = []

    # Layer 1: Sleep (crosses midnight: [0, wake_m) and [sleep_m, 1440))
    if bare:
        pass
    elif late_bedtime:
        if late_end > 0 and "Still awake (late night)" not in hidden:
            # awake until bedtime: this stretch is open, so a task from the evening before can carry on into it
            blocks.append(TimeBlock(0, late_end, "Still awake (late night)", "L2_latenight", {"non_blocking": True}))
        if "Sleep (night)" not in hidden:
            blocks.append(TimeBlock(late_end, wake_m, "Sleep (night)", "L1_sleep"))
            fixed_intervals.append((late_end, wake_m))
    else:
        if "Sleep (morning)" not in hidden:
            blocks.append(TimeBlock(0, wake_m, "Sleep (morning)", "L1_sleep"))
            fixed_intervals.append((0, wake_m))
        if "Sleep (night)" not in hidden:
            blocks.append(TimeBlock(sleep_m, 1440, "Sleep (night)", "L1_sleep"))
            fixed_intervals.append((sleep_m, 1440))

    # Layer 2: Routine (wake/bath/get ready + meals)
    bath_s = hhmm_to_min(r.get("bath_get_ready_start", "06:40"))
    bath_e = bath_s + int(r.get("bath_get_ready_mins", 35))
    bf_s = hhmm_to_min(r.get("breakfast_time", "07:15"))
    bf_e = bf_s + int(r.get("breakfast_mins", 20))
    lunch_s = hhmm_to_min(r.get("lunch_time", "13:00"))
    lunch_e = lunch_s + int(r.get("lunch_mins", 45))
    snk_s = hhmm_to_min(r.get("snacks_time", "17:30"))
    snk_e = snk_s + int(r.get("snacks_mins", 20))
    din_s = hhmm_to_min(r.get("dinner_time", "19:30"))
    din_e = din_s + int(r.get("dinner_mins", 45))

    routine_saved = True if bare else bool(routine.get("saved", True))
    meal_ends: list[int] = []
    ft_s = hhmm_to_min(r.get("free_time_start") or "21:00")
    ft_e = ft_s + int(r.get("free_time_mins") or 0)  # 0 (the default) = the student has not asked for a free-time block
    routine_items = [
        (wake_m, min(wake_m + 10, bath_s), "Wake up"),
        (bath_s, bath_e, "Bath & get ready"),
        (bf_s, bf_e, "Breakfast"),
        (lunch_s, lunch_e, "Lunch"),
        (snk_s, snk_e, "Evening snacks"),
        (din_s, din_e, "Dinner"),
        (ft_s, min(ft_e, sleep_m), "Free time"),
    ]
    # Until the student tells us their routine, nothing is invented: no meals, bath or commute blocks.
    for s, e, title in (routine_items if (routine_saved and not bare) else []):
        if e > s and title not in hidden:
            blocks.append(TimeBlock(s, e, title, "L2_routine"))
            fixed_intervals.append((s, e))
            if title in ("Breakfast", "Lunch", "Evening snacks", "Dinner"):
                meal_ends.append(e)

    # Check holiday/exam calendar blockers for target_date
    d_str = target_date.isoformat()
    is_holiday = False
    is_weekend = target_date.weekday() >= 5
    for ev in calendar_events:
        if ev["start_date"] <= d_str <= ev.get("end_date", ev["start_date"]):
            etype = ev.get("event_type", "other")
            if etype in ("holiday", "fest"):
                is_holiday = True
                if not bare:
                    blocks.append(TimeBlock(wake_m, sleep_m, f"Holiday: {ev['title']}", "L5_calendar", {"non_blocking": True, "event_id": ev.get("id"), "event_scope": ev.get("scope")}))
            elif etype in ("theory exam", "practical exam", "lab exam", "internal test"):
                is_window = (ev.get("end_date") or ev["start_date"]) > ev["start_date"]
                if not (is_window and target_date.weekday() == 6):
                    blocks.append(TimeBlock(540, 720, f"{etype.title()}: {ev['title']}", "L5_calendar", {"event_id": ev.get("id"), "event_scope": ev.get("scope")}))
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
        t_to = int(r.get("travel_to_mins", 45)) if (routine_saved and not bare) else 0
        t_from = int(r.get("travel_from_mins", 45)) if (routine_saved and not bare) else 0
        if t_to > 0:
            ts = max(wake_m, first_class - t_to - 15)
            leave_s = r.get("leave_home_time")
            if leave_s and routine_saved and not bare:
                lh = hhmm_to_min(leave_s)
                if wake_m <= lh and lh + t_to <= first_class:  # the student's own leaving time, when it still gets them there before class
                    ts = lh
            if "Travel to college" not in hidden:
                blocks.append(TimeBlock(ts, ts + t_to, "Travel to college", "L3_travel"))
                fixed_intervals.append((ts, ts + t_to))
        for cs, ce, label in active_classes:
            blocks.append(TimeBlock(cs, ce, label, "L4_classes"))
            fixed_intervals.append((cs, ce))
        if t_from > 0:
            tf_s = last_class + 15
            home_s = r.get("back_home_time")
            if home_s and routine_saved and not bare:
                bh = hhmm_to_min(home_s)
                if bh - t_from >= last_class:  # the student's own arrival time, when it leaves time to travel after the last class
                    tf_s = bh - t_from
            lbl = "Travel home"
            if lbl not in hidden:
                blocks.append(TimeBlock(tf_s, tf_s + t_from, lbl, "L3_travel"))
                fixed_intervals.append((tf_s, tf_s + t_from))

    # Meals, bath and travel never sit on each other; sleep gives way to whatever now starts earlier
    untangle(blocks)
    first_start = min((b.start_min for b in blocks if b.layer in ("L2_routine", "L3_travel") and b.title != "Wake up"), default=None)
    if first_start is not None and first_start < wake_m and not bare:
        wake_m = first_start
        for b in blocks:
            if b.title in ("Sleep (morning)",) or (late_bedtime and b.title == "Sleep (night)"):
                b.end_min = wake_m
        blocks = [b for b in blocks if b.title != "Wake up"]
    fixed_intervals = [(b.start_min, b.end_min) for b in blocks if not b.meta.get("non_blocking")]

    # Layer 6: Life events
    for le in life_events:
        if le["start_date"] <= d_str <= le.get("end_date", le["start_date"]):
            ls = hhmm_to_min(le.get("start_time", "10:00"))
            le_m = hhmm_to_min(le.get("end_time", "18:00"))
            if le.get("kind") == "unwell":
                # Keep minimal capacity note; reduce free window
                blocks.append(TimeBlock(ls, min(le_m, sleep_m), f"Low-energy / Unwell: {le['title']}", "L6_life", {"life_event_id": le.get("id")}))
                fixed_intervals.append((ls, min(le_m, sleep_m)))
            else:
                blocks.append(TimeBlock(ls, le_m, f"Life event: {le['title']}", "L6_life", {"life_event_id": le.get("id")}))
                fixed_intervals.append((ls, le_m))

    # Layer 7: Free slots between wake_m and sleep_m (Health guard: never touches sleep, meals, or get-ready)
    # On the student's own wheel nothing is drawn for sleep or meals, but a task that has no time yet is still put in
    # a sensible daytime window (06:00-22:00). A time the student chooses is never limited to it.
    if bare:
        free_slots = subtract_intervals((360, 1320), fixed_intervals)
    elif late_bedtime and late_end > 0 and "Still awake (late night)" not in hidden:
        free_slots = _subtract_from_slots([(0, late_end), (wake_m, sleep_m)], fixed_intervals)
    else:
        free_slots = subtract_intervals((wake_m, sleep_m), fixed_intervals)
    total_free_mins = sum(e - s for s, e in free_slots)

    return {
        "date": d_str,
        "wake_min": wake_m,
        "sleep_min": sleep_m,
        "routine_saved": routine_saved,
        "bare": bare,
        "meal_ends": meal_ends,
        "is_holiday": is_holiday,
        "is_weekend": is_weekend,
        "in_class_period": in_class_period,
        "class_period": {"start": cp_start, "end": cp_end},
        "has_classes": bool(active_classes),
        "fixed_blocks": sorted(blocks, key=lambda b: (b.start_min, b.end_min)),
        "free_slots": free_slots,
        "total_free_minutes": total_free_mins,
        "health_warning": total_free_mins < 60 and not bare,
    }


def routine_kind_for(d: date, calendar_events: list[dict[str, Any]]) -> str:
    """Which daily routine applies: a holiday/fest uses the 'holiday' routine, Sat/Sun the 'weekend' one."""
    ds = d.isoformat()
    for ev in calendar_events:
        if ev["start_date"] <= ds <= (ev.get("end_date") or ev["start_date"]) and ev.get("event_type") in ("holiday", "fest"):
            return "holiday"
    return "weekend" if d.weekday() >= 5 else "college_day"


def _subtract_from_slots(slots: list[tuple[int, int]], cuts: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for sl in slots:
        out.extend(subtract_intervals(sl, cuts))
    return [(a, b) for a, b in out if b > a]


PEAK_WINDOWS = {"morning": (360, 660), "afternoon": (780, 1020), "evening": (1020, 1260), "night": (1200, 1410)}
AFTER_MEAL_REST = 20  # no study right after eating
WIND_DOWN = 40  # no study in the last stretch before bed


def prefer_study_slots(
    slots: list[tuple[int, int]],
    best_time: str,
    meal_ends: list[int],
    sleep_min: int,
    min_block: int,
) -> list[tuple[int, int]]:
    """Keep only sensible study time and rank it: the student's peak window and long unbroken stretches come first.

    - the first 20 minutes after a meal and the last 40 minutes before bedtime are not used for study
    - slots too short to be useful are dropped
    - the rest are ordered by overlap with the chosen peak window, then by length, so the hardest, highest-priority
      task lands in the best window and shorter tasks fill the remaining gaps.
    """
    cuts = [(m, m + AFTER_MEAL_REST) for m in meal_ends]
    trimmed = _subtract_from_slots(list(slots), cuts)
    out: list[tuple[int, int]] = []
    for a, b in trimmed:
        if b >= sleep_min - 5 and b - a > WIND_DOWN + min_block:
            b -= WIND_DOWN
        if b - a >= min_block:
            out.append((a, b))
    pk_s, pk_e = PEAK_WINDOWS.get(best_time, PEAK_WINDOWS["evening"])

    def score(sl: tuple[int, int]) -> tuple[float, int]:
        overlap = max(0, min(sl[1], pk_e) - max(sl[0], pk_s))
        return (-(overlap * 2 + min(sl[1] - sl[0], 120)), sl[0])

    return sorted(out, key=score)


def _bed_for(day_info: dict[str, Any]) -> int:
    """Bedtime used for the wind-down rule. On the student's own wheel there is no bedtime, so nothing is trimmed."""
    return 10_000 if day_info.get("bare") else int(day_info.get("sleep_min", 1350))


def usable_study_minutes(day_info: dict[str, Any], best_time: str, min_block: int = 25, after_min: Optional[int] = None) -> int:
    """Minutes of a day that real study can use: free time minus the rest after meals and the wind-down before bed,
    without slivers too short to start a task. after_min (today only) leaves out what has already passed."""
    slots = list(day_info["free_slots"])
    if after_min is not None:
        slots = _subtract_from_slots(slots, [(0, after_min)])
    usable = prefer_study_slots(slots, best_time, day_info.get("meal_ends", []), _bed_for(day_info), min_block)
    return sum(b - a for a, b in usable)


def _tid(task: dict[str, Any]) -> Any:
    return task.get("id", task.get("title"))


def _task_layer(task: dict[str, Any]) -> str:
    return {"career": "L7_study_career", "learning": "L7_study_learning"}.get(task.get("kind"), "L7_study_academic")


def _pack(
    ordered: list[dict[str, Any]],
    slots: list[tuple[int, int]],
    usable_mins: int,
    session_minutes: int,
    break_minutes: int,
    min_block: int,
) -> dict[str, Any]:
    """Place tasks one after another in the free slots. A task that does not fit before a meal or class is split:
    the rest continues in the next free slot (shown as "(cont.)") instead of being silently cut."""
    blocks: list[TimeBlock] = []
    placed: list[dict[str, Any]] = []
    unplaced: list[dict[str, Any]] = []
    used = 0
    cur = [a for a, _ in slots]  # next free minute in every slot

    for task in ordered:
        dur = int(task.get("duration_minutes", session_minutes))
        remaining = min(dur, max(0, usable_mins - used))
        if remaining < min(min_block, dur):
            unplaced.append(task)
            continue
        # 1) keep a task in one piece: the best-ranked slot that can hold all of it
        whole = next((j for j, (_, e) in enumerate(slots) if e - cur[j] >= remaining), None)
        chunks: list[tuple[int, int]] = []
        left = remaining
        if whole is not None:
            chunks.append((whole, remaining))
            left = 0
        else:
            # 2) otherwise split across the best slots, never leaving a piece under 20-25 minutes
            for j, (_, e) in enumerate(slots):
                avail = e - cur[j]
                if avail < max(min_block, 30):
                    continue
                chunk = min(left, avail)
                if 0 < left - chunk < 20:
                    chunk = left - 20
                if chunk < min(left, min_block):
                    continue
                chunks.append((j, chunk))
                left -= chunk
                if left <= 0:
                    break
        if not chunks:
            unplaced.append(task)
            continue
        chunks.sort(key=lambda c: slots[c[0]][0])
        first_start: Optional[int] = None
        last_end = 0
        placed_total = 0
        for j, chunk in chunks:
            start = cur[j]
            end_m = start + chunk
            title = task["title"] if first_start is None else f"{task['title']} (cont.)"
            blocks.append(TimeBlock(start, end_m, title, _task_layer(task), {"task": task}))
            if first_start is None:
                first_start = start
            last_end = end_m
            placed_total += chunk
            used += chunk
            cur[j] = end_m + break_minutes
        placed.append({**task, "start_time": min_to_hhmm(first_start), "end_time": min_to_hhmm(last_end), "duration_minutes": placed_total})
        if left > 0:  # part of it did not fit today
            unplaced.append({**task, "duration_minutes": left})
    cursor = max(cur) if cur else 0
    return {"blocks": blocks, "placed": placed, "unplaced": unplaced, "used": used, "cursor": cursor}


def fill_free_slots_with_tasks(
    day_info: dict[str, Any],
    tasks: list[dict[str, Any]],
    max_study_hours: float = 4.5,
    buffer_minutes: int = 30,
    session_minutes: int = 60,
    break_minutes: int = 15,
    min_block_minutes: int = 25,
    minimum_plan_mode: bool = False,
    now_min: Optional[int] = None,
    best_time: Optional[str] = None,
) -> dict[str, Any]:
    """Place study tasks into free slots respecting buffer, max study hours, and health guard.

    - A task checked in as done with real start/end times is history: its time is taken out of the free slots, so
      finishing early lets the next task start earlier (and overrunning pushes the next ones later).
    - With now_min (today only), nothing new is placed in the past: a task that is running right now stays where it
      is, and tasks whose slot has already passed without being done are moved to after now.
    """
    blocks = list(day_info["fixed_blocks"])
    cap_mins = int(max_study_hours * 60)
    if minimum_plan_mode:
        cap_mins = min(cap_mins, 120)

    done_iv: list[tuple[int, int]] = []
    done_mins = 0
    pending: list[dict[str, Any]] = []
    placed_done: list[dict[str, Any]] = []
    for t in tasks:
        if t.get("status") == "skipped":
            continue
        if t.get("fixed") and t.get("start_time") and t.get("end_time") and t.get("status") != "done":
            # the student put this task at an exact time: it stays there and every other task flows around it
            f_s, f_e = hhmm_to_min(t["start_time"]), hhmm_to_min(t["end_time"])
            if f_e > f_s:
                blocks.append(TimeBlock(f_s, f_e, t["title"], _task_layer(t), {"task": t}))
                placed_done.append({**t, "start_time": min_to_hhmm(f_s), "end_time": min_to_hhmm(f_e)})
                done_iv.append((f_s, f_e))
                done_mins += f_e - f_s
                continue
        if t.get("status") == "done" and t.get("start_time") and t.get("end_time"):
            s_m, e_m = hhmm_to_min(t["start_time"]), hhmm_to_min(t["end_time"])
            if e_m > s_m:
                blocks.append(TimeBlock(s_m, e_m, t["title"], _task_layer(t), {"task": t}))
                placed_done.append({**t, "start_time": min_to_hhmm(s_m), "end_time": min_to_hhmm(e_m)})
                done_iv.append((s_m, e_m))
                done_mins += e_m - s_m
                continue
        pending.append(t)

    ordered = sorted(pending, key=lambda t: (0 if t.get("pinned") else 1, -float(t.get("priority_score", 5.0))))
    full_slots = _subtract_from_slots(list(day_info["free_slots"]), done_iv)
    slots = full_slots
    if best_time:
        slots = prefer_study_slots(full_slots, best_time, day_info.get("meal_ends", []), _bed_for(day_info), min_block_minutes)

    def budget(sl: list[tuple[int, int]], already_used: int) -> tuple[int, int]:
        total = sum(b - a for a, b in sl)
        reserved = min(buffer_minutes, total)
        return reserved, min(cap_mins - done_mins - already_used, max(0, total - reserved))

    reserved_buffer, usable = budget(slots, 0)
    res = _pack(ordered, slots, max(0, usable), session_minutes, break_minutes, min_block_minutes)
    final_blocks, final_placed, final_unplaced, used, cursor, final_slots = res["blocks"], res["placed"], res["unplaced"], res["used"], res["cursor"], slots

    if now_min is not None and final_blocks:
        running_ids = {_tid(b.meta["task"]) for b in final_blocks if b.start_min <= now_min < b.end_min}
        overdue = {_tid(b.meta["task"]) for b in final_blocks if b.end_min <= now_min} - running_ids
        if overdue:
            keep = [b for b in final_blocks if _tid(b.meta["task"]) in running_ids]
            keep_iv = [(b.start_min, b.end_min) for b in keep]
            keep_mins = sum(e - s for s, e in keep_iv)
            slots2 = _subtract_from_slots(slots, [(0, now_min)] + keep_iv)
            rest = [t for t in ordered if _tid(t) not in running_ids]
            reserved_buffer, usable2 = budget(slots2, keep_mins)
            res2 = _pack(rest, slots2, max(0, usable2), session_minutes, break_minutes, min_block_minutes)
            final_blocks = keep + res2["blocks"]
            final_placed = [p for p in final_placed if _tid(p) in running_ids] + res2["placed"]
            final_unplaced = res2["unplaced"]
            used = keep_mins + res2["used"]
            cursor = res2["cursor"]
            final_slots = slots2

    blocks.extend(final_blocks)

    # Visible buffer block: the latest free gap that is left after study has been placed
    if reserved_buffer > 0 and full_slots:
        taken = [(x.start_min, x.end_min) for x in final_blocks] + ([(0, now_min)] if now_min is not None else [])
        left = [g for g in _subtract_from_slots(sorted(full_slots), sorted(taken)) if g[1] - g[0] >= 15]
        # (the spare time stays reserved in the budget but is no longer drawn as a block: the wheel shows only what the student added)

    overload_warning = len(final_unplaced) > 0 and day_info["total_free_minutes"] < cap_mins
    return {
        "date": day_info["date"],
        "blocks": sorted(blocks, key=lambda b: (b.start_min, b.end_min)),
        "placed_tasks": placed_done + final_placed,
        "unplaced_tasks": final_unplaced,
        "used_study_minutes": used + done_mins,
        "reserved_buffer_minutes": reserved_buffer,
        "overload_warning": overload_warning or day_info["health_warning"],
    }


def add_free_time_blocks(blocks: list[TimeBlock], min_gap: int = 10) -> list[TimeBlock]:
    """Complete the 0-24h view: every gap not covered by a block becomes a 'Free time' block."""
    covered = [(b.start_min, b.end_min) for b in blocks if not (b.meta or {}).get("non_blocking") and b.end_min > b.start_min]
    gaps = subtract_intervals((0, 1440), covered)
    extra = [TimeBlock(a, b, "Free time", "L0_free") for a, b in gaps if b - a >= min_gap]
    return sorted(blocks + extra, key=lambda b: (b.start_min, b.end_min))


def preview_reschedule(
    event_title: str,
    start_date: date,
    days_horizon: int,
    day_builders: dict[str, dict[str, Any]],
    existing_tasks: list[dict[str, Any]],
    max_study_hours: float = 4.5,
    buffer_minutes: int = 30,
    best_time: Optional[str] = None,
    session_minutes: int = 60,
    break_minutes: int = 15,
    minimum_plan_mode: bool = False,
    today_str: Optional[str] = None,
    now_min_today: Optional[int] = None,
    keep_task_ids: Optional[set[int]] = None,
    move_task_ids: Optional[set[int]] = None,
    skip_task_ids: Optional[set[int]] = None,
) -> dict[str, Any]:
    """Adaptive deterministic rescheduler preview (Rules 1-7 from PDF page 8 + user task preferences)."""
    horizon_dates = [(start_date + timedelta(days=i)).isoformat() for i in range(days_horizon)]
    keep_ids = keep_task_ids or set()
    move_ids = move_task_ids or set()
    skip_ids = skip_task_ids or set()

    kept_done_or_pinned: list[dict[str, Any]] = []
    displaced_pool: list[dict[str, Any]] = []

    def _overlaps_fixed_blocks(task: dict[str, Any], d_info: Optional[dict[str, Any]]) -> bool:
        if not d_info or not task.get("start_time") or not task.get("end_time"):
            return True
        ts, te = hhmm_to_min(task["start_time"]), hhmm_to_min(task["end_time"])
        if te <= ts:
            return True
        for b in d_info.get("fixed_blocks", []):
            if (b.meta or {}).get("non_blocking"):
                continue
            if ts < b.end_min and b.start_min < te:
                return True
        return False

    for task in existing_tasks:
        tid = task.get("id")
        if task.get("status") == "skipped" or (tid is not None and tid in skip_ids):
            continue
        if task.get("status") == "done":
            kept_done_or_pinned.append(task)
            continue
        if tid is not None and tid in move_ids:
            displaced_pool.append({**task, "pinned": False, "fixed": False, "start_time": None, "end_time": None})
            continue
        if task.get("pinned") or (tid is not None and tid in keep_ids):
            kept_done_or_pinned.append({**task, "pinned": True})
            continue
        # If student fixed a time on the wheel and it doesn't collide with new blockers, keep it fixed in place!
        if task.get("fixed") and task.get("start_time") and task.get("end_time"):
            d_info = day_builders.get(task.get("scheduled_date") or "")
            if not _overlaps_fixed_blocks(task, d_info):
                kept_done_or_pinned.append(task)
                continue
        displaced_pool.append({**task, "fixed": False, "start_time": None, "end_time": None})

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
        # Respect hard deadlines & explicit move_ids (don't put move_ids back on their original date)
        eligible_today = [
            t for t in remaining
            if (not t.get("hard_deadline") or d_str <= t["hard_deadline"])
            and not (t.get("id") in move_ids and d_str == t.get("scheduled_date"))
        ]
        now_m = now_min_today if (today_str and d_str == today_str) else None
        result = fill_free_slots_with_tasks(
            day_info,
            pinned_today + eligible_today,
            max_study_hours=max_study_hours,
            buffer_minutes=buffer_minutes,
            session_minutes=session_minutes,
            break_minutes=break_minutes,
            minimum_plan_mode=minimum_plan_mode,
            now_min=now_m,
            best_time=best_time,
        )
        placed_ids = {t.get("id") or t["title"] for t in result["placed_tasks"] if not t.get("pinned") and not t.get("fixed") and t.get("status") != "done"}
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
    if mode == "hours_per_day" and target_value > 0:
        estimated_days = max(1, int(-(-hours_needed // target_value)))
        planned_total = round(target_value * days_count, 1)
        if planned_total < hours_needed:
            status = "Tight" if usable_hours >= hours_needed else "Not feasible"
    elif mode == "hours_per_week" and target_value > 0:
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
