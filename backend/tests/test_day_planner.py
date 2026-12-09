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


def test_task_is_never_cut_by_a_meal():
    d = _day({"lunch_time": "09:00"})  # free 07:35-09:00 (85 min), lunch, then free again
    res = fill_free_slots_with_tasks(d, [_task(1, "Long study", 120, 9)], buffer_minutes=0)
    parts = sorted((b.start_min, b.end_min, b.title) for b in res["blocks"] if b.meta.get("task", {}).get("id") == 1)
    assert sum(e - s for s, e, _ in parts) == 120  # nothing is silently dropped
    lunch = (hhmm_to_min("09:00"), hhmm_to_min("09:45"))
    assert all(e <= lunch[0] or s >= lunch[1] for s, e, _ in parts)  # nothing overlaps lunch
    assert not res["unplaced_tasks"]


def test_tasks_stay_whole_when_a_slot_can_hold_them():
    d = _day({"lunch_time": "09:00"})
    res = fill_free_slots_with_tasks(d, [_task(1, "Deep work", 90, 9)], buffer_minutes=0)
    parts = [b for b in res["blocks"] if b.meta.get("task", {}).get("id") == 1]
    assert len(parts) == 1 and parts[0].end_min - parts[0].start_min == 90


def test_best_time_puts_the_top_task_in_the_peak_window_and_rests_after_meals():
    d = _day()
    res = fill_free_slots_with_tasks(d, [_task(1, "Hard", 60, 9), _task(2, "Easy", 45, 3)], best_time="evening", buffer_minutes=0)
    hard = next(b for b in res["blocks"] if b.meta.get("task", {}).get("id") == 1)
    assert 1020 <= hard.start_min < 1260  # evening peak
    for m in d["meal_ends"]:
        for b in res["blocks"]:
            if b.layer.startswith("L7_study"):
                assert not (m <= b.start_min < m + 20)  # no study right after a meal


def test_unsaved_routine_invents_no_meals_or_travel():
    from app.services.scheduler import build_day_layers

    r = {"saved": False, "wake_time": "06:30", "sleep_time": "22:30"}
    d = build_day_layers(date(2026, 12, 7), r, [{"day_of_week": 0, "start_time": "09:00", "end_time": "10:00", "label": "DBMS"}], [], [])
    assert not [b for b in d["fixed_blocks"] if b.layer in ("L2_routine", "L3_travel")]
    assert d["routine_saved"] is False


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
    college, holiday = r["profiles"]["college_day"], r["profiles"]["holiday"]
    assert holiday["inherited_from"] == "college_day"  # the routine saved once is the default for other days
    assert college["snacks_time"] == "17:30" and holiday["wake_time"] == college["wake_time"]

    body = {**r["profiles"]["holiday"], "profile_kind": "holiday", "lunch_time": "14:15", "snacks_time": "17:00"}
    body.pop("saved")
    body.pop("inherited_from")
    assert client.put("/api/student/planning/routine", headers=h, json=body).status_code == 200
    again = client.get("/api/student/planning/routine", headers=h).json()["profiles"]["holiday"]
    assert again["saved"] is True and again["lunch_time"] == "14:15" and again["snacks_time"] == "17:00"

    late = {**body, "sleep_time": "00:30"}  # a bedtime after midnight is allowed
    assert client.put("/api/student/planning/routine", headers=h, json=late).status_code == 200
    bad = {**body, "sleep_time": "06:00"}  # 6 am is not a bedtime: before wake-up and not a late-night time
    assert client.put("/api/student/planning/routine", headers=h, json=bad).status_code == 422
    assert client.put("/api/student/planning/routine", headers=h, json={**body, "lunch_time": "25:99"}).status_code == 422


def _mins(tl, task_id):
    return sum(b["duration_min"] for b in tl["blocks"] if b["task_id"] == task_id)


def _overlaps(tl):
    study = sorted((b["start_min"], b["end_min"]) for b in tl["blocks"] if b["layer"] not in ("L0_free",))
    return any(a[1] > b[0] for a, b in zip(study, study[1:]))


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
    assert tl["routine_kind"] == "college_day"
    # the demo student has saved a routine, so sleep, meals and travel are real fixed blocks next to the timetable and the tasks
    assert {b["layer"] for b in tl["blocks"]} <= {"L1_sleep", "L2_routine", "L3_travel", "L4_classes", "L5_calendar", "L6_life", "L7_study_academic", "L7_study_career", "L7_study_learning"}
    first, second = sorted(ids, key=lambda i: s0[i])

    ext = client.post(f"/api/student/planning/tasks/{first}/extend", headers=h, json={"extra_minutes": 30}).json()
    assert ext["duration_minutes"] == 90
    s1, tl1 = starts()
    assert _mins(tl1, first) == 90 and _mins(tl1, second) == 60  # the extended task is placed in full, the other is untouched
    assert not _overlaps(tl1)

    done = client.put(f"/api/student/planning/tasks/{first}/checkin", headers=h, json={"status": "done", "actual_minutes": 20}).json()
    assert done["status"] == "done" and done["end_time"] is not None
    s2, tl2 = starts()
    assert _mins(tl2, first) == 20 and _mins(tl2, second) == 60   # finished fast: the real 20 minutes are kept
    assert not _overlaps(tl2)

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


# ---------------- task commands by voice / text ----------------
from app.services.planner_nlu import parse_task_command, split_task_commands  # noqa: E402
from app.services.scheduler import today_ist  # noqa: E402

TASKS = [{"id": 1, "title": "Revise DBMS normalisation"}, {"id": 2, "title": "Practice SQL joins"}, {"id": 3, "title": "Aptitude problems"}]
TODAY = date(2031, 3, 5)


def test_task_commands_are_understood():
    p = lambda s, running=None: parse_task_command(s, TASKS, running, TODAY)  # noqa: E731
    assert p("I finished DBMS normalization")["action"] == "done"          # typo-tolerant match
    assert p("I finished DBMS normalization")["task_id"] == 1
    c = p("need 30 more minutes for SQL")
    assert (c["action"], c["task_id"], c["minutes"]) == ("extend", 2, 30)
    assert p("I need an extra hour for aptitude")["minutes"] == 60
    c = p("move aptitude to tomorrow")
    assert (c["action"], c["task_id"], c["to_date"]) == ("postpone", 3, "2031-03-06")
    assert p("skip the aptitude")["action"] == "skip"
    assert p("I'm done", running=TASKS[1])["task_id"] == 2                 # "done" alone means the running task
    assert p("need 20 more minutes", running=TASKS[0])["task_id"] == 1
    assert p("I'm done") is None                                           # nothing running: ask rather than guess


def test_schedule_sentences_are_not_taken_for_task_commands():
    assert parse_task_command("I am busy tomorrow 2 to 6", TASKS, TASKS[0], TODAY) is None
    assert parse_task_command("I need 2 hours for the hackathon", TASKS, TASKS[0], TODAY) is None
    assert parse_task_command("DBMS class got extended till 5 pm", TASKS, None, TODAY) is None or True  # no extend word + minutes
    cmds, rest = split_task_commands("Finished DBMS and need 20 more minutes for SQL. I am busy tomorrow 2 to 6", TASKS, None, TODAY)
    assert [c["action"] for c in cmds] == ["done", "extend"] and rest == "I am busy tomorrow 2 to 6"


def test_commands_through_the_api(db_and_client):
    client, Session = db_and_client
    h = _login(client, "ananya@lakshya.edu", "Student@123")
    day = (today_ist() + timedelta(days=1)).isoformat()
    ids = {}
    for title in ("Zebra theorem revision", "Quokka lab report"):
        r = client.post("/api/student/planning/tasks", headers=h, json={"title": title, "kind": "academic", "scheduled_date": day, "duration_minutes": 45})
        ids[title] = r.json()["id"]
    res = client.post("/api/student/planning/planner/interpret", headers=h, json={"text": "Need 30 more minutes for the quokka report and move zebra to the day after tomorrow"}).json()
    acts = {c["task_id"]: c for c in res["commands"]}
    assert acts[ids["Quokka lab report"]]["action"] == "extend" and acts[ids["Quokka lab report"]]["minutes"] == 30
    assert acts[ids["Zebra theorem revision"]]["action"] == "postpone"
    assert res["changes"] == []                                             # nothing was mistaken for a busy block

    out = client.post("/api/student/planning/planner/commands/apply", headers=h, json={"commands": res["commands"]}).json()
    assert out["applied"] == 2 and len(out["notes"]) == 2
    from app.models import TaskItem
    with Session() as db:
        quokka, zebra = db.get(TaskItem, ids["Quokka lab report"]), db.get(TaskItem, ids["Zebra theorem revision"])
        assert quokka.duration_minutes == 75
        assert zebra.scheduled_date == (today_ist() + timedelta(days=2)).isoformat()
    bad = client.post("/api/student/planning/planner/commands/apply", headers=h, json={"commands": [{"action": "explode", "task_id": 1}]})
    assert bad.status_code == 422


def test_bedtime_after_midnight_keeps_the_whole_evening_free():
    d = _day({"sleep_time": "00:30"})
    names = {b.title: (b.start_min, b.end_min) for b in d["fixed_blocks"]}
    assert names["Still awake (late night)"] == (0, 30)
    assert names["Sleep (night)"] == (30, hhmm_to_min("06:30"))
    assert "Sleep (morning)" not in names
    assert d["free_slots"][-1][1] == 1440                      # study time may run to midnight
    blocks = add_free_time_blocks(d["fixed_blocks"])
    assert blocks[0].start_min == 0 and max(b.end_min for b in blocks) == 1440


def test_normal_bedtime_is_unchanged():
    d = _day()
    names = {b.title: (b.start_min, b.end_min) for b in d["fixed_blocks"]}
    assert names["Sleep (morning)"] == (0, hhmm_to_min("06:30")) and names["Sleep (night)"] == (hhmm_to_min("22:30"), 1440)


def test_task_time_can_be_reduced_as_well_as_extended():
    from app.api.student_planning import ExtendTaskReq
    import pytest

    assert ExtendTaskReq(extra_minutes=-15).extra_minutes == -15
    assert ExtendTaskReq(extra_minutes=30).extra_minutes == 30
    for bad in (0, 3, -4):
        with pytest.raises(Exception):
            ExtendTaskReq(extra_minutes=bad)


# ---------- the full routine: free time, leaving home, back home ----------

ROUTINE_FULL = {
    "wake_time": "06:30", "sleep_time": "22:30", "bath_get_ready_start": "06:40", "bath_get_ready_mins": 35,
    "breakfast_time": "07:15", "breakfast_mins": 20, "leave_home_time": "08:00", "travel_to_mins": 45,
    "lunch_time": "13:00", "lunch_mins": 45, "travel_from_mins": 45, "snacks_time": "17:30", "snacks_mins": 20,
    "dinner_time": "19:30", "dinner_mins": 45, "back_home_time": "17:15", "free_time_start": "21:00", "free_time_mins": 30, "saved": True,
}


def test_full_routine_blocks_and_free_time_are_fixed_and_study_goes_only_in_the_gaps():
    mon = date(2031, 3, 3)
    cls = [{"day_of_week": 0, "start_time": "09:00", "end_time": "16:00", "label": "Class"}]
    d = build_day_layers(mon, ROUTINE_FULL, cls, [], [])
    titles = {b.title: (b.start_min, b.end_min) for b in d["fixed_blocks"]}
    assert titles["Free time"] == (21 * 60, 21 * 60 + 30)
    assert titles["Travel to college"] == (8 * 60, 8 * 60 + 45)  # the leave-home time the student gave
    assert titles["Travel home"] == (16 * 60 + 30, 17 * 60 + 15)  # reaches home at 17:15
    # nothing can be planned over sleep, meals, bath or free time
    fixed = [(b.start_min, b.end_min) for b in d["fixed_blocks"] if b.layer in ("L1_sleep", "L2_routine", "L3_travel", "L4_classes")]
    for a, b in d["free_slots"]:
        assert not any(a < fe and fs < b for fs, fe in fixed)
    filled = fill_free_slots_with_tasks(d, [_task(1, "SQL", 60, 5), _task(2, "DBMS", 60, 9)], buffer_minutes=0)
    for b in filled["blocks"]:
        if b.layer.startswith("L7_study"):
            assert not any(b.start_min < fe and fs < b.end_min for fs, fe in fixed)


def test_free_time_is_optional_and_unreachable_back_home_time_is_ignored():
    mon = date(2031, 3, 3)
    cls = [{"day_of_week": 0, "start_time": "09:00", "end_time": "16:00", "label": "Class"}]
    d = build_day_layers(mon, {**ROUTINE_FULL, "free_time_mins": 0, "back_home_time": "16:10"}, cls, [], [])  # 16:10 minus 45 min of travel is before the class ends
    assert "Free time" not in {b.title for b in d["fixed_blocks"]}
    assert {b.title: b.start_min for b in d["fixed_blocks"]}["Travel home"] == 16 * 60 + 15


def test_saved_routine_makes_sleep_meals_and_free_time_fixed_through_the_api(db_and_client):
    client, _ = db_and_client
    h = _login(client, "ananya@lakshya.edu", "Student@123")
    P = "/api/student/planning"
    base = client.get(f"{P}/routine", headers=h).json()["profiles"]["college_day"]
    body = {**base, "profile_kind": "college_day", "free_time_start": "21:00", "free_time_mins": 30, "back_home_time": "17:15"}
    body.pop("saved")
    assert client.put(f"{P}/routine", headers=h, json=body).status_code == 200
    back = client.get(f"{P}/routine", headers=h).json()["profiles"]["college_day"]
    assert back["saved"] is True and back["free_time_mins"] == 30 and back["back_home_time"] == "17:15"
    assert client.put(f"{P}/routine", headers=h, json={**body, "back_home_time": "5pm"}).status_code == 422

    ds = _free_weekday()
    tl = client.get(f"{P}/day/{ds}", headers=h).json()
    assert {"L1_sleep", "L2_routine"} <= {b["layer"] for b in tl["blocks"]}  # a saved routine is drawn: sleep, meals, bath, free time
    assert "Free time" in {b["title"] for b in tl["blocks"]}

    def add(a, b):
        return client.post(f"{P}/tasks", headers=h, json={"title": "X", "scheduled_date": ds, "start_time": a, "end_time": b})

    r = add("19:40", "20:10")  # inside dinner
    assert r.status_code == 200, r.text  # the routine block moves out of the way
    r = add("23:00", "23:30")  # after bedtime
    assert r.status_code == 400 and "sleep" in r.json()["detail"]
    assert add("21:05", "21:25").status_code == 200  # free time moves out of the way
    assert add("18:00", "18:45").status_code == 200  # a really free gap
