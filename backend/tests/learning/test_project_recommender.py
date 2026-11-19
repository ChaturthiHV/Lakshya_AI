from tests.test_helpers_assessment import take_assessment


def test_projects_listing_and_level_filter(client, ready):
    assert {p["project_id"] for p in client.get("/projects", headers=ready).json()} == {"p1", "p2"}
    matched = client.get("/projects", params={"level_match": "true"}, headers=ready).json()
    assert {p["project_id"] for p in matched} == {"p1"}  # p2 is proficient and semester 7
    assert matched[0]["skills"] == ["SQL"]


def test_recommendation_reason_names_real_gap_skills(client, ready):
    rec = client.get("/projects/recommended", headers=ready).json()
    assert [p["project_id"] for p in rec] == ["p1"]
    assert rec[0]["reason"] == "Covers 1 skill you still need: SQL."


def test_no_gap_means_no_recommendations(client, ready):
    take_assessment(client, ready)
    assert client.get("/projects/recommended", headers=ready).json() == []


def test_no_goal_no_recommendations(client, seed, student):
    assert client.get("/projects/recommended", headers=student).json() == []
