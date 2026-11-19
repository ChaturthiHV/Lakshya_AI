def take_assessment(client, headers, correct=True, rating=5):
    q = client.get("/assessment/quiz", params={"goal_id": "g1"}, headers=headers).json()
    answers = [{"question_id": x["question_id"], "option": "a" if correct else "b"} for x in q["questions"]]
    ratings = [{"skill_id": s["skill_id"], "rating": rating} for s in q["skills"]]
    r = client.post("/assessment/submit", headers=headers, json={"attempt_id": q["attempt_id"], "answers": answers, "self_ratings": ratings})
    assert r.status_code == 200, r.text
    return r.json()
