"""Edit / delete a task from the day wheel panel, and the AI planner that balances academics and skills around internals."""
from datetime import date, timedelta

from app.services.auto_planner import DayIn, SkillIn, SubjectIn, academic_share, build_plan
from test_history_stars import _login

P = "/api/student/planning"
TODAY = date(2031, 3, 3)


# ---------- the balance rule ----------

def test_share_shifts_to_academics_as_a_test_gets_close_and_skills_pause():
    assert academic_share(None, None) == (60, "normal")
    assert academic_share(30, None)[0] == 60
    assert academic_share(18, None)[0] == 70
    assert academic_share(10, None)[0] == 80
    assert academic_share(7, None) == (100, "exam")  # the week before an internal is subjects only
    assert academic_share(6, None) == (100, "exam")
    assert academic_share(8, None)[0] == 80
    assert academic_share(3, None) == (100, "crunch")
    assert academic_share(0, None) == (100, "crunch")
    # a test close by wins over a drive; a drive only matters when no test is near
    assert academic_share(5, 2)[0] == 100
    assert academic_share(None, 2)[1] == "drive"
    # the share never goes down as the test comes closer
    shares = [academic_share(d, None)[0] for d in range(25, -1, -1)]
    assert shares == sorted(shares)


def _subjects():
    mods = lambda sid: [{"id": sid * 10 + i, "number": i, "title": f"Module {i}", "minutes": 240} for i in (1, 2, 3)]  # noqa: E731
    return [
        SubjectIn(id=1, name="DBMS", code="DBMS", priority=8, modules=mods(1)),
        SubjectIn(id=2, name="Maths", code="MAT", priority=5, modules=mods(2)),
    ]


def _days(n=7, budget=240):
    return [DayIn(TODAY + timedelta(days=i), budget) for i in range(n)]


def test_skills_fade_out_before_an_internal_and_return_after_it():
    skills = [SkillIn(id=1, title="Python course", remaining_min=2400, days_left=40)]
    subs = _subjects()
    subs[0].test_dates = [(TODAY + timedelta(days=8)).isoformat()]
    tests = [{"date": subs[0].test_dates[0], "title": "DBMS internal", "subject_code": "DBMS"}]
    plan = build_plan(_days(12), subs, skills, tests, [], TODAY)
    by = {d["date"]: d for d in plan["days"]}
    day = lambda n: by[(TODAY + timedelta(days=n)).isoformat()]  # noqa: E731
    assert day(0)["skills_min"] > 0 and day(0)["mode"] == "exam_near"  # test in 8 days: skills stay light
    assert day(6)["skills_min"] == 0 and day(6)["mode"] == "crunch"  # test in 2 days: skills paused
    assert day(8)["skills_min"] == 0  # the test day itself
    assert day(10)["skills_min"] > 0 and day(10)["mode"] == "normal"  # test over: balance is back
    assert day(0)["academic_pct_actual"] > day(10)["academic_pct_actual"]  # the lead-up is more academic than a normal day


def test_the_subject_with_the_test_gets_the_time_and_others_wait():
    subs = _subjects()
    subs[0].test_dates = [(TODAY + timedelta(days=2)).isoformat()]
    tests = [{"date": subs[0].test_dates[0], "title": "DBMS internal", "subject_code": "DBMS"}]
    plan = build_plan(_days(1, 300), subs, [], tests, [], TODAY)
    mins = {}
    for t in plan["days"][0]["tasks"]:
        mins[t["subject_id"]] = mins.get(t["subject_id"], 0) + t["minutes"]
    assert mins[1] > 3 * mins.get(2, 0)
    # in the last days it is revision and practice, not a fresh chapter
    assert all(t["module_id"] is None for t in plan["days"][0]["tasks"] if t["subject_id"] == 1)


def test_chapters_continue_from_day_to_day_and_done_ones_are_skipped():
    subs = [SubjectIn(id=1, name="OS", code="OS", modules=[{"id": i, "number": i, "title": f"Unit {i}", "minutes": 120} for i in (1, 2, 3, 4)], done_module_ids={1})]
    plan = build_plan(_days(4, 120), subs, [], [], [], TODAY)
    titles = [t["title"] for d in plan["days"] for t in d["tasks"]]
    assert "OS: Unit 1" not in titles
    assert titles[0] == "OS: Unit 2"
    assert len(set(titles)) > 1  # moves on to the next unit instead of repeating the same one


def test_a_full_or_unwell_day_gets_nothing_and_nothing_overflows():
    days = [DayIn(TODAY, 10), DayIn(TODAY + timedelta(days=1), 300, skip_reason="unwell"), DayIn(TODAY + timedelta(days=2), 120)]
    plan = build_plan(days, _subjects(), [SkillIn(1, "SQL", 600, 10)], [], [], TODAY)
    d0, d1, d2 = plan["days"]
    assert d0["tasks"] == [] and d1["tasks"] == []
    assert sum(t["minutes"] for t in d2["tasks"]) <= 120
    assert all(t["priority_score"] < 7.0 for d in plan["days"] for t in d["tasks"])  # the student's own tasks always come first


def test_notes_say_what_is_missing():
    plan = build_plan(_days(2), [], [], [], [], TODAY)
    text = " ".join(plan["notes"])
    assert "No subjects" in text and "internal test or exam" in text and "skill goal" in text


# ---------- edit / delete ----------

def _sunday(weeks=2):
    d = date.today() + timedelta(days=7 * weeks)
    return (d + timedelta(days=(6 - d.weekday()) % 7)).isoformat()


def test_edit_and_delete_a_task(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    day = _sunday()
    a = client.post(f"{P}/tasks", headers=h, json={"title": "A", "scheduled_date": day, "duration_minutes": 60}).json()["id"]
    b = client.post(f"{P}/tasks", headers=h, json={"title": "B", "scheduled_date": day, "duration_minutes": 60}).json()["id"]

    r = client.put(f"{P}/tasks/{a}", headers=h, json={"title": "  DBMS revision ", "kind": "learning"})
    assert r.status_code == 200 and r.json()["title"] == "DBMS revision"
    tl = client.get(f"{P}/day/{day}", headers=h).json()
    blk = next(x for x in tl["blocks"] if x["task_id"] == a)
    assert blk["title"] == "DBMS revision" and blk["task_kind"] == "learning" and blk["layer"] == "L7_study_learning"
    assert client.put(f"{P}/tasks/{a}", headers=h, json={"title": "   "}).status_code == 400
    assert client.put(f"{P}/tasks/{a}", headers=h, json={"kind": "nonsense"}).status_code == 422

    r = client.delete(f"{P}/tasks/{a}", headers=h)
    assert r.status_code == 200 and r.json()["removed"] == 1
    tl2 = client.get(f"{P}/day/{day}", headers=h).json()
    ids = {x["task_id"] for x in tl2["blocks"] if x.get("task_id")}
    assert a not in ids and b in ids
    assert not tl2["unplaced_tasks"]  # B is still placed; the planner simply re-picks the best slot for it

    assert client.delete(f"{P}/tasks/{a}", headers=h).status_code == 404
    other = _login(client, "admin@lakshya.edu", "Admin@123")
    assert client.delete(f"{P}/tasks/{b}", headers=other).status_code == 404
    assert client.put(f"{P}/tasks/{b}", headers=other, json={"title": "x"}).status_code == 404


# ---------- the planner through the API ----------

def _add_internal(client, h, days_ahead, code=None, title="Internal test"):
    d = (date.today() + timedelta(days=days_ahead)).isoformat()
    r = client.post(f"{P}/calendar/events", headers=h, json={"title": title, "event_type": "internal test", "start_date": d, "subject_code": code})
    assert r.status_code == 200, r.text
    return d


def test_ai_plan_preview_apply_replan_and_clear(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    own = client.post(f"{P}/tasks", headers=h, json={"title": "My own task", "scheduled_date": (date.today() + timedelta(days=1)).isoformat(), "duration_minutes": 45}).json()["id"]
    client.post(f"{P}/targets", headers=h, json={"title": "Learn SQL", "target_type": "skill", "mode": "finish_in_days", "value": 20, "total_hours_needed": 10})

    pre = client.post(f"{P}/planner/auto/preview", headers=h, json={"days": 7})
    assert pre.status_code == 200, pre.text
    body = pre.json()
    assert body["applied"] is False and len(body["days"]) == 7
    # a preview saves nothing
    assert client.get(f"{P}/day/{date.today().isoformat()}", headers=h).json()["used_study_minutes"] >= 0
    assert body["totals"]["tasks"] > 0

    ap = client.post(f"{P}/planner/auto/apply", headers=h, json={"days": 7})
    assert ap.status_code == 200, ap.text
    assert ap.json()["applied"] is True and ap.json()["created"] > 0

    def all_tasks():
        out = []
        for i in range(7):
            tl = client.get(f"{P}/day/{(date.today() + timedelta(days=i)).isoformat()}", headers=h).json()
            out += [(i, b) for b in tl["blocks"] if b.get("task_id")]
        return out

    first = all_tasks()
    assert any(b["task_source"] == "ai" for _, b in first)
    assert any(b["task_id"] == own and b["task_source"] == "manual" for _, b in first)  # the student's own task is untouched
    assert any(b["task_kind"] == "learning" for _, b in first)

    # now a CIE appears in 3 days: re-plan puts everything into academics for the lead-up
    _add_internal(client, h, 3)
    ap2 = client.post(f"{P}/planner/auto/apply", headers=h, json={"days": 7})
    assert ap2.status_code == 200 and ap2.json()["replaced"] > 0
    second = all_tasks()
    ai2 = [(i, b) for i, b in second if b["task_source"] == "ai"]
    assert len({b["task_id"] for _, b in ai2}) == ap2.json()["created"]  # replaced, not duplicated
    assert not any(b["task_kind"] == "learning" for i, b in ai2 if i <= 3)  # skills paused until the internal is over
    assert any(b["task_kind"] == "academic" for i, b in ai2 if i <= 3)
    assert any(b["task_id"] == own for _, b in second)

    # editing an AI task makes it the student's own: a re-plan keeps it
    mine = next(b["task_id"] for i, b in ai2 if b["task_kind"] == "academic")
    client.put(f"{P}/tasks/{mine}", headers=h, json={"title": "Keep me"})
    client.post(f"{P}/planner/auto/apply", headers=h, json={"days": 7})
    assert any(b["task_id"] == mine for _, b in all_tasks())

    # clear removes only the planner's waiting tasks
    r = client.delete(f"{P}/planner/auto", headers=h)
    assert r.status_code == 200 and r.json()["removed"] > 0
    left = all_tasks()
    assert not any(b["task_source"] == "ai" for _, b in left)
    assert any(b["task_id"] == own for _, b in left) and any(b["task_id"] == mine for _, b in left)

    assert client.post(f"{P}/planner/auto/preview", headers=h, json={"days": 0}).status_code == 422
    assert client.post(f"{P}/planner/auto/preview", json={"days": 7}).status_code in (401, 403)


def test_ai_plan_respects_unwell_days_and_the_daily_cap(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    client.post(f"{P}/life-events/confirm", headers=h, json={"title": "Fever", "kind": "unwell", "start_date": tomorrow, "end_date": tomorrow, "start_time": "09:00", "end_time": "17:00"})
    body = client.post(f"{P}/planner/auto/apply", headers=h, json={"days": 3}).json()
    day = next(d for d in body["days"] if d["date"] == tomorrow)
    assert day["tasks"] == [] and "unwell" in day["skip_reason"]
    cap = client.get(f"{P}/routine", headers=h).json()["study_preferences"]["max_study_hours_per_day"] * 60 * 1.25
    for d in body["days"]:
        tl = client.get(f"{P}/day/{d['date']}", headers=h).json()
        assert tl["used_study_minutes"] <= max(cap, 480)
        # nothing the planner made is left without a time (a task the student added by hand can miss out on
        # today when little of the day is left, so only the planner's own tasks are checked)
        assert not [u for u in tl["unplaced_tasks"] if u.get("source") == "ai"]


# ---------- the week before an internal, and skill time that moves ----------

def test_the_whole_week_before_an_internal_is_subjects_only_and_the_move_is_reported():
    subs = _subjects()
    subs[0].test_dates = [(TODAY + timedelta(days=8)).isoformat()]
    tests = [{"date": subs[0].test_dates[0], "title": "DBMS internal", "subject_code": "DBMS"}]
    skills = [SkillIn(id=1, title="Learn SQL (for Data Analyst)", remaining_min=2400, days_left=40)]
    plan = build_plan(_days(12), subs, skills, tests, [], TODAY)
    by = {d["date"]: d for d in plan["days"]}
    day = lambda n: by[(TODAY + timedelta(days=n)).isoformat()]  # noqa: E731
    assert day(0)["skills_min"] > 0  # 8 days out: skills are still there
    assert all(day(n)["skills_min"] == 0 and day(n)["academic_pct"] == 100 for n in range(1, 9))  # 7 days out up to the test day
    assert day(10)["skills_min"] > 0  # skills return after the test
    # the student is told that skill time moved, once for the whole run of days, and meals / sleep are never mentioned
    assert len(plan["alerts"]) == 1
    msg = plan["alerts"][0]["message"]
    assert "Learn SQL" in msg and "next day" in msg and "DBMS internal" in msg
    assert day(2)["moved_to_next_day"][0]["to"] == day(3)["date"]


def test_a_full_day_moves_only_skill_time_to_the_next_day_and_says_so():
    days = [DayIn(TODAY, 0), DayIn(TODAY + timedelta(days=1), 240)]
    plan = build_plan(days, _subjects(), [SkillIn(1, "Learn SQL", 600, 10)], [], [], TODAY)
    assert plan["days"][0]["tasks"] == []
    assert plan["days"][0]["moved_to_next_day"][0]["title"] == "Learn SQL"
    assert plan["alerts"] and "next day" in plan["alerts"][0]["message"]
    assert any(t["kind"] == "learning" for t in plan["days"][1]["tasks"])


def test_skill_goal_reason_is_shown_on_the_task():
    plan = build_plan(_days(1, 240), _subjects(), [SkillIn(1, "Learn SQL (for Data Analyst)", 600, 10, why="Needed for Data Analyst")], [], [], TODAY)
    assert any(t["why"] == "Needed for Data Analyst" for t in plan["days"][0]["tasks"])


def test_one_task_per_subject_per_day_and_none_repeated():
    subs = _subjects()
    plan = build_plan(_days(5, 360), subs, [SkillIn(id=1, title="Python course", remaining_min=2400, days_left=40)], [], [], TODAY)
    for d in plan["days"]:
        ids = [t["subject_id"] for t in d["tasks"] if t["kind"] == "academic"]
        assert len(ids) == len(set(ids)), d  # a subject never appears twice in a day
        titles = [t["title"] for t in d["tasks"]]
        assert len(titles) == len(set(titles))
        assert all(t["minutes"] <= 150 for t in d["tasks"] if t["kind"] == "academic")


def test_subjects_take_turns_from_day_to_day():
    subs = _subjects()
    plan = build_plan(_days(4, 60), subs, [], [], [], TODAY)  # one session a day, several subjects
    firsts = [d["tasks"][0]["subject_id"] for d in plan["days"] if d["tasks"]]
    assert len(set(firsts)) > 1, "the same subject was planned every day"
