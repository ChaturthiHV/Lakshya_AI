"""Empty gaps between two classes are filled with a skill to learn; nothing else is touched."""
from test_history_stars import _login

BASE = "/api/student/planning"


def _setup(client, h):
    body = {"profile_kind": "college_day", "wake_time": "06:30", "sleep_time": "22:30", "bath_get_ready_start": "06:40",
            "bath_get_ready_mins": 35, "breakfast_time": "07:15", "breakfast_mins": 20, "leave_home_time": "08:00",
            "travel_to_mins": 0, "lunch_time": "13:00", "lunch_mins": 45, "travel_from_mins": 0, "snacks_time": "17:30",
            "snacks_mins": 20, "dinner_time": "19:30", "dinner_mins": 45, "free_time_start": "21:00", "free_time_mins": 30}
    assert client.put(BASE + "/routine", headers=h, json=body).status_code == 200
    for dow in range(5):
        for st, en, lb in (("09:00", "10:00", "DBMS"), ("11:30", "12:30", "OS"), ("12:35", "12:55", "Short")):
            assert client.post(BASE + "/timetable/slots", headers=h, json={"day_of_week": dow, "start_time": st, "end_time": en, "label": lb}).status_code == 200
    r = client.post(BASE + "/targets", headers=h, json={"title": "Python basics", "total_hours_needed": 30, "mode": "finish_in_days", "value": 20})
    assert r.status_code == 200


def _mins(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def test_skills_go_only_into_empty_gaps_between_classes(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _setup(client, h)
    pre = client.post(BASE + "/planner/class-breaks/preview", headers=h, json={"days": 7}).json()
    assert pre["applied"] is False
    if not pre["class_breaks"]:  # a test is close to today's date in this seed: skills pause, which is the rule
        assert any("test" in n for n in pre["notes"])
        return
    r = client.post(BASE + "/planner/class-breaks/apply", headers=h, json={"days": 7}).json()
    assert r["created"] == len(pre["class_breaks"]) > 0
    for b in r["class_breaks"]:
        tl = client.get(f"{BASE}/day/{b['date']}", headers=h).json()
        cls = sorted((c["start_min"], c["end_min"]) for c in tl["blocks"] if c["layer"] == "L4_classes")
        s, e = _mins(b["start"]), _mins(b["end"])
        assert any(c0 <= s and e <= c1 for (_, c0), (c1, _) in zip(cls, cls[1:])), b  # strictly between two classes
        assert e - s >= 25 and b["title"] == "Python basics"
        blk = next(x for x in tl["blocks"] if x["task_id"] and x["title"].startswith("Python basics") and x["start_min"] == s)
        assert blk["fixed"] and blk["end_min"] == e
        assert not any(x["layer"] in ("L2_routine", "L3_travel") and x["start_min"] < e and s < x["end_min"] for x in tl["blocks"])
    # doing it again redoes the same gaps instead of piling up more
    again = client.post(BASE + "/planner/class-breaks/apply", headers=h, json={"days": 7}).json()
    assert again["created"] == r["created"]
    # and removing the AI tasks takes them away
    assert client.delete(BASE + "/planner/auto", headers=h).json()["removed"] >= r["created"]


def test_ai_plan_shows_and_saves_class_breaks(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _setup(client, h)
    pre = client.post(BASE + "/planner/auto/preview", headers=h, json={"days": 7}).json()
    assert "class_breaks" in pre
    ap = client.post(BASE + "/planner/auto/apply", headers=h, json={"days": 7}).json()
    assert len(ap["class_breaks"]) == len(pre["class_breaks"])
