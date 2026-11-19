from tests.test_helpers_assessment import take_assessment


def test_branches_and_goals_come_from_data(client, seed, student):
    assert {b["code"] for b in client.get("/branches", headers=student).json()} == {"CS", "EC"}
    assert {g["goal_id"] for g in client.get("/career-goals", params={"branch": "EC"}, headers=student).json()} == {"g1"}
    assert {g["goal_id"] for g in client.get("/career-goals", params={"branch": "CS"}, headers=student).json()} == {"g1", "g2"}


def test_empty_database_gives_empty_lists_not_errors(client, student):
    assert client.get("/branches", headers=student).json() == []
    assert client.get("/subjects", headers=student).json() == []
    assert client.get("/skill-gap", headers=student).json() == {"goal_name": "", "items": []}
    assert client.get("/resources", headers=student).json() == []


def test_subjects_by_branch_and_semester_with_modules(client, ready):
    subs = client.get("/subjects", headers=ready).json()
    assert {s["code"] for s in subs} == {"T21DB", "T21OS"}
    dbms = next(s for s in subs if s["code"] == "T21DB")
    assert [m["module_title"] for m in dbms["modules"]] == ["Intro to databases", "Normalization"]


def test_subject_inputs_saved_and_validated(client, ready):
    body = {"difficulty": 4, "internal_score": 20, "assignment_score": 10, "exam_date": "2026-12-01", "internal_date": None, "assignment_date": None}
    assert client.put("/subjects/CS5-DBMS/inputs", headers=ready, json=body).status_code == 200
    got = next(s for s in client.get("/subjects", headers=ready).json() if s["subject_id"] == "CS5-DBMS")
    assert got["difficulty"] == 4 and got["exam_date"] == "2026-12-01"
    assert client.put("/subjects/CS5-DBMS/inputs", headers=ready, json={**body, "difficulty": 9}).status_code == 422
    assert client.put("/subjects/EC5-X/inputs", headers=ready, json=body).status_code == 404  # other branch


def test_attendance_math_and_alert(client, ready):
    r = client.put("/attendance/CS5-DBMS", headers=ready, json={"held": 20, "attended": 14})
    a = r.json()
    assert a["percentage"] == 70.0 and a["alert"] is True and a["classes_needed"] == 4  # (14+4)/(20+4)=75%
    ok = client.put("/attendance/CS5-OS", headers=ready, json={"held": 20, "attended": 15}).json()
    assert ok["alert"] is False and ok["classes_needed"] == 0
    rows = {x["subject_id"]: x for x in client.get("/attendance", headers=ready).json()}
    assert rows["CS5-DBMS"]["alert"] and rows["CS5-OS"]["percentage"] == 75.0
    assert client.put("/attendance/CS5-DBMS", headers=ready, json={"held": 5, "attended": 6}).status_code == 422


def test_attendance_with_no_classes_is_not_an_alert(client, ready):
    rows = client.get("/attendance", headers=ready).json()
    assert all(r["percentage"] is None and not r["alert"] for r in rows)


def test_classes_needed_formula():
    from app.services.academics.attendance_service import classes_needed

    for held in range(1, 40):
        for att in range(0, held + 1):
            n = classes_needed(held, att)
            if 100 * att / held >= 75:
                assert n == 0
            else:
                assert 100 * (att + n) / (held + n) >= 75
                assert n == 0 or 100 * (att + n - 1) / (held + n - 1) < 75


def test_skill_gap_with_prerequisite_blocking(client, ready):
    gap = client.get("/skill-gap", headers=ready).json()
    items = {i["skill_id"]: i for i in gap["items"]}
    assert gap["goal_name"] == "Test Goal"
    assert items["sql"]["status"] == "missing" and items["sql"]["blocked_by"] == ["Database Fundamentals"]
    assert "db" in items and items["db"]["high_priority"]  # unmet prerequisite is pulled into the gap
    assert items["sql"]["high_priority"] and not items["dsa"]["high_priority"]


def test_gap_opens_after_assessment(client, ready):
    take_assessment(client, ready)
    items = {i["skill_id"]: i for i in client.get("/skill-gap", headers=ready).json()["items"]}
    assert items["sql"]["status"] == "ok" and items["dsa"]["status"] == "ok"
    assert items["sql"]["blocked_by"] == []  # ok rows are never blocked


def test_graph_nodes_edges_and_locks(client, ready):
    g = client.get("/graph", params={"goal_id": "g1"}, headers=ready).json()
    ids = {n["id"] for n in g["nodes"]}
    assert {"goal:g1", "skill:sql", "skill:db", "subject:CS5-DBMS"} <= ids
    assert {"from": "skill:db", "to": "skill:sql"} in g["edges"]
    assert next(n for n in g["nodes"] if n["id"] == "skill:sql")["locked"] is True
    assert client.get("/graph", params={"goal_id": "nope"}, headers=ready).status_code == 404


def test_feasibility_uses_real_durations(client, ready):
    # needs: db has no course (unknown), sql 10h, py 20h, dsa none -> 30h known. 14h/week * 40% * weeks.
    far = client.get("/skill-gap/feasibility", params={"target_date": "2027-03-18"}, headers=ready).json()
    assert far["required_hours"] == 30.0 and far["available_hours"] > 30 and far["feasible"] is None  # unknown skills remain
    near = client.get("/skill-gap/feasibility", params={"target_date": "2026-11-25"}, headers=ready).json()
    assert near["feasible"] is False
    past = client.get("/skill-gap/feasibility", params={"target_date": "2026-11-01"}, headers=ready).json()
    assert past["feasible"] is False


def test_feasibility_without_hours_is_unknown(client, seed, student, frozen_today):
    client.put("/profile", headers=student, json={"branch": "CS", "semester": 5, "career_goal_id": "g1"})
    r = client.get("/skill-gap/feasibility", params={"target_date": "2027-03-18"}, headers=student).json()
    assert r["feasible"] is None and "weekly study hours" in r["message"]


def test_skill_catalog(client, seed, student):
    assert len(client.get("/skills", headers=student).json()) == 5
