"""Roster-based student registration and the approved-admin registration."""
from __future__ import annotations

from app.services.roster_loader import load_roster


def _setup(db_and_client):
    client, Session = db_and_client
    db = Session()
    load_roster(db)
    db.close()
    return client


def test_student_register_flow(db_and_client):
    client = _setup(db_and_client)
    opts = client.get("/api/auth/roster/options").json()
    assert {s["semester"] for s in opts["semesters"]} == {3, 5, 7}
    assert opts["total_students"] == 1432
    assert set(opts["all_branches"]) == {"AIML", "CSBS", "CSD", "CSE", "ECE", "ISE"}

    # All 191 Sem 7 CSE students load without a 40-row cap
    all_cse7 = client.get("/api/auth/roster/search", params={"semester": 7, "branch": "CSE"}).json()
    assert len(all_cse7) == 191

    hits = client.get("/api/auth/roster/search", params={"semester": 7, "branch": "CSE", "q": "4CB23CS001"}).json()
    assert len(hits) == 1
    d = client.get(f"/api/auth/roster/{hits[0]['id']}").json()
    assert d["email"] == "avankitha.10a@gmail.com" and d["phone"] == "7406982377"

    bad = client.post("/api/auth/student/register", json={"roster_id": d["id"], "password": "Passw0rd!", "confirm_password": "Different1"})
    assert bad.status_code == 400
    ok = client.post("/api/auth/student/register", json={"roster_id": d["id"], "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
    assert ok.status_code == 201
    u = ok.json()["user"]
    assert u["role"] == "student" and u["profile"]["semester"] == 7 and u["usn"] == "4CB23CS001"
    assert u["profile"]["profile_completed"] is False

    # Complete profile + class timetable slot + academic calendar event
    tok = ok.json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    slot_res = client.post("/api/student/planning/timetable/slots", headers=h, json={"day_of_week": 0, "start_time": "09:00", "end_time": "10:00", "label": "DBMS"})
    assert slot_res.status_code == 200
    slots = client.get("/api/student/planning/timetable/slots", headers=h).json()
    assert len(slots) == 1 and slots[0]["label"] == "DBMS"
    assert client.delete(f"/api/student/planning/timetable/slots/{slots[0]['id']}", headers=h).status_code == 200
    # a new student has not answered the daily-routine questions yet: defaults apply and the planner asks
    rt = client.get("/api/student/planning/routine", headers=h).json()["profiles"]
    assert rt["college_day"]["saved"] is False and rt["college_day"]["snacks_time"] == "17:30"
    assert client.put("/api/auth/profile", headers=h, json={"weekly_study_hours": 28, "career_goal_ids": [1, 2], "profile_completed": True}).json()["profile"]["profile_completed"] is True

    # Multiple known skills + multiple career goals gap + auto-generated skill quiz tier
    assert client.put("/api/student/career/skills/known", headers=h, json={"skill_ids": [1, 6]}).status_code == 200
    sk_dash = client.get("/api/student/career/skills", headers=h).json()
    assert sk_dash["selected_goal_ids"] == [1, 2]
    assert len(sk_dash["goal_gaps"]) == 2
    assert all("missing_skills" in g and "required_skills" in g for g in sk_dash["goal_gaps"])

    # Skill 6 (Git) auto-generates up to 30 Beginner/Intermediate/Advanced questions
    git_quiz = client.get("/api/student/career/diagnostic/6", headers=h).json()
    assert 3 <= len(git_quiz["questions"]) <= 30
    git_ans = {str(q["id"]): q["options"][0] for q in git_quiz["questions"]}
    git_res = client.post("/api/student/career/diagnostic/submit", headers=h, json={"skill_id": 6, "answers": git_ans}).json()
    assert git_res["verified_tier"] in {"Beginner", "Intermediate", "Advanced"}

    # Career goal breakdown splits into skills_i_know and skills_to_learn (completely new)
    sk_dash2 = client.get("/api/student/career/skills", headers=h).json()
    wd_gap = next(g for g in sk_dash2["goal_gaps"] if g["goal_id"] == 2)
    # A skill only leaves the gap when its quiz is passed at Intermediate or above. This quiz was answered with
    # "always option A", so Git must be classified either way, never silently dropped.
    git_item = next(s for s in wd_gap["required_skills"] if s["skill_name"] == "Git")
    assert git_item["status"] in {"needs_practice", "verified"}
    assert git_item["is_known"] == (git_item["status"] == "verified")
    assert any(s["skill_name"] == "React" for s in wd_gap["skills_to_learn"])

    # Focused learning roadmap maps known skills -> ready/locked skills with topics to study
    rm = sk_dash2["learning_roadmap"]
    assert rm["is_starter_preview"] is False
    assert rm["summary"]["known_count"] >= 1
    assert len(rm["stages"]) >= 1
    all_rm_items = [it for st in rm["stages"] for it in st["items"]]
    assert any(it["skill_name"] == "React" and it["status"] == "ready" and len(it["topics_to_study"]) >= 4 for it in all_rm_items)
    assert any(it["skill_name"] == "Git" and it["status"] == "known" for it in all_rm_items)

    # Student proposes a new skill & career goal; hidden until admin accepts
    sug_s = client.post("/api/student/career/skills/suggest", headers=h, json={"name": "FastAPI", "category": "Backend"})
    assert sug_s.status_code == 200 and sug_s.json()["status"] == "pending_approval"
    new_sid = sug_s.json()["skill"]["id"]
    assert all(s["id"] != new_sid for s in client.get("/api/student/career/skills", headers=h).json()["skills"])

    sug_g = client.post("/api/student/career/goals/suggest", headers=h, json={"name": "Backend API Engineer", "skill_ids": [1, new_sid]})
    assert sug_g.status_code == 200 and sug_g.json()["status"] == "pending_approval"
    new_gid = sug_g.json()["goal"]["id"]
    assert all(g["id"] != new_gid for g in client.get("/api/auth/meta").json()["goals"])

    # Admin accepts both -> now visible to all students
    adm_tok = client.post("/api/auth/login", json={"email": "admin@lakshya.edu", "password": "Admin@123", "portal": "admin"}).json()["access_token"]
    ah = {"Authorization": f"Bearer {adm_tok}"}
    assert client.put(f"/api/admin/career/skills/{new_sid}/review?status_val=Published", headers=ah).status_code == 200
    assert client.put(f"/api/admin/career/goals/{new_gid}/review?status_val=Published", headers=ah).status_code == 200
    assert any(s["id"] == new_sid for s in client.get("/api/student/career/skills", headers=h).json()["skills"])
    assert any(g["id"] == new_gid for g in client.get("/api/auth/meta").json()["goals"])
    # same student again is refused
    again = client.post("/api/auth/student/register", json={"roster_id": d["id"], "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
    assert again.status_code == 400
    # login works on student portal only
    assert client.post("/api/auth/login", json={"email": d["email"], "password": "Passw0rd!", "portal": "student"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": d["email"], "password": "Passw0rd!", "portal": "admin"}).status_code == 403

    # Non-CSE student (AIML) gets AIML branch_id, not CSE fallback
    aiml_hits = client.get("/api/auth/roster/search", params={"semester": 7, "branch": "AIML", "q": "4CB23AI001"}).json()
    assert len(aiml_hits) == 1
    aiml_reg = client.post("/api/auth/student/register", json={"roster_id": aiml_hits[0]["id"], "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
    assert aiml_reg.status_code == 201
    meta = client.get("/api/auth/meta").json()
    aiml_branch = next(b for b in meta["branches"] if b["code"] == "AIML")
    assert aiml_reg.json()["user"]["profile"]["branch_id"] == aiml_branch["id"]


def test_admin_register_only_for_chaturthi(db_and_client):
    client = _setup(db_and_client)
    pre = client.get("/api/auth/admin/prefill").json()
    assert pre["email"] == "chaturthihvphotos@gmail.com" and not pre["registered"]
    body = {"name": "Chaturthi", "email": pre["email"], "phone": "8105406326", "password": "Admin@2026", "confirm_password": "Admin@2026"}
    assert client.post("/api/auth/admin/register", json={**body, "email": "someone@else.com"}).status_code == 403
    assert client.post("/api/auth/admin/register", json={**body, "confirm_password": "nope-nope1"}).status_code == 400
    r = client.post("/api/auth/admin/register", json=body)
    assert r.status_code == 201 and r.json()["user"]["role"] == "college_admin"
    assert client.post("/api/auth/admin/register", json=body).status_code == 400
    assert client.post("/api/auth/login", json={"email": pre["email"], "password": "Admin@2026", "portal": "admin"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": pre["email"], "password": "Admin@2026", "portal": "student"}).status_code == 403
