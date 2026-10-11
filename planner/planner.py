"""Rule-based planner. Pure Python, no web imports. Tasks are dicts."""
EXAM_DAY = 3

def parts(t, exam_day=EXAM_DAY):
    return {"deadline": max(0, 8 - t["due"]), "difficulty": t["diff"] * 2,
            "exam": 4 if t["type"] != "career" and t["due"] <= 7 else 0,
            "prereq": 2 if t.get("pre") else 0}

def score(t): return sum(parts(t).values())

def why(t):
    p = parts(t)
    return f"Score {score(t)}: " + ", ".join(f"{k} {v}" for k, v in p.items() if v) + ". Higher scores go earlier."

def blocked(t, by_id):
    return bool(t.get("pre")) and by_id[t["pre"]]["status"] != "done"

def plan(tasks, hours=4.0, days=7):
    """Place tasks by score. 20% of every day stays free as buffer."""
    by_id = {t["id"]: t for t in tasks}
    cap = [hours * 0.8] * days
    for t in tasks: t["day"] = None
    todo = [t for t in tasks if t["status"] != "done" and not blocked(t, by_id)]
    for t in sorted(todo, key=score, reverse=True):
        d = t.get("min_day", 0)
        while d < days - 1 and cap[d] < t["rem"]: d += 1
        t["day"] = d; cap[d] -= t["rem"]
    return tasks

def risk(tasks):
    missed = sum(t["rem"] for t in tasks if t.get("missed"))
    return "Critical" if missed >= 4 else "At risk" if missed >= 2 else "On track"
