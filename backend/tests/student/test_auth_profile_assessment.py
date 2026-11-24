def test_profile_roundtrip_and_pseudonym(client, seed, student):
    p = client.get("/profile", headers=student).json()
    assert p["pseudonym_id"].startswith("S-") and p["branch"] is None
    r = client.put("/profile", headers=student, json={"branch": "cs", "semester": 5, "interests": ["AI", "ai", " web "], "weekly_hours": 12, "career_goal_id": "g1"})
    assert r.status_code == 200
    body = r.json()
    assert body["branch"] == "cs" and body["interests"] == ["AI", "web"]
    assert body["pseudonym_id"] == p["pseudonym_id"]


def test_profile_rejects_unknown_branch_and_goal(client, seed, student):
    assert client.put("/profile", headers=student, json={"branch": "ZZ"}).status_code == 422
    assert client.put("/profile", headers=student, json={"branch": "EC", "career_goal_id": "g2"}).status_code == 422  # g2 is CS only
    assert client.put("/profile", headers=student, json={"semester": 9}).status_code == 422


def test_profile_needs_login(client):
    assert client.get("/profile").status_code == 401


def test_quiz_never_contains_answers_and_lists_all_goal_skills(client, ready):
    q = client.get("/assessment/quiz", params={"goal_id": "g1"}, headers=ready).json()
    assert len(q["questions"]) == 6  # 3 for sql, 3 for py, none for dsa
    assert "correct_option" not in str(q) and "correct" not in str(q)
    assert {s["skill_id"] for s in q["skills"]} == {"sql", "py", "dsa"}


def _submit(client, headers, correct=True, rating=5):
    q = client.get("/assessment/quiz", params={"goal_id": "g1"}, headers=headers).json()
    answers = [{"question_id": x["question_id"], "option": "a" if correct else "b"} for x in q["questions"]]
    ratings = [{"skill_id": s["skill_id"], "rating": rating} for s in q["skills"]]
    return q, client.post("/assessment/submit", headers=headers, json={"attempt_id": q["attempt_id"], "answers": answers, "self_ratings": ratings})


def test_submit_sets_levels_and_profile_shows_them(client, ready):
    _, r = _submit(client, ready)
    body = r.json()
    assert r.status_code == 200 and body["score"] == 100.0
    levels = {l["skill_id"]: l["level"] for l in body["levels"]}
    assert levels["sql"] == 4 and levels["dsa"] == 2  # dsa has no questions: self rating only, capped
    shown = {l["skill_id"]: l["level"] for l in client.get("/profile/skill-levels", headers=ready).json()}
    assert shown == levels


def test_wrong_answers_give_low_level(client, ready):
    _, r = _submit(client, ready, correct=False, rating=1)
    assert {l["level"] for l in r.json()["levels"]} == {0}


def test_cannot_submit_twice_or_for_someone_elses_attempt(client, ready):
    q, _ = _submit(client, ready)
    again = client.post("/assessment/submit", headers=ready, json={"attempt_id": q["attempt_id"], "answers": [], "self_ratings": []})
    assert again.status_code == 422
    from tests.conftest import make_user

    other = make_user(client, email="bo@example.com", name="Bo Kumar")
    q2 = client.get("/assessment/quiz", params={"goal_id": "g1"}, headers=ready).json()
    steal = client.post("/assessment/submit", headers=other, json={"attempt_id": q2["attempt_id"], "answers": [], "self_ratings": []})
    assert steal.status_code == 422


def test_answers_for_unasked_questions_are_rejected(client, ready):
    q = client.get("/assessment/quiz", params={"goal_id": "g1"}, headers=ready).json()
    r = client.post("/assessment/submit", headers=ready, json={"attempt_id": q["attempt_id"], "answers": [{"question_id": "nope", "option": "a"}], "self_ratings": []})
    assert r.status_code == 422


def test_attempts_listed(client, ready):
    _submit(client, ready)
    assert len(client.get("/assessment/attempts", headers=ready).json()) == 1


def test_profile_multiple_goals_interests_and_skills(client, student, seed):
    # Up to three goals; the first becomes the primary goal the planner uses.
    body = {"branch": "CS", "semester": 5, "interests": ["AI", "Web"], "weekly_hours": 10, "career_goal_ids": ["g1", "g2"], "skill_ids": ["sql", "py"]}
    r = client.put("/profile", headers=student, json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["career_goal_ids"] == ["g1", "g2"] and out["career_goal_id"] == "g1"
    assert out["skill_ids"] == ["sql", "py"] and client.get("/profile", headers=student).json()["skill_ids"] == ["sql", "py"]
    # More than three is rejected.
    bad = {**body, "career_goal_ids": ["g1", "g2", "g3", "g4"]}
    assert client.put("/profile", headers=student, json=bad).status_code == 422
    # Unknown skill is rejected.
    assert client.put("/profile", headers=student, json={**body, "skill_ids": ["nope"]}).status_code == 422
    # Old clients that only send career_goal_id still work.
    old = {"branch": "CS", "semester": 5, "weekly_hours": 10, "career_goal_id": "g1"}
    r = client.put("/profile", headers=student, json=old)
    assert r.status_code == 200 and r.json()["career_goal_ids"] == ["g1"]
