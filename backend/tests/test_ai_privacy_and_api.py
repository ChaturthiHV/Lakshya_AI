"""Integration tests for AI privacy rules, auth/RBAC, admin cascades, and student API flows."""
from app.services.ai_service import sanitize_ai_payload


def _login(client, email, password):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return r.json()["access_token"]


def test_no_personal_data_rule_for_ai():
    dirty = {
        "pseudonym_id": "stu_abc123",
        "email": "ananya@lakshya.edu",
        "name": "Ananya Sharma",
        "user_id": 42,
        "topic": "Normalisation",
    }
    clean = sanitize_ai_payload(dirty)
    assert "email" not in clean
    assert "name" not in clean
    assert "user_id" not in clean
    assert clean["pseudonym_id"] == "stu_abc123"
    assert clean["topic"] == "Normalisation"


def test_rbac_and_scoped_admin(db_and_client):
    client, _ = db_and_client
    stu_tok = _login(client, "ananya@lakshya.edu", "Student@123")
    r_forbidden = client.get("/api/admin/overview", headers={"Authorization": f"Bearer {stu_tok}"})
    assert r_forbidden.status_code == 403

    # College admin (college_id=1) cannot create a drive for college_id=2
    c_admin_tok = _login(client, "admin@lakshya.edu", "Admin@123")
    r_scope = client.post(
        "/api/admin/career/drives",
        headers={"Authorization": f"Bearer {c_admin_tok}"},
        json={"college_id": 2, "company_name": "OtherCo", "role": "SDE"},
    )
    assert r_scope.status_code == 403


def test_student_study_career_and_planning_flows(db_and_client):
    client, _ = db_and_client
    tok = _login(client, "ananya@lakshya.edu", "Student@123")
    h = {"Authorization": f"Bearer {tok}"}

    # Dashboard + Subjects
    dash = client.get("/api/student/planning/dashboard", headers=h)
    assert dash.status_code == 200
    assert "balance" in dash.json()

    subs = client.get("/api/student/academic/subjects", headers=h)
    assert subs.status_code == 200
    assert len(subs.json()) >= 4

    # AI opt-out works and falls back gracefully
    client.put("/api/auth/consent", headers=h, json={"consent_accepted": True, "ai_enabled": False})
    exp = client.post("/api/student/academic/ai/explain", headers=h, json={"module_id": 3, "topic": "Normalisation"})
    assert exp.status_code == 200
    assert exp.json()["ai_used"] is False
    assert "Module 3 notes" in exp.json()["source"]

    # Diagnostic quiz grades & overrides skill claim
    quiz = client.get("/api/student/career/diagnostic/1", headers=h).json()
    ans = {str(q["id"]): (q["options"][1] if q["q_type"] == "mcq" and len(q["options"]) > 1 else "Indexes speed up SELECT lookups using B+ trees") for q in quiz["questions"]}
    sub_res = client.post("/api/student/career/diagnostic/submit", headers=h, json={"skill_id": 1, "answers": ans})
    assert sub_res.status_code == 200
    assert sub_res.json()["verified_level"] >= 1

    # Paste a JD
    jd_res = client.post("/api/student/career/paste-jd", headers=h, json={"title": "Analyst", "jd_text": "We need SQL, Excel and Power BI skills."})
    assert jd_res.status_code == 200
    assert "SQL" in jd_res.json()["matched_skills"]

    # Life event preview & confirm + undo
    today_iso = dash.json()["week_streak"][0]["date"]
    prev = client.post("/api/student/planning/life-events/preview", headers=h, json={"title": "Fest", "kind": "function", "start_date": today_iso, "start_time": "10:00", "end_time": "18:00"})
    assert prev.status_code == 200
    conf = client.post("/api/student/planning/life-events/confirm", headers=h, json={"title": "Fest", "kind": "function", "start_date": today_iso, "start_time": "10:00", "end_time": "18:00"})
    assert conf.status_code == 200
    undo = client.post("/api/student/planning/reschedule/undo", headers=h)
    assert undo.status_code == 200


def test_admin_cycle_rejection_and_dependents_warning(db_and_client):
    client, _ = db_and_client
    s_tok = _login(client, "superadmin@lakshya.edu", "Admin@123")
    h = {"Authorization": f"Bearer {s_tok}"}

    # Power BI (5) already depends on SQL (1); making SQL depend on Power BI creates a cycle
    cyc = client.post("/api/admin/career/skills/1/prerequisites/5", headers=h)
    assert cyc.status_code == 400
    assert "cycle" in cyc.json()["detail"].lower()

    # Dependents warning on subject 1 before delete
    dep = client.get("/api/admin/dependents/subjects/1", headers=h)
    assert dep.status_code == 200
    assert dep.json()["has_dependents"] is True
    delete_blocked = client.delete("/api/admin/academic/subjects/1", headers=h)
    assert delete_blocked.status_code == 409
