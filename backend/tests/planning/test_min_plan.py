from datetime import date

from planner.min_plan import apply_min_plan
from planner.models import PlannedTask

D = date(2026, 11, 16)


def t(kind, minutes, priority, title="x"):
    return PlannedTask(D, title, kind, minutes, priority=priority)


def test_keeps_about_half_highest_priority_and_buffer():
    tasks = [t("academic", 60, 0.9, "a"), t("academic", 60, 0.5, "b"), t("academic", 60, 0.2, "c"), t("academic", 60, 0.1, "d"), t("buffer", 15, 0)]
    out = apply_min_plan(tasks)
    titles = [x.title for x in out if x.kind != "buffer"]
    assert titles == ["a", "b"]
    assert any(x.kind == "buffer" for x in out)


def test_low_priority_career_dropped_first():
    tasks = [t("career", 60, 0.3, "low"), t("career", 60, 0.8, "high"), t("academic", 60, 0.1, "acad")]
    names = {x.title for x in apply_min_plan(tasks)}
    assert "low" not in names and "high" in names


def test_empty():
    assert apply_min_plan([]) == []
