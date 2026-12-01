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
