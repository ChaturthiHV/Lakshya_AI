"""Roster-based student registration and the approved-admin registration."""
from __future__ import annotations

from app.services.roster_loader import load_roster
from tests.otp_helpers import OTP_OUTBOX, admin_otp, student_otp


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

    bad = client.post("/api/auth/student/register", json={"roster_id": d["id"], "otp": student_otp(client, d["id"]), "password": "Passw0rd!", "confirm_password": "Different1"})
    assert bad.status_code == 400
    # registration needs the emailed OTP: none / wrong / right
    no_otp = client.post("/api/auth/student/register", json={"roster_id": d["id"], "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
    assert no_otp.status_code == 422
    good = student_otp(client, d["id"])
    wrong = "000000" if good != "000000" else "111111"
    wr = client.post("/api/auth/student/register", json={"roster_id": d["id"], "otp": wrong, "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
    assert wr.status_code == 400 and "Incorrect" in wr.json()["detail"]
    ok = client.post("/api/auth/student/register", json={"roster_id": d["id"], "otp": good, "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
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
    again = client.post("/api/auth/student/register", json={"roster_id": d["id"], "otp": good, "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
    assert again.status_code == 400
    assert client.post("/api/auth/student/send-otp", json={"roster_id": d["id"]}).status_code == 400
    # login works on student portal only
    assert client.post("/api/auth/login", json={"email": d["email"], "password": "Passw0rd!", "portal": "student"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": d["email"], "password": "Passw0rd!", "portal": "admin"}).status_code == 403

    # Non-CSE student (AIML) gets AIML branch_id, not CSE fallback
    aiml_hits = client.get("/api/auth/roster/search", params={"semester": 7, "branch": "AIML", "q": "4CB23AI001"}).json()
    assert len(aiml_hits) == 1
    aiml_reg = client.post("/api/auth/student/register", json={"roster_id": aiml_hits[0]["id"], "otp": student_otp(client, aiml_hits[0]["id"]), "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
    assert aiml_reg.status_code == 201
    meta = client.get("/api/auth/meta").json()
    aiml_branch = next(b for b in meta["branches"] if b["code"] == "AIML")
    assert aiml_reg.json()["user"]["profile"]["branch_id"] == aiml_branch["id"]


def test_admin_register_only_for_chaturthi(db_and_client):
    client = _setup(db_and_client)
    pre = client.get("/api/auth/admin/prefill").json()
    assert pre["email"] == "chaturthihvphotos@gmail.com" and not pre["registered"]
    body = {"name": "Chaturthi", "email": pre["email"], "phone": "8105406326", "password": "Admin@2026", "confirm_password": "Admin@2026"}
    body["otp"] = admin_otp(client)
    assert client.post("/api/auth/admin/register", json={**body, "otp": "999999" if body["otp"] != "999999" else "888888"}).status_code == 400
    assert client.post("/api/auth/admin/register", json={**body, "email": "someone@else.com"}).status_code == 403
    assert client.post("/api/auth/admin/register", json={**body, "confirm_password": "nope-nope1"}).status_code == 400
    r = client.post("/api/auth/admin/register", json=body)
    assert r.status_code == 201 and r.json()["user"]["role"] == "college_admin"
    assert client.post("/api/auth/admin/register", json=body).status_code == 400
    assert client.post("/api/auth/login", json={"email": pre["email"], "password": "Admin@2026", "portal": "admin"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": pre["email"], "password": "Admin@2026", "portal": "student"}).status_code == 403


def test_otp_expiry_attempts_and_single_use(db_and_client):
    from datetime import datetime, timedelta, timezone

    from app.models import EmailOTP

    client = _setup(db_and_client)
    _, Session = db_and_client
    hit = client.get("/api/auth/roster/search", params={"semester": 7, "branch": "CSE", "q": "4CB23CS001"}).json()[0]
    pw = {"password": "Passw0rd!", "confirm_password": "Passw0rd!"}
    sent = client.post("/api/auth/student/send-otp", json={"roster_id": hit["id"]}).json()
    assert sent["sent"] and "@" in sent["email_hint"] and "avankitha" not in sent["email_hint"]
    code = OTP_OUTBOX["avankitha.10a@gmail.com"]
    bad = "000000" if code != "000000" else "111111"

    # 5 wrong tries lock the code, even the right one is then refused
    for _ in range(5):
        assert client.post("/api/auth/student/register", json={"roster_id": hit["id"], "otp": bad, **pw}).status_code == 400
    assert client.post("/api/auth/student/register", json={"roster_id": hit["id"], "otp": code, **pw}).status_code == 429

    # a fresh code works once, and an expired one does not
    client.post("/api/auth/student/send-otp", json={"roster_id": hit["id"]})
    code2 = OTP_OUTBOX["avankitha.10a@gmail.com"]
    db = Session()
    row = db.query(EmailOTP).filter(EmailOTP.consumed == False).order_by(EmailOTP.id.desc()).first()  # noqa: E712
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()
    assert client.post("/api/auth/student/register", json={"roster_id": hit["id"], "otp": code2, **pw}).status_code == 400
    client.post("/api/auth/student/send-otp", json={"roster_id": hit["id"]})
    code3 = OTP_OUTBOX["avankitha.10a@gmail.com"]
    assert client.post("/api/auth/student/register", json={"roster_id": hit["id"], "otp": code3, **pw}).status_code == 201


def test_otp_requires_brevo_outside_development(monkeypatch):
    import pytest
    from fastapi import HTTPException

    from app.core.config import get_settings
    from app.services import email_service

    monkeypatch.undo()  # use the real sender, not the autouse fake
    get_settings.cache_clear()
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("BREVO_API_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(HTTPException) as e:
        email_service.send_otp_email("a@b.com", "A", "123456", 10)
    assert e.value.status_code == 503
    get_settings.cache_clear()


def test_delete_account_keeps_college_list_entry_and_allows_reregister(db_and_client):
    from app.models import StudentRoster, User

    client = _setup(db_and_client)
    _, Session = db_and_client
    hit = client.get("/api/auth/roster/search", params={"semester": 7, "branch": "CSE", "q": "4CB23CS001"}).json()[0]
    reg = client.post("/api/auth/student/register", json={"roster_id": hit["id"], "otp": student_otp(client, hit["id"]), "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
    assert reg.status_code == 201
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert client.delete("/api/auth/account", headers=h).status_code == 200

    db = Session()
    row = db.get(StudentRoster, hit["id"])
    assert row is not None and row.registered_user_id is None  # admin-added details are still there
    assert row.email == "avankitha.10a@gmail.com" and row.usn == "4CB23CS001" and row.phone == "7406982377"
    assert db.query(User).filter(User.email == row.email).first() is None  # account itself is gone
    db.close()

    # old password no longer works; registering again with a new password does
    assert client.post("/api/auth/login", json={"email": "avankitha.10a@gmail.com", "password": "Passw0rd!", "portal": "student"}).status_code == 401
    again = client.post("/api/auth/student/register", json={"roster_id": hit["id"], "otp": student_otp(client, hit["id"]), "password": "NewPass#99", "confirm_password": "NewPass#99"})
    assert again.status_code == 201
    assert client.post("/api/auth/login", json={"email": "avankitha.10a@gmail.com", "password": "NewPass#99", "portal": "student"}).status_code == 200
