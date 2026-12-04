"""Daily planner: 0-24h view, routine incl. snacks, done-early pulls tasks forward, extend, now-aware rescheduling."""
from datetime import date, timedelta

from app.services.scheduler import (
    add_free_time_blocks,
    build_day_layers,
    fill_free_slots_with_tasks,
    hhmm_to_min,
    routine_kind_for,
)

ROUTINE = {
    "wake_time": "06:30", "sleep_time": "22:30", "bath_get_ready_start": "06:40", "bath_get_ready_mins": 35,
    "breakfast_time": "07:15", "breakfast_mins": 20, "lunch_time": "13:00", "lunch_mins": 45,
    "snacks_time": "17:30", "snacks_mins": 20, "dinner_time": "19:30", "dinner_mins": 45,
    "travel_to_mins": 0, "travel_from_mins": 0,
}
SAT = date(2031, 3, 8)  # a Saturday: no classes


def _day(routine=None):
    return build_day_layers(SAT, {**ROUTINE, **(routine or {})}, [], [], [])


def _task(i, title, dur, pri, **kw):
    return {"id": i, "title": title, "kind": "academic", "duration_minutes": dur, "priority_score": pri, "status": "pending", **kw}


def _start(res, tid):
    return min(b.start_min for b in res["blocks"] if b.meta.get("task", {}).get("id") == tid)


def _end(res, tid):
    return max(b.end_min for b in res["blocks"] if b.meta.get("task", {}).get("id") == tid)


def test_snacks_block_and_full_24h_coverage():
    d = _day()
    assert any(b.title == "Evening snacks" and b.start_min == hhmm_to_min("17:30") for b in d["fixed_blocks"])
    blocks = add_free_time_blocks(d["fixed_blocks"])
    covered = sorted((b.start_min, b.end_min) for b in blocks if not (b.meta or {}).get("non_blocking"))
    cur = 0
    for s, e in covered:  # no gap anywhere in 00:00-24:00
        assert s <= cur
        cur = max(cur, e)
    assert cur == 1440


def test_done_early_makes_next_task_start_right_after():
    tasks = [_task(1, "A", 60, 9), _task(2, "B", 60, 8)]
    before = fill_free_slots_with_tasks(_day(), tasks)
    a0 = _start(before, 1)
    assert _start(before, 2) == a0 + 60 + 15  # normal plan: break between tasks

    finished = [{**tasks[0], "status": "done", "start_time": f"{a0 // 60:02d}:{a0 % 60:02d}", "end_time": f"{(a0 + 20) // 60:02d}:{(a0 + 20) % 60:02d}"}, tasks[1]]
    after = fill_free_slots_with_tasks(_day(), finished)
    assert _end(after, 1) == a0 + 20
    assert _start(after, 2) == a0 + 20  # B starts the moment A was marked done


def test_extending_a_task_pushes_later_ones():
    base = fill_free_slots_with_tasks(_day(), [_task(1, "A", 60, 9), _task(2, "B", 60, 8)])
    ext = fill_free_slots_with_tasks(_day(), [_task(1, "A", 90, 9), _task(2, "B", 60, 8)])
    assert _start(ext, 2) == _start(base, 2) + 30


def test_task_is_split_around_a_meal_not_cut():
    d = _day({"lunch_time": "09:00"})  # free 07:35-09:00 (85 min), lunch, then free again
    res = fill_free_slots_with_tasks(d, [_task(1, "Long study", 120, 9)], buffer_minutes=0)
    parts = sorted((b.start_min, b.end_min, b.title) for b in res["blocks"] if b.meta.get("task", {}).get("id") == 1)
    assert len(parts) == 2 and parts[1][2] == "Long study (cont.)"
    assert sum(e - s for s, e, _ in parts) == 120
    assert parts[0][1] <= hhmm_to_min("09:00") and parts[1][0] >= hhmm_to_min("09:45")


def test_now_keeps_running_task_and_moves_overdue_ones_forward():
    tasks = [_task(1, "A", 60, 9), _task(2, "B", 60, 8)]
    plan = fill_free_slots_with_tasks(_day(), tasks)
    a0, b0 = _start(plan, 1), _start(plan, 2)
    now = b0 + 15  # A's slot is over and it was never marked done; B is running
    res = fill_free_slots_with_tasks(_day(), tasks, now_min=now)
    assert _start(res, 2) == b0                      # the running task does not jump
    assert _start(res, 1) >= _end(res, 2)            # the overdue one is re-placed after it
    assert _start(res, 1) > now


def test_holiday_uses_holiday_routine():
    assert routine_kind_for(date(2031, 3, 5), [{"start_date": "2031-03-05", "end_date": "2031-03-05", "event_type": "holiday"}]) == "holiday"
    assert routine_kind_for(SAT, []) == "weekend"
    assert routine_kind_for(date(2031, 3, 5), []) == "college_day"


# ---------------- API ----------------
_TOKENS: dict[str, str] = {}  # the login endpoint allows 12 per minute per IP, so log in once per user for this module


def _login(client, email, password):
    if email not in _TOKENS:
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200
        _TOKENS[email] = r.json()["access_token"]
    return {"Authorization": f"Bearer {_TOKENS[email]}"}


def _free_weekday():
    d = date(2031, 3, 5)  # Wednesday, long after any class period
    return d.isoformat()


def test_routine_setup_defaults_and_validation(db_and_client):
    client, _ = db_and_client
    h = _login(client, "ananya@lakshya.edu", "Student@123")
    r = client.get("/api/student/planning/routine", headers=h).json()
    assert r["profiles"]["holiday"]["saved"] is False  # nothing saved for holidays yet: defaults are used
    assert r["profiles"]["college_day"]["snacks_time"] == "17:30"
    assert r["profiles"]["holiday"]["snacks_time"] == "17:30" and r["profiles"]["holiday"]["wake_time"] == "07:30"

    body = {**r["profiles"]["holiday"], "profile_kind": "holiday", "lunch_time": "14:15", "snacks_time": "17:00"}
    body.pop("saved")
    assert client.put("/api/student/planning/routine", headers=h, json=body).status_code == 200
    again = client.get("/api/student/planning/routine", headers=h).json()["profiles"]["holiday"]
    assert again["saved"] is True and again["lunch_time"] == "14:15" and again["snacks_time"] == "17:00"

    bad = {**body, "sleep_time": "06:00"}  # sleeps before waking
    assert client.put("/api/student/planning/routine", headers=h, json=bad).status_code == 422
    assert client.put("/api/student/planning/routine", headers=h, json={**body, "lunch_time": "25:99"}).status_code == 422


def test_done_early_and_extend_through_the_api(db_and_client):
    client, _ = db_and_client
    h = _login(client, "ananya@lakshya.edu", "Student@123")
    ds = _free_weekday()
    ids = []
    for title, dur in (("Plan A", 60), ("Plan B", 60)):
        r = client.post("/api/student/planning/tasks", headers=h, json={"title": title, "kind": "academic", "scheduled_date": ds, "duration_minutes": dur})
        assert r.status_code == 200
        ids.append(r.json()["id"])

    def starts():
        tl = client.get(f"/api/student/planning/day/{ds}", headers=h).json()
        out = {}
        for b in tl["blocks"]:
            if b["task_id"]:
                out.setdefault(b["task_id"], b["start_min"])  # first chunk (a task can be split around a meal)
        return out, tl

    s0, tl = starts()
    assert tl["routine_kind"] == "college_day" and tl["blocks"][0]["start_min"] == 0 and tl["blocks"][-1]["end_min"] == 1440
    first, second = sorted(ids, key=lambda i: s0[i])

    ext = client.post(f"/api/student/planning/tasks/{first}/extend", headers=h, json={"extra_minutes": 30}).json()
    assert ext["duration_minutes"] == 90 and ext["shifted"] >= 1
    s1, _ = starts()
    assert s1[second] == s0[second] + 30

    done = client.put(f"/api/student/planning/tasks/{first}/checkin", headers=h, json={"status": "done", "actual_minutes": 20}).json()
    assert done["status"] == "done" and done["end_time"] is not None
    s2, _ = starts()
    assert s2[second] < s1[second]                                # finished fast: next task moved up
    # (on a free day it starts exactly when the first ended - see the unit test; here a class sits right after,
    #  so it moves to the next usable slot)

    assert client.post(f"/api/student/planning/tasks/{first}/extend", headers=h, json={"extra_minutes": 15}).status_code == 400
    assert client.put(f"/api/student/planning/tasks/{first}/checkin", headers=h, json={"status": "pending"}).json()["status"] == "pending"
    assert client.post(f"/api/student/planning/tasks/{first}/extend", headers=h, json={"extra_minutes": 2}).status_code == 422


def test_editing_one_class_keeps_the_rest_of_the_timetable(db_and_client):
    client, _ = db_and_client
    h = _login(client, "ananya@lakshya.edu", "Student@123")
    before = client.get("/api/student/planning/timetable/slots", headers=h).json()
    n = len(before)
    assert n >= 2
    r = client.post("/api/student/planning/timetable/slots?keep_shared=true", headers=h, json={"day_of_week": 5, "start_time": "10:00", "end_time": "11:00", "label": "Extra lab"})
    assert r.status_code == 200
    after = client.get("/api/student/planning/timetable/slots", headers=h).json()
    assert len(after) == n + 1 and all(x["own"] for x in after)  # shared classes were copied, none lost
    victim = next(x for x in after if x["label"] != "Extra lab")
    assert client.delete(f"/api/student/planning/timetable/slots/{victim['id']}", headers=h).json()["deleted"] is True
    assert len(client.get("/api/student/planning/timetable/slots", headers=h).json()) == n
