import random

from app.services.day_flow import reflow

DAY = {"bath": (360, 395), "breakfast": (395, 415), "travel": (415, 460)}


def test_extend_postpones_and_shrink_prepones():
    assert reflow(DAY, "bath", 360, 425, [])["travel"] == (445, 490)
    assert reflow(DAY, "bath", 360, 380, [])["travel"] == (400, 445)


def test_extend_against_class_prepones_instead():
    out = reflow(DAY, "breakfast", 395, 445, [(480, 540)])
    assert out["travel"] == (435, 480) and out["bath"] == (350, 385)


def test_never_overlaps():
    rng = random.Random(1)
    walls = [(540, 720), (840, 900)]
    items = {**DAY, "toc": (730, 790), "dinner": (1170, 1215)}
    for _ in range(3000):
        key = rng.choice(list(items))
        s, e = items[key]
        s2 = max(0, min(1435, s + rng.randrange(-90, 91, 5)))
        e2 = min(1440, max(s2 + 5, e + rng.randrange(-90, 91, 5)))
        out = reflow(items, key, s2, e2, walls)
        if out:
            spans = sorted(list(out.values()) + walls)
            assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), (items, key, s2, e2)
            assert spans[0][0] >= 0 and spans[-1][1] <= 1440
            items = out


def test_shrinking_a_task_pulls_upcoming_tasks_up_to_it():
    out = reflow({1: (600, 660), 2: (690, 750), 3: (780, 840)}, 1, 600, 630, [])
    assert out[2] == (630, 690) and out[3] == (690, 750)
