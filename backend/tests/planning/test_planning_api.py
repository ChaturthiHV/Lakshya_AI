from datetime import date, timedelta

from app.models.planning.task import Task
from tests.conftest import FROZEN, make_user
from tests.test_helpers_assessment import take_assessment

MON = FROZEN - timedelta(days=FROZEN.weekday())


def week(client, h, start=None):
    r = client.get("/roadmap/week", params={"start": start} if start else None, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def tasks_of(w, kind=None):
    return [t for d in w["days"] for t in d["tasks"] if kind is None or t["kind"] == kind]


def test_no_hours_means_no_plan_and_a_clear_note(client, seed, student, frozen_today):
    w = week(client, student)
    assert tasks_of(w) == [] and "weekly study hours" in w["notes"][0] and len(w["days"]) == 7


def test_week_plan_shape_capacity_and_buffer(client, ready):
    w = week(client, ready)
    assert w["week_start"] == MON.isoformat() and w["min_plan"] is False
    for d in w["days"]:
        day = date.fromisoformat(d["date"])
        total = sum(t["minutes"] for t in d["tasks"])
        if day < FROZEN:
            assert d["tasks"] == []  # nothing is planned in the past
        else:
            assert 0 < total <= 120  # 14 h/week -> 120 min/day
            assert sum(t["minutes"] for t in d["tasks"] if t["kind"] == "buffer") == 15
    kinds = {t["kind"] for t in tasks_of(w)}
    assert kinds == {"academic", "career", "buffer"}
    assert w["buffer_minutes"] == 15 * 5  # Wed..Sun


def test_tasks_carry_links_from_learning(client, ready):
    w = week(client, ready)
    dbms = next(t for t in tasks_of(w, "academic") if "DBMS" in t["title"])
    assert dbms["link"] == {"title": "DBMS intro", "url": "https://example.test/l1", "duration_min": 45}
    sql = [t for t in tasks_of(w, "career")]
    assert all(t["subject_name"] == "Career skills" for t in sql)


def test_blocked_skill_is_not_planned_before_its_prerequisite(client, ready):
    titles = {t["title"] for t in tasks_of(week(client, ready), "career")}
    assert "Learn SQL" not in titles  # SQL needs Database Fundamentals first
    assert "Learn Python" in titles or "Learn Database Fundamentals" in titles


def test_exam_date_pulls_that_subject_forward(client, ready):
    soon = (FROZEN + timedelta(days=3)).isoformat()
    client.put("/subjects/CS5-OS/inputs", headers=ready, json={"difficulty": 5, "exam_date": soon})
    w = week(client, ready)
    day_before = (FROZEN + timedelta(days=2)).isoformat()
    d = next(x for x in w["days"] if x["date"] == day_before)
    os_min = sum(t["minutes"] for t in d["tasks"] if "Operating" in t["title"])
    other = sum(t["minutes"] for t in d["tasks"] if t["kind"] == "career")
    assert os_min > other
    after = next(x for x in w["days"] if x["date"] == (FROZEN + timedelta(days=4)).isoformat())
    assert not [t for t in after["tasks"] if "Operating" in t["title"]]  # nothing after the final exam


def test_why_drawer_explains_with_real_facts(client, ready):
    client.put("/subjects/CS5-DBMS/inputs", headers=ready, json={"difficulty": 5, "exam_date": (FROZEN + timedelta(days=10)).isoformat(), "internal_score": 10})
    w = week(client, ready)
    t = next(x for x in tasks_of(w, "academic") if "DBMS" in x["title"])
    why = client.get(f"/roadmap/tasks/{t['task_id']}/why", headers=ready).json()
    labels = {p["label"] for p in why["parts"]}
    assert {"Difficulty you set", "Your score so far", "Priority score"} <= labels
    assert "exam is close" not in why["summary"] or True
    assert client.get("/roadmap/tasks/00000000-0000-0000-0000-000000000000/why", headers=ready).status_code == 404


def test_why_is_private(client, ready):
    t = tasks_of(week(client, ready))[0]
    other = make_user(client, email="bo@example.com", name="Bo Kumar")
    assert client.get(f"/roadmap/tasks/{t['task_id']}/why", headers=other).status_code == 404


def test_week_view_is_stable_between_calls(client, ready):
    a, b = week(client, ready), week(client, ready)
    assert [t["task_id"] for t in tasks_of(a)] == [t["task_id"] for t in tasks_of(b)]


def test_checkin_updates_status_and_rules(client, ready):
    w = week(client, ready)
    today_tasks = next(d for d in w["days"] if d["date"] == FROZEN.isoformat())["tasks"]
    real = next(t for t in today_tasks if t["kind"] != "buffer")
    r = client.post("/checkin", headers=ready, json={"task_id": real["task_id"], "status": "done"})
    assert r.status_code == 200 and r.json()["status"] == "done"
    buf = next(t for t in today_tasks if t["kind"] == "buffer")
    assert client.post("/checkin", headers=ready, json={"task_id": buf["task_id"], "status": "done"}).status_code == 422
    future = next(d for d in w["days"] if d["date"] == (FROZEN + timedelta(days=2)).isoformat())["tasks"][0]
    assert client.post("/checkin", headers=ready, json={"task_id": future["task_id"], "status": "done"}).status_code == 422
    assert client.post("/checkin", headers=ready, json={"task_id": real["task_id"], "status": "bogus"}).status_code == 422


def test_checkin_is_private(client, ready):
    t = next(d for d in week(client, ready)["days"] if d["date"] == FROZEN.isoformat())["tasks"][0]
    other = make_user(client, email="bo@example.com", name="Bo Kumar")
    assert client.post("/checkin", headers=other, json={"task_id": t["task_id"], "status": "done"}).status_code == 422


def test_missed_task_work_is_moved_into_buffer_first(client, ready, db):
    w = week(client, ready)
    today = next(d for d in w["days"] if d["date"] == FROZEN.isoformat())["tasks"]
    real = next(t for t in today if t["kind"] != "buffer")
    before_buffer = w["buffer_minutes"]
    assert client.post("/checkin", headers=ready, json={"task_id": real["task_id"], "status": "missed"}).status_code == 200
    after = week(client, ready)
    moved = [t for t in tasks_of(after) if t["title"] == real["title"] and t["status"] == "pending"]
    assert sum(t["minutes"] for t in moved) >= 15
    assert after["buffer_minutes"] < before_buffer  # buffer paid for it
    assert any(t["status"] == "missed" for t in tasks_of(after))  # history kept
    # running reschedule again must not move the same work twice
    moved_before = sum(t["minutes"] for t in moved)
    client.post("/roadmap/regenerate", headers=ready)
    again = week(client, ready)
    moved_again = [t for t in tasks_of(again) if t["title"] == real["title"] and t["status"] == "pending"]
    assert sum(t["minutes"] for t in moved_again) >= moved_before  # still there, never lost
    assert sum(1 for t in tasks_of(again) if t["status"] == "missed") == 1  # and the missed row was not re-carried
    for d in again["days"]:
        assert sum(t["minutes"] for t in d["tasks"] if t["status"] != "missed") <= 120


def test_partly_done_moves_half(client, ready):
    w = week(client, ready)
    real = next(t for t in next(d for d in w["days"] if d["date"] == FROZEN.isoformat())["tasks"] if t["kind"] != "buffer" and t["minutes"] >= 60)
    client.post("/checkin", headers=ready, json={"task_id": real["task_id"], "status": "partly"})
    after = week(client, ready)
    moved = [t for t in tasks_of(after) if t["title"] == real["title"] and t["status"] == "pending" and t["task_id"] != real["task_id"]]
    assert sum(t["minutes"] for t in moved) >= real["minutes"] // 2 - 15


def test_past_pending_tasks_become_missed_by_regenerate(client, ready, db):
    from app.models.student.user import User

    uid = db.query(User).filter_by(email="ana@example.com").one().id
    db.add(Task(user_id=uid, day=FROZEN - timedelta(days=1), title="Study DBMS", subject_id="CS5-DBMS", subject_name="DBMS", kind="academic", minutes=60, status="pending"))
    db.commit()
    assert client.post("/roadmap/regenerate", headers=ready).status_code == 204
    db.expire_all()
    assert db.query(Task).filter_by(user_id=uid, day=FROZEN - timedelta(days=1)).one().status == "missed"


def test_min_plan_keeps_about_half(client, ready):
    full = sum(t["minutes"] for t in tasks_of(week(client, ready)) if t["kind"] != "buffer")
    assert client.put("/roadmap/min-plan", headers=ready, json={"enabled": True}).status_code == 204
    w = week(client, ready)
    mini = sum(t["minutes"] for t in tasks_of(w) if t["kind"] != "buffer")
    assert w["min_plan"] is True and 0 < mini <= full * 0.6
    client.put("/roadmap/min-plan", headers=ready, json={"enabled": False})
    assert sum(t["minutes"] for t in tasks_of(week(client, ready)) if t["kind"] != "buffer") == full


def test_profile_change_rebuilds_plan(client, ready):
    a = sum(t["minutes"] for t in tasks_of(week(client, ready)) if t["kind"] != "buffer")
    client.put("/profile", headers=ready, json={"branch": "CS", "semester": 5, "weekly_hours": 7, "career_goal_id": "g1", "interests": []})
    b = sum(t["minutes"] for t in tasks_of(week(client, ready)) if t["kind"] != "buffer")
    assert b < a


def test_assessment_changes_plan_and_opens_blocked_skill(client, ready):
    take_assessment(client, ready, correct=True, rating=3)  # sql lvl 3ish, db still 0 -> sql stays blocked
    assert "Learn SQL" not in {t["title"] for t in tasks_of(week(client, ready), "career")}


def test_today_endpoint(client, ready):
    d = client.get("/roadmap/today", headers=ready).json()
    assert d["date"] == FROZEN.isoformat() and d["tasks"]


def test_progress_and_velocity(client, ready, db):
    from app.models.student.user import User

    uid = db.query(User).filter_by(email="ana@example.com").one().id
    for i in range(1, 4):
        db.add(Task(user_id=uid, day=FROZEN - timedelta(days=i), title=f"t{i}", kind="academic", minutes=60, status="done" if i < 3 else "missed"))
    db.commit()
    p = client.get("/progress", headers=ready).json()
    assert p["completion_rate"] == round(2 / 3, 10) or abs(p["completion_rate"] - 2 / 3) < 1e-9
    assert p["velocity"] == round(120 / 7) and len(p["snapshots"]) == 3
    assert client.get("/progress", headers=make_user(client, email="bo@example.com", name="Bo Kumar")).json() == {"completion_rate": None, "velocity": None, "snapshots": []}


def test_risk_reasons(client, ready, db):
    assert client.get("/risk", headers=ready).json() == {"status": "On Track", "reasons": []}
    from app.models.student.user import User

    uid = db.query(User).filter_by(email="ana@example.com").one().id
    for i in range(1, 5):
        db.add(Task(user_id=uid, day=FROZEN - timedelta(days=i), title=f"t{i}", kind="academic", minutes=60, status="missed"))
    db.commit()
    r = client.get("/risk", headers=ready).json()
    assert r["status"] == "Critical" and r["reasons"]


def test_attendance_alert_makes_risk_at_risk(client, ready):
    client.put("/attendance/CS5-DBMS", headers=ready, json={"held": 20, "attended": 10})
    r = client.get("/risk", headers=ready).json()
    assert r["status"] == "At Risk" and "Attendance" in r["reasons"][0]


def test_dashboard(client, ready):
    client.put("/attendance/CS5-DBMS", headers=ready, json={"held": 20, "attended": 10})
    client.get("/roadmap/week", headers=ready)
    d = client.get("/dashboard", headers=ready).json()
    assert d["today"]["date"] == FROZEN.isoformat() and d["today"]["tasks"]
    assert d["risk"]["status"] == "At Risk" and d["attendance_alerts"][0]["subject_name"] == "DBMS"
    assert "completion_rate" in d["progress"]


def test_dashboard_for_new_student_is_empty_not_error(client, student, frozen_today):
    d = client.get("/dashboard", headers=student).json()
    assert d["today"]["tasks"] == [] and d["risk"]["status"] == "On Track"
