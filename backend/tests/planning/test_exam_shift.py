from datetime import date

from planner.exam_shift import day_factor, exam_days_for, final_exam_days, shift_summary
from planner.models import WorkItem

EXAM = date(2026, 11, 20)


def w(sid, **kw):
    kw.setdefault("subject_name", sid.upper())
    return WorkItem(sid, sid, "academic", 60, subject_id=sid, **kw)


def test_exam_subject_favoured_inside_window_others_pushed_away():
    items = [w("a", exam_date=EXAM), w("b")]
    ex, fin = exam_days_for(items), final_exam_days(items)
    day = date(2026, 11, 19)
    assert day_factor(items[0], day, ex, fin) > 1
    assert day_factor(items[1], day, ex, fin) < 1


def test_no_effect_outside_window():
    items = [w("a", exam_date=EXAM), w("b")]
    ex, fin = exam_days_for(items), final_exam_days(items)
    assert day_factor(items[1], date(2026, 11, 10), ex, fin) == 1


def test_blocked_after_final_exam_only():
    internal = w("a", next_date=date(2026, 11, 17), exam_date=date(2026, 12, 20))
    ex, fin = exam_days_for([internal]), final_exam_days([internal])
    assert day_factor(internal, date(2026, 11, 18), ex, fin) > 0  # internal test passed, final exam still ahead
    assert day_factor(internal, date(2026, 12, 21), ex, fin) == 0


def test_summary_mentions_subject():
    assert "A:" in shift_summary([w("a", exam_date=EXAM, subject_name="A")], date(2026, 11, 16))[0]
