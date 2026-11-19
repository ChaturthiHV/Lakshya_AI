from datetime import date

from planner import config as C
from planner.models import WorkItem
from planner.priority import apply_priority
from planner.scheduler import monday_of, schedule, unscheduled_minutes, week_days

MON = date(2026, 11, 16)


def make(items):
    return apply_priority(items, MON)


def caps(minutes=120, start=MON):
    return {d: minutes for d in week_days(MON) if d >= start}


def test_never_exceeds_capacity_and_keeps_buffer():
    items = make([WorkItem("a", "A", "academic", 2000, subject_id="a", credits=4), WorkItem("b", "B", "career", 2000, skill_id="b", gap_fraction=0.5)])
    plan = schedule(items, caps(), MON)
    for d in week_days(MON):
        day = [t for t in plan if t.day == d]
        assert sum(t.minutes for t in day) <= 120
        assert sum(t.minutes for t in day if t.kind == "buffer") == 15  # 15% of 120, rounded down to 15


def test_blocks_are_multiples_of_slot_and_not_over_max():
    plan = schedule(make([WorkItem("a", "A", "academic", 600, subject_id="a", credits=3)]), caps(), MON)
    for t in plan:
        if t.kind != "buffer":
            assert t.minutes % C.DAY_SLOT_MINUTES == 0 and t.minutes <= C.SESSION_MAX_MINUTES


def test_total_work_placed_matches_demand_when_room():
    plan = schedule(make([WorkItem("a", "A", "academic", 300, subject_id="a", credits=3)]), caps(), MON)
    assert sum(t.minutes for t in plan if t.kind == "academic") == 300


def test_days_before_today_are_not_planned():
    today = date(2026, 11, 18)
    plan = schedule(make([WorkItem("a", "A", "academic", 300, subject_id="a", credits=3)]), caps(start=MON), today)
    assert all(t.day >= today for t in plan)


def test_nothing_planned_for_a_subject_after_its_final_exam():
    exam = date(2026, 11, 18)
    items = make([WorkItem("a", "A", "academic", 1200, subject_id="a", exam_date=exam, credits=4), WorkItem("b", "B", "academic", 1200, subject_id="b", credits=1)])
    plan = schedule(items, caps(), MON)
    assert not [t for t in plan if t.subject_id == "a" and t.day > exam]


def test_exam_subject_dominates_the_days_before_exam():
    exam = date(2026, 11, 20)
    items = make([WorkItem("a", "A", "academic", 1000, subject_id="a", exam_date=exam, next_date=exam), WorkItem("c", "C", "career", 1000, skill_id="c", gap_fraction=1.0)])
    plan = schedule(items, caps(), MON)
    day = exam - __import__("datetime").timedelta(days=1)
    a = sum(t.minutes for t in plan if t.day == day and t.subject_id == "a")
    c = sum(t.minutes for t in plan if t.day == day and t.kind == "career")
    assert a > c


def test_deterministic():
    items = make([WorkItem("a", "A", "academic", 500, subject_id="a", credits=3), WorkItem("b", "B", "academic", 500, subject_id="b", credits=3)])
    assert schedule(items, caps(), MON) == schedule(items, caps(), MON)


def test_unscheduled_minutes_reported():
    items = make([WorkItem("a", "A", "academic", 5000, subject_id="a", credits=3)])
    plan = schedule(items, caps(60), MON)
    assert unscheduled_minutes(items, plan)["a"] > 0


def test_monday_of():
    assert monday_of(date(2026, 11, 19)) == MON
