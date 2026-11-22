from tests import fixtures_data as fx


def test_datasets_listed_with_source_columns(client, admin):
    names = {d["name"]: d for d in client.get("/admin/import/datasets", headers=admin).json()}
    assert "skills" in names and "courses" in names
    assert {"source_url", "source_name", "date_checked"} <= set(names["courses"]["required_columns"])


def test_students_cannot_import(client, student):
    assert client.get("/admin/import/datasets", headers=student).status_code == 403


def test_dry_run_reports_missing_source_fields(client, admin):
    bad = b"skill_id,name,category,source_url,source_name,date_checked\nx,X,core,,,\n"
    r = client.post("/admin/import/dry-run", params={"dataset": "skills"}, headers=admin, files={"file": ("s.csv", bad)})
    body = r.json()
    assert body["rows_rejected"] == 1 and {e["field"] for e in body["errors"]} >= {"source_url", "source_name", "date_checked"}


def test_missing_column_is_reported(client, admin):
    r = client.post("/admin/import/dry-run", params={"dataset": "skills"}, headers=admin, files={"file": ("s.csv", b"skill_id,name\na,A\n")})
    assert "Missing column" in r.json()["errors"][0]["message"]


def test_commit_is_all_or_nothing(client, admin, db):
    from app.models.academics.skill import Skill

    mixed = fx.SKILLS + b"bad,,core,,,\n"
    r = client.post("/admin/import", params={"dataset": "skills"}, headers=admin, files={"file": ("s.csv", mixed)})
    assert r.status_code == 422
    assert db.query(Skill).count() == 0


def test_commit_writes_and_is_repeatable(client, admin, db):
    from app.models.academics.skill import Skill

    for _ in range(2):
        r = client.post("/admin/import", params={"dataset": "skills"}, headers=admin, files={"file": ("s.csv", fx.SKILLS)})
        assert r.json() == {"rows_written": 5}
    assert db.query(Skill).count() == 5


def test_foreign_keys_are_checked(client, admin, seed):
    bad = fx._rows("goal_id,skill_id,target_level,importance", ["g1,nope,3,must_have"])
    r = client.post("/admin/import/dry-run", params={"dataset": "career_goal_skills"}, headers=admin, files={"file": ("x.csv", bad)})
    assert r.json()["rows_rejected"] == 1


def test_prerequisite_cycle_is_rejected(client, admin, seed):
    cyc = fx._rows("skill_id,prerequisite_id", ["db,sql"])  # sql already requires db
    r = client.post("/admin/import/dry-run", params={"dataset": "prerequisites"}, headers=admin, files={"file": ("x.csv", cyc)})
    body = r.json()
    assert body["rows_rejected"] == 1 and "cycle" in body["errors"][0]["message"]


def test_unknown_dataset_404(client, admin):
    assert client.post("/admin/import/dry-run", params={"dataset": "nope"}, headers=admin, files={"file": ("x.csv", b"a\n1\n")}).status_code == 404


def test_labelled_gap_fill_row_is_accepted_without_url(client, admin):
    ok = b"skill_id,name,category,source_url,source_name,date_checked\nx,X,core,,Gap-fill: author's reading (not web-verified),2026-11-20\n"
    r = client.post("/admin/import/dry-run", params={"dataset": "skills"}, headers=admin, files={"file": ("s.csv", ok)})
    assert r.json()["rows_rejected"] == 0 and r.json()["rows_valid"] == 1


def test_unlabelled_row_without_url_is_still_rejected(client, admin):
    bad = b"skill_id,name,category,source_url,source_name,date_checked\nx,X,core,,Some blog,2026-11-20\n"
    r = client.post("/admin/import/dry-run", params={"dataset": "skills"}, headers=admin, files={"file": ("s.csv", bad)})
    assert r.json()["rows_rejected"] == 1 and {e["field"] for e in r.json()["errors"]} == {"source_url"}


def test_gap_fill_label_does_not_excuse_a_missing_date(client, admin):
    bad = b"skill_id,name,category,source_url,source_name,date_checked\nx,X,core,,Gap-fill: guess,\n"
    r = client.post("/admin/import/dry-run", params={"dataset": "skills"}, headers=admin, files={"file": ("s.csv", bad)})
    assert {e["field"] for e in r.json()["errors"]} == {"date_checked"}
