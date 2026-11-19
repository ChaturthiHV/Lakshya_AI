from datetime import date

from planner.backlog import MissedWork, redistribute
from planner.models import SlackSlot

D1, D2 = date(2026, 11, 18), date(2026, 11, 19)


def m(title, minutes, priority=0.5, carried=0):
    return MissedWork(title, "academic", minutes, priority=priority, carried_over=carried)


def test_buffer_is_used_before_free_time():
    res = redistribute([m("a", 30)], [SlackSlot(D2, 30)], [SlackSlot(D1, 60)])
    assert res.placed[0].day == D2 and res.buffer_used == {D2: 30}


def test_split_across_days_and_overflow_reported():
    res = redistribute([m("a", 150)], [], [SlackSlot(D1, 60), SlackSlot(D2, 30)])
    assert sum(p.minutes for p in res.placed) == 90
    assert res.overflow and res.overflow[0].minutes == 60


def test_priority_order_and_no_overbooking():
    res = redistribute([m("low", 60, 0.1), m("high", 60, 0.9)], [], [SlackSlot(D1, 60)])
    assert [p.title for p in res.placed] == ["high"]
    assert res.overflow[0].title == "low"


def test_carried_count_increments_and_flag_after_limit():
    res = redistribute([m("a", 30, carried=3)], [], [SlackSlot(D1, 60)])
    assert res.placed[0].carried_over == 4 and res.flagged


def test_small_leftovers_are_not_placed():
    res = redistribute([m("a", 30)], [], [SlackSlot(D1, 10)])
    assert not res.placed and res.overflow
