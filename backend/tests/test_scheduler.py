"""Unit tests for pure-Python scheduler, priority score, health guard, and rescheduler."""
from datetime import date, timedelta

from app.services.scheduler import (
    build_day_layers,
    compute_balance_and_clash,
    compute_estimate_correction,
    compute_subject_priority,
    compute_time_budget_feasibility,
    fill_free_slots_with_tasks,
    preview_reschedule,
)


def test_subject_priority_increases_with_urgency_and_weakness():
    today = date(2026, 12, 1)
    urgent_weak = compute_subject_priority(
        difficulty="Hard",
        internal_marks=45,
        exam_date=date(2026, 12, 5),
        total_modules=5,
        completed_modules=1,
        weak_topics_count=2,
        ref_date=today,
    )
    calm_strong = compute_subject_priority(
        difficulty="Easy",
        internal_marks=90,
        exam_date=date(2026, 12, 28),
        total_modules=5,
        completed_modules=4,
        weak_topics_count=0,
        ref_date=today,
    )
    assert urgent_weak > calm_strong
    assert 0 <= urgent_weak <= 10


def test_balance_and_clash_detection():
    today = date(2026, 12, 1)
    clash = compute_balance_and_clash(["2026-12-16"], ["2026-12-17"], ref_date=today)
    assert clash["clash_warning"] is True
    assert clash["mode"] == "clash"

    exam_soon = compute_balance_and_clash(["2026-12-06"], ["2026-12-28"], ref_date=today)
    assert exam_soon["clash_warning"] is False
    assert exam_soon["academic_pct"] == 75


def test_health_guard_never_schedules_into_sleep_or_meals():
    d = date(2026, 12, 2)  # Wednesday
    routine = {
        "wake_time": "06:30",
        "sleep_time": "22:30",
        "bath_get_ready_start": "06:40",
        "bath_get_ready_mins": 35,
        "breakfast_time": "07:15",
        "breakfast_mins": 20,
        "lunch_time": "13:00",
        "lunch_mins": 45,
        "dinner_time": "19:30",
        "dinner_mins": 45,
        "travel_to_mins": 45,
        "travel_from_mins": 45,
    }
    classes = [{"day_of_week": d.weekday(), "start_time": "09:00", "end_time": "13:00", "label": "DBMS"}]
    day_info = build_day_layers(d, routine, classes, [], [])
    tasks = [{"id": 1, "title": "Study DBMS", "kind": "academic", "duration_minutes": 90, "priority_score": 9.0}]
    filled = fill_free_slots_with_tasks(day_info, tasks, max_study_hours=4.0, buffer_minutes=30)

    assert filled["reserved_buffer_minutes"] == 30
    protected = [b for b in filled["blocks"] if b.layer in ("L1_sleep", "L2_routine")]
    study = [b for b in filled["blocks"] if b.layer.startswith("L7_study")]
    for sb in study:
        for pb in protected:
            assert sb.end_min <= pb.start_min or sb.start_min >= pb.end_min


def test_reschedule_respects_hard_deadlines_and_pinned_tasks():
    d0 = date(2026, 12, 5)
    routine = {
        "wake_time": "07:00", "sleep_time": "22:00", "bath_get_ready_start": "07:10",
        "bath_get_ready_mins": 30, "breakfast_time": "07:45", "breakfast_mins": 20,
        "lunch_time": "13:00", "lunch_mins": 45, "dinner_time": "19:30", "dinner_mins": 45,
        "travel_to_mins": 0, "travel_from_mins": 0,
    }
    # Block nearly entire day 0 with a function
    life_events = [{"title": "Wedding", "kind": "function", "start_date": d0.isoformat(), "end_date": d0.isoformat(), "start_time": "08:00", "end_time": "21:30"}]
    builders = {}
    for i in range(3):
        di = d0 + timedelta(days=i)
        builders[di.isoformat()] = build_day_layers(di, routine, [], [], life_events if i == 0 else [])

    tasks = [
        {"id": 1, "title": "DBMS Urgent", "kind": "academic", "scheduled_date": d0.isoformat(), "duration_minutes": 60, "priority_score": 9.5, "hard_deadline": d0.isoformat()},
        {"id": 2, "title": "SQL Practice", "kind": "career", "scheduled_date": d0.isoformat(), "duration_minutes": 60, "priority_score": 7.0},
    ]
    prev = preview_reschedule("Wedding", d0, 3, builders, tasks, max_study_hours=4.0, buffer_minutes=30)
    assert prev["has_hard_deadline_conflict"] is True
    assert any(u["id"] == 1 for u in prev["unfit_tasks"])
    assert any(m["id"] == 2 and m["to_date"] != d0.isoformat() for m in prev["moved_tasks"])


def test_time_budget_feasibility_and_estimate_correction():
    tight = compute_time_budget_feasibility(hours_needed=24, free_minutes_per_day=[120] * 10, max_study_hours_per_day=4, buffer_minutes=30)
    assert tight["status"] == "Not feasible"
    assert len(tight["options"]) > 0

    factor = compute_estimate_correction([60, 60], [84, 84])
    assert factor == 1.4
