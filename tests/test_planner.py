from planner.planner import plan
def mk(i, **k):
    d = dict(id=i, title="t", type="academic", due=3, diff=2, pre=None, status="pending", rem=1.0); d.update(k); return d
def test_prereq_never_scheduled_early():
    a, b = mk(1), mk(2, pre=1)
    plan([a, b]); assert b["day"] is None and a["day"] is not None
def test_buffer_exists():
    ts = [mk(i, rem=1.6) for i in range(1, 6)]; plan(ts)
    for d in range(7): assert sum(t["rem"] for t in ts if t["day"] == d) <= 3.2 + 1e-9
def test_academic_before_career_when_equal():
    e, c = mk(1, type="academic"), mk(2, type="career"); plan([e, c]); assert e["day"] <= c["day"]
