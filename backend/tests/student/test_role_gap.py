from app.core import gemini
from tests.test_helpers_assessment import take_assessment


def test_manual_save_and_role_gap(client, ready):
    take_assessment(client, ready)  # sql=4, py=4, dsa=2
    r = client.post("/jd/save", headers=ready, json={"analysis_id": None, "role_title": "Dev", "skills": [{"skill_id": "sql", "importance": "must"}, {"skill_id": "web", "importance": "must"}, {"skill_id": "db", "importance": "good"}]})
    aid = r.json()["analysis_id"]
    gap = client.get(f"/jd/{aid}/role-gap", headers=ready).json()
    assert [s["skill_id"] for s in gap["covered"]] == ["sql"]
    assert [s["skill_id"] for s in gap["must_have"]] == ["web"]
    assert [s["skill_id"] for s in gap["good_to_have"]] == ["db"]


def test_save_rejects_unknown_skill(client, ready):
    r = client.post("/jd/save", headers=ready, json={"skills": [{"skill_id": "zzz", "importance": "must"}]})
    assert r.status_code == 422


def test_role_gap_is_private(client, ready):
    from tests.conftest import make_user

    aid = client.post("/jd/save", headers=ready, json={"skills": [{"skill_id": "sql", "importance": "must"}]}).json()["analysis_id"]
    other = make_user(client, email="bo@example.com", name="Bo Kumar")
    assert client.get(f"/jd/{aid}/role-gap", headers=other).status_code == 404


def test_analyze_needs_gemini_consent(client, ready):
    r = client.post("/jd/analyze", headers=ready, json={"jd_text": "We need SQL and Python. " * 5})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "gemini_opted_out"


def test_analyze_with_gemini(client, ready, monkeypatch):
    client.post("/consent", headers=ready, json={"gemini_allowed": True})
    monkeypatch.setattr(
        gemini, "generate_structured",
        lambda system, prompt, cls: cls(skills=[{"name": "python", "importance": "must"}, {"name": "sql", "importance": "good"}, {"name": "Kubernetes", "importance": "must"}]),
    )
    r = client.post("/jd/analyze", headers=ready, json={"jd_text": "We need Python and SQL. " * 5, "role_title": "Backend"})
    assert r.status_code == 200
    skills = {s["skill_id"]: s for s in r.json()["skills"]}
    assert set(skills) == {"py", "sql"} and skills["py"]["importance"] == "must"


def test_analyze_gemini_failure_is_503(client, ready, monkeypatch):
    client.post("/consent", headers=ready, json={"gemini_allowed": True})

    def boom(*a, **k):
        raise gemini.GeminiUnavailable("down")

    monkeypatch.setattr(gemini, "generate_structured", boom)
    assert client.post("/jd/analyze", headers=ready, json={"jd_text": "We need Python and SQL. " * 5}).status_code == 503
