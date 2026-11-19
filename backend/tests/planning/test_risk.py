from planner.risk import RiskInputs, assess, completion_rate


def test_on_track():
    r = assess(RiskInputs(planned_tasks=10, completed_tasks=9))
    assert r.status == "On Track" and r.reasons == []


def test_low_completion_is_at_risk_and_critical():
    assert assess(RiskInputs(planned_tasks=10, completed_tasks=5)).status == "At Risk"
    assert assess(RiskInputs(planned_tasks=10, completed_tasks=2)).status == "Critical"


def test_too_few_tasks_not_judged():
    assert assess(RiskInputs(planned_tasks=2, completed_tasks=0)).status == "On Track"


def test_missed_streak_and_attendance_and_exam():
    assert assess(RiskInputs(0, 0, missed_streak_days=2)).status == "At Risk"
    assert assess(RiskInputs(0, 0, missed_streak_days=4)).status == "Critical"
    assert assess(RiskInputs(0, 0, attendance_alerts=1)).status == "At Risk"
    r = assess(RiskInputs(0, 0, days_to_nearest_exam=5, exam_prep_fraction=0.2))
    assert r.status == "At Risk" and "5 days" in r.reasons[0]


def test_every_non_green_status_has_a_reason():
    for inp in (RiskInputs(10, 5), RiskInputs(0, 0, attendance_alerts=2), RiskInputs(0, 0, missed_streak_days=5)):
        r = assess(inp)
        assert r.status == "On Track" or r.reasons


def test_completion_rate_partly_counts_half():
    assert completion_rate(4, 2, 2) == 0.75
    assert completion_rate(0, 0) is None
