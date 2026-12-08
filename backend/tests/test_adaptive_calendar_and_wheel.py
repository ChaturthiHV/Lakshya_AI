"""Tests for 00:30 AM midnight continuation sync, both-ends extension, adaptive task-picker rescheduling, and AI Calendar Advisor."""
from datetime import date, timedelta

from test_history_stars import _login

P = "/api/student/planning"


# seed.py plants holidays/exams within ~4 weeks of today, so these tests use dates beyond that window; otherwise the
# result depended on the weekday the suite ran on (a Friday holiday or a Sunday has no saved college_day routine).
_SAFE_OFFSET = 40


def _friday():
    d = date.today() + timedelta(days=_SAFE_OFFSET)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def _safe_weekday():
    d = date.today() + timedelta(days=_SAFE_OFFSET)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _save_college_routine(client, h, sleep="00:30", wake="06:30", travel=0, free_mins=0):
    body = {
        "profile_kind": "college_day",
        "wake_time": wake,
        "sleep_time": sleep,
        "bath_get_ready_start": "06:40",
        "bath_get_ready_mins": 35,
        "breakfast_time": "07:15",
        "breakfast_mins": 20,
        "leave_home_time": "08:00",
        "travel_to_mins": travel,
        "lunch_time": "13:00",
        "lunch_mins": 45,
        "travel_from_mins": travel,
        "snacks_time": "17:30",
        "snacks_mins": 20,
        "dinner_time": "19:30",
        "dinner_mins": 45,
        "free_time_start": "21:00",
        "free_time_mins": free_mins,
    }
    assert client.put(f"{P}/routine", headers=h, json=body).status_code == 200


def test_midnight_carry_sync_and_late_bedtime_metadata(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    # Only college_day is explicitly set to 00:30; Friday night -> Saturday morning inherits 00:30 cleanly
    _save_college_routine(client, h, sleep="00:30")
    fri = _friday()
    sat = fri + timedelta(days=1)

    tl_fri = client.get(f"{P}/day/{fri.isoformat()}", headers=h).json()
    assert tl_fri["next_day_late_bedtime_min"] == 30

    # Create a task crossing midnight from 23:00 to 00:30
    res = client.post(
        f"{P}/tasks",
        headers=h,
        json={"title": "Late night revision", "scheduled_date": fri.isoformat(), "start_time": "23:00", "end_time": "00:30"},
    )
    assert res.status_code == 200, res.text
    tid = res.json()["id"]

    fri_blk = next(b for b in client.get(f"{P}/day/{fri.isoformat()}", headers=h).json()["blocks"] if b["task_id"] == tid)
    assert fri_blk["continues_past_midnight"] is True
    assert fri_blk["continues_until_hhmm"] == "00:30"

    sat_blk = next(b for b in client.get(f"{P}/day/{sat.isoformat()}", headers=h).json()["blocks"] if b["title"] == "Late night revision")
    assert sat_blk["continued_from_prev_day"] is True
    assert (sat_blk["start_hhmm"], sat_blk["end_hhmm"]) == ("00:00", "00:30")

    # Shrink Friday task back before midnight -> Saturday continuation automatically clears!
    r_shrink = client.put(f"{P}/tasks/{tid}/window", headers=h, json={"start_time": "22:30", "end_time": "23:30"})
    assert r_shrink.status_code == 200, r_shrink.text
    assert not [b for b in client.get(f"{P}/day/{sat.isoformat()}", headers=h).json()["blocks"] if b["title"] == "Late night revision"]

    # NLU parses midnight-crossing task cleanly too
    parsed = client.post(f"{P}/planner/add-task/parse", headers=h, json={"text": "OS revision tomorrow 11 pm to 12:30 am"}).json()
    assert parsed["start_time"] == "23:00" and parsed["end_time"] == "00:30" and parsed["duration_minutes"] == 90


def test_split_task_extends_at_both_ends_without_meal_error(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _save_college_routine(client, h, sleep="22:30")
    day = (date.today() + timedelta(days=30)).isoformat()
    # Set up a 3-hour flexible task that gets split around lunch/meals
    tid = client.post(f"{P}/tasks", headers=h, json={"title": "Deep split work", "scheduled_date": day, "duration_minutes": 180}).json()["id"]
    for side, mins in (("end", 15), ("start", 15), ("end", -15), ("start", -15)):
        r = client.post(f"{P}/tasks/{tid}/extend", headers=h, json={"extra_minutes": mins, "side": side})
        assert r.status_code == 200, r.text


def test_adaptive_reschedule_asks_which_tasks_and_undo(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _save_college_routine(client, h, sleep="22:30")
    d0 = _safe_weekday()
    ds = d0.isoformat()

    # Fill day beyond cap (default max 4.5h = 270m) -> triggers adaptive_prompt asking which tasks
    t1 = client.post(f"{P}/tasks", headers=h, json={"title": "Task One", "scheduled_date": ds, "duration_minutes": 180}).json()
    t2 = client.post(f"{P}/tasks", headers=h, json={"title": "Task Two", "scheduled_date": ds, "duration_minutes": 180}).json()
    prompt = t2.get("adaptive_prompt") or client.get(f"{P}/planner/adaptive-prompt/{ds}", headers=h).json()
    assert prompt["needed"] is True
    assert {t["id"] for t in prompt["tasks"]} >= {t1["id"], t2["id"]}

    # User chooses to keep Task One and move Task Two to best free day
    res = client.post(
        f"{P}/planner/adaptive-reschedule",
        headers=h,
        json={
            "date_str": ds,
            "decisions": [
                {"task_id": t1["id"], "action": "keep"},
                {"task_id": t2["id"], "action": "move_best_day"},
            ],
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["kept"] == 1 and res.json()["moved"] == 1

    tl_after = client.get(f"{P}/day/{ds}", headers=h).json()
    assert not [u for u in tl_after["unplaced_tasks"] if u.get("id") == t2["id"]]

    # Undo restores Task Two back to ds
    undo = client.post(f"{P}/reschedule/undo", headers=h).json()
    assert undo["undone"] is True


def test_ai_calendar_advisor_considers_all_problems_and_applies(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    # Create realistic problems: 00:30 bedtime + 06:30 wake (6h sleep), 120m commute, 0 free time, unwell event
    _save_college_routine(client, h, sleep="00:30", wake="06:30", travel=60, free_mins=0)
    sp = client.get(f"{P}/routine", headers=h).json()["study_preferences"]
    client.put(f"{P}/study-preferences", headers=h, json={**sp, "commute_revision": False})
    tmrw = (date.today() + timedelta(days=1)).isoformat()
    client.post(f"{P}/life-events/confirm", headers=h, json={"title": "Fever", "kind": "unwell", "start_date": tmrw, "end_date": tmrw, "start_time": "09:00", "end_time": "17:00"})

    adv = client.get(f"{P}/calendar/ai-suggestions", headers=h)
    assert adv.status_code == 200, adv.text
    data = adv.json()
    problem_ids = {p["id"] for p in data["problems"]}
    assert {"low_sleep", "no_relax", "long_commute", "unwell"} <= problem_ids
    assert len(data["suggestions"]) >= 3

    # Apply sleep wake shift & commute revision suggestions
    sleep_sug = next(s for s in data["suggestions"] if s["action_type"] == "shift_wake_later")
    ap1 = client.post(f"{P}/calendar/ai-suggestions/apply", headers=h, json={"action_type": sleep_sug["action_type"], "action_payload": sleep_sug["action_payload"]})
    assert ap1.status_code == 200 and ap1.json()["applied"] is True
    rt = client.get(f"{P}/routine", headers=h).json()["profiles"]["college_day"]
    assert rt["wake_time"] == "07:15"

    ap2 = client.post(f"{P}/calendar/ai-suggestions/apply", headers=h, json={"action_type": "enable_commute_revision", "action_payload": {}})
    assert ap2.status_code == 200
    assert client.get(f"{P}/routine", headers=h).json()["study_preferences"]["commute_revision"] is True


def test_connect_course_and_project_with_deadline_daily_hours_prepares_daily_plan(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _save_college_routine(client, h, sleep="22:30", travel=30)

    deadline = (date.today() + timedelta(days=10)).isoformat()
    # Past deadline is rejected
    bad = client.post(
        f"{P}/targets",
        headers=h,
        json={
            "title": "Old Course",
            "target_type": "course",
            "hours_per_day": 1.5,
            "total_hours_needed": 10,
            "hard_deadline": (date.today() - timedelta(days=1)).isoformat(),
            "prepare_plan": True,
        },
    )
    assert bad.status_code == 400

    # Connect a course with deadline date, target time, daily hours -> prepares daily plan automatically
    res_course = client.post(
        f"{P}/targets",
        headers=h,
        json={
            "title": "SQL & Data Analytics Course",
            "target_type": "course",
            "hours_per_day": 1.5,
            "total_hours_needed": 12,
            "hard_deadline": deadline,
            "deadline_time": "21:00",
            "prepare_plan": True,
        },
    )
    assert res_course.status_code == 200, res_course.text
    c_body = res_course.json()
    assert c_body["plan_prepared"] is True
    assert c_body["target"]["target_type"] == "course"
    assert c_body["target"]["mode"] == "hours_per_day"
    assert c_body["target"]["hours_per_day"] == 1.5
    assert c_body["target"]["hard_deadline"] == deadline
    assert c_body["target"]["deadline_time"] == "21:00"
    assert c_body["feasibility"]["status"] in ("Feasible", "Tight", "Not feasible")

    # Connect a project as well -> daily plan re-prepared with both targets
    res_proj = client.post(
        f"{P}/targets",
        headers=h,
        json={
            "title": "Placement Drive Tracker Project",
            "target_type": "project",
            "hours_per_day": 1.0,
            "total_hours_needed": 10,
            "hard_deadline": (date.today() + timedelta(days=12)).isoformat(),
            "deadline_time": "20:30",
            "prepare_plan": True,
        },
    )
    assert res_proj.status_code == 200, res_proj.text
    p_body = res_proj.json()
    assert p_body["plan_prepared"] is True
    assert p_body["target"]["target_type"] == "project"

    # Confirm both appear in /targets AND tasks are placed on upcoming daily timelines
    targets = client.get(f"{P}/targets", headers=h).json()
    by_title = {t["title"]: t for t in targets}
    assert "SQL & Data Analytics Course" in by_title
    assert "Placement Drive Tracker Project" in by_title
    assert by_title["SQL & Data Analytics Course"]["hours_per_day"] == 1.5
    assert by_title["Placement Drive Tracker Project"]["deadline_time"] == "20:30"

    scheduled_titles = set()
    for offset in range(7):
        ds = (date.today() + timedelta(days=offset)).isoformat()
        tl = client.get(f"{P}/day/{ds}", headers=h).json()
        for b in tl["blocks"]:
            if b.get("task_id"):
                scheduled_titles.add(b["title"].replace(" (cont.)", "").strip())
    assert "SQL & Data Analytics Course" in scheduled_titles or "Placement Drive Tracker Project" in scheduled_titles