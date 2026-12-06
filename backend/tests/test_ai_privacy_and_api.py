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

    # AI is always on; trying to switch it off has no effect, and explain still works (offline fallback without a key)
    consent = client.put("/api/auth/consent", headers=h, json={"consent_accepted": True, "ai_enabled": False})
    assert consent.json()["ai_enabled"] is True
    exp = client.post("/api/student/academic/ai/explain", headers=h, json={"module_id": 3, "topic": "Normalisation"})
    assert exp.status_code == 200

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


def test_30q_quizzes_flashcards_history_courses_and_projects(db_and_client):
    client, _ = db_and_client
    tok = _login(client, "ananya@lakshya.edu", "Student@123")
    h = {"Authorization": f"Bearer {tok}"}

    # 1. Chapter quiz: 30 questions & questions change on refresh/retake
    q1 = client.get("/api/student/academic/ai/quiz/3?count=30", headers=h)
    assert q1.status_code == 200
    d1 = q1.json()
    assert len(d1["questions"]) == 30
    prompts1 = [q["prompt"] for q in d1["questions"]]

    q2 = client.get("/api/student/academic/ai/quiz/3?count=30&refresh=true", headers=h)
    assert q2.status_code == 200
    d2 = q2.json()
    assert len(d2["questions"]) == 30
    prompts2 = [q["prompt"] for q in d2["questions"]]
    assert prompts1 != prompts2

    # Submit chapter quiz
    ans_ch = {str(q["id"]): q["options"][0] for q in d2["questions"]}
    sub_ch = client.post(
        "/api/student/academic/ai/quiz/submit",
        headers=h,
        json={"module_id": 3, "attempt_id": d2["attempt_id"], "answers": ans_ch},
    )
    assert sub_ch.status_code == 200
    assert sub_ch.json()["total"] == 30

    # 2. Flashcards & Explain log to AI history
    fc = client.get("/api/student/academic/ai/revision-sheet/3?count=8", headers=h)
    assert fc.status_code == 200
    assert len(fc.json()["flashcards"]) == 8

    exp = client.post("/api/student/academic/ai/explain", headers=h, json={"module_id": 3, "topic": "BCNF"})
    assert exp.status_code == 200

    # 3. Skill diagnostic up to 30 questions -> Beginner / Intermediate / Advanced ranking
    sk_q1 = client.get("/api/student/career/diagnostic/1?count=30", headers=h)
    assert sk_q1.status_code == 200
    sk_d1 = sk_q1.json()
    assert len(sk_d1["questions"]) == 30

    sk_q2 = client.get("/api/student/career/diagnostic/1?count=30&refresh=true", headers=h)
    assert sk_q2.status_code == 200
    sk_d2 = sk_q2.json()
    assert len(sk_d2["questions"]) == 30
    assert [q["prompt"] for q in sk_d1["questions"]] != [q["prompt"] for q in sk_d2["questions"]]

    ans_sk = {str(q["id"]): q["options"][0] for q in sk_d2["questions"]}
    sub_sk = client.post(
        "/api/student/career/diagnostic/submit",
        headers=h,
        json={"skill_id": 1, "attempt_id": sk_d2["attempt_id"], "answers": ans_sk},
    )
    assert sub_sk.status_code == 200
    sub_sk_j = sub_sk.json()
    assert sub_sk_j["total"] == 30
    assert sub_sk_j["verified_tier"] in ("Beginner", "Intermediate", "Advanced")
    assert "tier_breakdown" in sub_sk_j

    # 4. Courses (free only, max 10, goal & skill filtered, auto-updates when new free course arrives) & AI Projects
    co = client.get("/api/student/career/courses?goal_id=1&focus_skills=SQL,Power BI", headers=h)
    assert co.status_code == 200
    co_j = co.json()
    assert "ai_summary" in co_j
    assert len(co_j["top_courses"]) <= 10
    assert all(c["is_free"] is True for c in co_j["top_courses"])
    assert len(co_j["upcoming_courses"]) >= 1

    # Add 8 more free courses (13+ total in DB) -> verify new free course appears & total referred stays <= 10
    adm_tok = _login(client, "superadmin@lakshya.edu", "Admin@123")
    adm_h = {"Authorization": f"Bearer {adm_tok}"}
    for i in range(8):
        client.post(
            "/api/admin/career/courses",
            headers=adm_h,
            json={
                "skill_id": 1,
                "title": f"Extra Free SQL Course #{i + 1}",
                "platform": "freeCodeCamp",
                "url": f"https://example.com/free-sql-{i + 1}",
                "level": 1,
                "duration_hours": 4.0,
                "is_free": True,
            },
        )
    co2 = client.get("/api/student/career/courses?goal_id=1&focus_skills=SQL", headers=h)
    assert co2.status_code == 200
    co2_j = co2.json()
    assert len(co2_j["top_courses"]) == 10
    assert any("Extra Free SQL Course" in c["title"] for c in co2_j["top_courses"])

    pr = client.get("/api/student/career/projects?goal_id=1&focus_skills=SQL", headers=h)
    assert pr.status_code == 200
    pr_list = pr.json()
    assert len(pr_list) >= 1
    # pytest skips real AI calls, so the AI slot holds the template idea; either way the project carries milestones
    assert any(p.get("ai_generated") or p.get("label") == "Template idea (AI unavailable)" for p in pr_list)

    # Custom project milestones & verification
    ai_proj = next(p for p in pr_list if p.get("milestones") and (p.get("ai_generated") or p.get("label") == "Template idea (AI unavailable)"))
    ms_res = client.post(
        "/api/student/career/projects/add-custom-milestones",
        headers=h,
        json={"title": ai_proj["title"], "milestones": ai_proj["milestones"]},
    )
    assert ms_res.status_code == 200
    assert ms_res.json()["created_milestones"] >= 1

    # 5. Copilot & Unified History
    cop = client.post("/api/student/planning/copilot", headers=h, json={"question": "What should I study today?"})
    assert cop.status_code == 200
    cop_h = client.get("/api/student/planning/copilot/history", headers=h)
    assert cop_h.status_code == 200
    assert len(cop_h.json()) >= 1

    hist = client.get("/api/student/history", headers=h)
    assert hist.status_code == 200
    hj = hist.json()
    assert hj["stats"]["total_quizzes"] >= 2
    assert hj["stats"]["total_ai_interactions"] >= 4
    features_seen = {item["feature"] for item in hj["ai_history"]}
    assert {"explain", "flashcards", "copilot", "courses", "projects"}.issubset(features_seen)

    rev = client.get(f"/api/student/history/quiz/{sub_sk_j['attempt_id']}", headers=h)
    assert rev.status_code == 200
    assert len(rev.json()["details"]) == 30
