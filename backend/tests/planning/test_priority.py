from datetime import date

from planner.models import WorkItem
from planner.priority import apply_priority, exam_urgency, priority_score

TODAY = date(2026, 11, 16)


def item(**kw):
    base = dict(item_id="a", title="t", kind="academic", minutes=60, subject_id="s")
    base.update(kw)
    return WorkItem(**base)


def test_closer_exam_scores_higher():
    near = priority_score(item(exam_date=date(2026, 11, 18)), TODAY)
    far = priority_score(item(exam_date=date(2026, 12, 10)), TODAY)
    assert near > far


def test_unknown_inputs_are_left_out_not_zeroed():
    assert priority_score(item(), TODAY) == 0.0  # nothing known
    only_credits = priority_score(item(credits=4), TODAY)
    assert only_credits == 1.0  # one known component, weights rescaled


def test_past_exam_has_no_urgency():
    assert exam_urgency(date(2026, 11, 1), TODAY) == 0.0
    assert exam_urgency(None, TODAY) is None


def test_weakness_uses_score_and_difficulty():
    weak = priority_score(item(score_fraction=0.2, difficulty=5), TODAY)
    strong = priority_score(item(score_fraction=0.9, difficulty=1), TODAY)
    assert weak > strong


def test_apply_priority_sorts_and_is_deterministic():
    items = [item(item_id="b", credits=2), item(item_id="a", credits=4)]
    assert [i.item_id for i in apply_priority(items, TODAY)] == ["a", "b"]
