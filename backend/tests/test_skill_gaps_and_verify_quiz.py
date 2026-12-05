"""Catalog loading, JD-skill matching, quiz difficulty mix, and the 'I know this -> verify quiz -> known' flow."""
import asyncio
import csv
from collections import Counter
from pathlib import Path

from app.models import CareerGoal, Drive, QuizAttempt, Skill, StudentProfile, User
from app.services.ai_service import _quiz_bucket, generate_skill_diagnostic_questions, skill_quiz_plan
from app.services.campus_recruiters_loader import split_skills
from app.services.catalog_loader import CSV_DIR, load_catalog
from app.services.graph_matching import extract_skills_with_rapidfuzz, resolve_requirement_terms

H = lambda tok: {"Authorization": f"Bearer {tok}"}  # noqa: E731


def _login(client, email="ananya@lakshya.edu", password="Student@123"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return r.json()["access_token"]


def _catalog_skills():
    rows = list(csv.DictReader(open(CSV_DIR / "01_skills.csv", encoding="utf-8-sig")))
    return [{"id": i, "name": r["name"]} for i, r in enumerate(rows, 1)]


# ---------- catalog ----------
def test_startup_style_load_adds_every_csv_skill_and_goal_without_overwriting(db_and_client):
    _, Session = db_and_client
    db = Session()
    try:
        load_catalog(db, update_existing=False)
        assert db.query(Skill).filter(Skill.status == "Published").count() >= 181
        assert db.query(CareerGoal).filter(CareerGoal.status == "Published").count() >= 70
        # an admin hid a skill: a restart-time load must not bring it back
        py = db.query(Skill).filter(Skill.name == "Python").first()
        py.status = "Hidden"
        db.commit()
        load_catalog(db, update_existing=False)
        db.refresh(py)
        assert py.status == "Hidden"
        # the old seed skill "Git" is renamed in place, not duplicated next to "Git & GitHub"
        names = [s.name for s in db.query(Skill).all()]
        assert "Git & GitHub" in names and "Git" not in names
        assert len(names) == len({n.lower() for n in names})
    finally:
        db.close()


# ---------- matching ----------
def test_requirement_terms_on_real_campus_sheet():
    import openpyxl

    skills = _catalog_skills()
    wb = openpyxl.load_workbook(Path(__file__).resolve().parents[1] / "data" / "Campus_Recruiters_2026.xlsx", read_only=True)
    rows = {r[1]: r for i, r in enumerate(wb["Companies"].iter_rows(values_only=True)) if i and r[1]}
    res = resolve_requirement_terms(split_skills(rows["ITC Infotech"][5]), skills)
    labels = {g["label"]: g for g in res["groups"]}
    either = next(g for g in res["groups"] if g["any_of"] and "Python" in g["label"])
    assert set(either["label"].split(" or ")) == {"Python", "Java"}  # 'Java or Python' = either one is enough
    assert {"SQL", "Data Structures", "Algorithms", "Object-Oriented Programming", "Git & GitHub"} <= set(labels)  # DSA, OOP, Git expanded
    # non-catalog skills are reported, not guessed
    tcs = resolve_requirement_terms(split_skills(rows["TCS"][5]), skills)
    assert "Computer Fundamentals" in tcs["unmapped"]
    # most terms across all drives map to the catalog
    total = mapped = 0
    for r in rows.values():
        terms = split_skills(r[5])
        total += len(terms)
        mapped += len(terms) - len(resolve_requirement_terms(terms, skills)["unmapped"])
    assert mapped / total > 0.8


def test_jd_text_matching_uses_whole_words():
    skills = [{"id": 1, "name": "C Programming"}, {"id": 2, "name": "Excel"}, {"id": 3, "name": "Java"}, {"id": 4, "name": "C++"}]
    got = extract_skills_with_rapidfuzz("An excellent basic role using Java and C++ daily", skills)["matched_skill_names"]
    assert set(got) == {"Java", "C++"}  # not Excel (excellent), not C Programming (basic)


# ---------- quiz difficulty ----------
def test_quiz_plan_mixes():
    assert skill_quiz_plan(30, "level") == {"easy": 10, "medium": 10, "hard": 10}
    assert skill_quiz_plan(30, "verify") == {"easy": 6, "medium": 9, "hard": 15}
    assert sum(skill_quiz_plan(5, "verify").values()) == 5 and skill_quiz_plan(5, "verify")["easy"] >= 1


def test_generated_quiz_has_exact_mix_and_unique_questions():
    for mode, mix in (("level", (10, 10, 10)), ("verify", (6, 9, 15))):
        qs, _ = asyncio.run(generate_skill_diagnostic_questions(False, "Python", "Technical", 30, mode=mode))
        c = Counter(_quiz_bucket(q["level"]) for q in qs)
        assert (c["easy"], c["medium"], c["hard"]) == mix
        assert len({q["prompt"] for q in qs}) == 30
        assert all(q["correct_answer"] in q["options"] for q in qs)


# ---------- the flow ----------
def test_claim_verify_quiz_moves_skill_from_gap_to_known_and_updates_role_gaps(db_and_client):
    client, Session = db_and_client
    tok = _login(client)
    db = Session()
    try:
        load_catalog(db)
        algo = db.query(Skill).filter(Skill.name == "Data Structures").first().id
        uid = db.query(User).filter(User.email == "ananya@lakshya.edu").first().id
        college_id = db.query(StudentProfile).filter(StudentProfile.user_id == uid).first().college_id
        se_goal = db.query(CareerGoal).filter(CareerGoal.name == "Software Engineer").first().id
        db.add(Drive(college_id=college_id, company_name="Testco", role="SDE", status="Published",
                     skills_text=["Java or Python", "DSA", "Banking basics"], other_skills_text=["Communication"]))
        db.commit()
    finally:
        db.close()

    assert client.put("/api/auth/profile", headers=H(tok), json={"career_goal_ids": [se_goal]}).status_code == 200

    def algo_in_goal(key):
        gg = client.get("/api/student/career/skills", headers=H(tok)).json()["goal_gaps"][0]
        return next((s for s in gg[key] if s["skill_id"] == algo), None)

    def testco_gap():
        d = next(x for x in client.get("/api/student/career/drives", headers=H(tok)).json()["drives"] if x["company_name"] == "Testco")
        return d["gap"]

    # on-campus drive: free-text skills are analysed, either-or is kept, non-catalog terms are listed
    gap = testco_gap()
    assert gap["total_count"] == 3  # Java-or-Python, Data Structures, Algorithms
    assert any(m["any_of"] and "Python" in m["name"] for m in gap["missing_skills"])
    assert "Banking basics" in gap["unmapped_terms"]
    assert any(m["name"] == "Data Structures" for m in gap["missing_skills"])

    # tick it: recorded, but still a gap
    cl = client.post(f"/api/student/career/skills/{algo}/claim", headers=H(tok)).json()
    assert cl["requires_quiz"] and cl["status"] == "pending_quiz"
    assert algo_in_goal("skills_to_learn")["status"] == "pending_quiz" and algo_in_goal("skills_i_know") is None
    assert any(m["name"] == "Data Structures" for m in testco_gap()["missing_skills"])

    # verification quiz: hard-heavy mix
    q = client.get(f"/api/student/career/diagnostic/{algo}?mode=verify", headers=H(tok)).json()
    assert q["mode"] == "verify" and q["difficulty_mix"] == {"easy": 6, "medium": 9, "hard": 15}
    assert all("correct_answer" not in x for x in q["questions"])  # answers never sent to the browser

    # wrong answers: stays in the gap, and the finished attempt cannot be graded a second time
    bad = client.post("/api/student/career/diagnostic/submit", headers=H(tok),
                      json={"skill_id": algo, "attempt_id": q["attempt_id"], "answers": {str(x["id"]): "nope" for x in q["questions"]}}).json()
    assert bad["passed"] is False and bad["moved_to_known"] is False
    assert algo_in_goal("skills_to_learn")["status"] == "needs_practice"
    again = client.post("/api/student/career/diagnostic/submit", headers=H(tok),
                        json={"skill_id": algo, "attempt_id": q["attempt_id"], "answers": {}})
    assert again.status_code == 409

    # a fresh attempt answered correctly: moves to known everywhere
    q2 = client.get(f"/api/student/career/diagnostic/{algo}?mode=verify", headers=H(tok)).json()
    db = Session()
    try:
        stored = db.get(QuizAttempt, q2["attempt_id"]).questions_json
    finally:
        db.close()
    good = client.post("/api/student/career/diagnostic/submit", headers=H(tok),
                       json={"skill_id": algo, "attempt_id": q2["attempt_id"], "answers": {str(x["id"]): x["correct_answer"] for x in stored}}).json()
    assert good["passed"] and good["moved_to_known"]
    assert algo_in_goal("skills_i_know") is not None and algo_in_goal("skills_to_learn") is None
    assert not any(m["name"] == "Data Structures" for m in testco_gap()["missing_skills"])


# ---------- weak topics, retake with new questions, history, stars ----------
def test_quiz_reports_weak_topics_retake_changes_questions_and_can_be_starred(db_and_client):
    client, Session = db_and_client
    tok = _login(client)
    db = Session()
    try:
        load_catalog(db)
        sid = db.query(Skill).filter(Skill.name == "SQL").first().id
    finally:
        db.close()
    client.post(f"/api/student/career/skills/{sid}/claim", headers=H(tok))

    q1 = client.get(f"/api/student/career/diagnostic/{sid}?mode=verify&count=10", headers=H(tok)).json()
    assert all("topic" not in x and "correct_answer" not in x for x in q1["questions"])  # no hints before submitting
    res = client.post("/api/student/career/diagnostic/submit", headers=H(tok),
                      json={"skill_id": sid, "attempt_id": q1["attempt_id"], "answers": {str(x["id"]): "nope" for x in q1["questions"]}}).json()

    # where he went wrong: every miss has a topic, a correct answer and an explanation
    assert res["weak_topics"] and res["topic_breakdown"]
    assert all(f["topic"] and f["correct_answer"] and f["correct"] is False for f in res["feedback"])
    assert sum(r["total"] for r in res["topic_breakdown"]) == res["total"]

    # the skill row on the Skills page carries the last score and the topics to focus on
    row = next(x for x in client.get("/api/student/career/skills", headers=H(tok)).json()["skills"] if x["id"] == sid)
    assert row["attempts"] == 1 and row["last_score_pct"] == 0 and row["weak_topics"] == res["weak_topics"]

    # quiz history keeps the attempt, its weak topics and a full review
    hist = client.get("/api/student/history?quiz_type=skill_diagnostic", headers=H(tok)).json()["quiz_history"]
    assert hist[0]["skill_id"] == sid and hist[0]["weak_topics"] == res["weak_topics"]
    detail = client.get(f"/api/student/history/quiz/{res['attempt_id']}", headers=H(tok)).json()
    assert detail["details"][0]["topic"] and detail["details"][0]["correct_answer"]

    # retake: new AI questions, none repeated from the last attempt, leaning on the weak topics
    focus = ",".join(res["weak_topics"][:2])
    q2 = client.get(f"/api/student/career/diagnostic/{sid}?mode=verify&count=10&refresh=true&focus={focus}", headers=H(tok)).json()
    assert q2["attempt_id"] != q1["attempt_id"]
    assert not ({x["prompt"] for x in q1["questions"]} & {x["prompt"] for x in q2["questions"]})

    # a quiz question can be starred and shows up in the starred list
    d = detail["details"][0]
    star = client.post("/api/student/history/starred/toggle", headers=H(tok), json={
        "item_type": "quiz_question", "ref_key": f"quiz_question:0:{d['prompt'][:50].lower()}", "title": d["prompt"][:200],
        "payload": {"prompt": d["prompt"], "topic": d["topic"], "correct_answer": d["correct_answer"], "skill_name": "SQL"},
    }).json()
    assert star["starred"] is True
    items = client.get("/api/student/history/starred", headers=H(tok)).json()["items"]
    assert any(i["item_type"] == "quiz_question" and i["payload"]["skill_name"] == "SQL" for i in items)
