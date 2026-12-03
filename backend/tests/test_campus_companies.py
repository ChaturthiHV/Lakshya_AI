"""On-campus companies: admin add/edit/delete with domain + skills, student view, xlsx loader."""
from pathlib import Path

from app.models import Drive
from app.services.campus_recruiters_loader import DEFAULT_XLSX, load_campus_recruiters, split_skills


def _admin(client):
    r = client.post("/api/auth/login", json={"email": "admin@lakshya.edu", "password": "Admin@123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_split_skills_keeps_brackets():
    assert split_skills("Java or Python, Basics of Cloud (AWS, Azure), Git") == ["Java or Python", "Basics of Cloud (AWS, Azure)", "Git"]


def test_admin_company_crud_shows_on_dashboard_and_student_page(db_and_client):
    client, _ = db_and_client
    h = _admin(client)
    body = {
        "company_name": "Acme Soft", "domain": "SaaS", "role": "Software Engineer", "jd_text": "Build features.",
        "skills_text": ["Java", "SQL"], "other_skills_text": ["Communication"], "status": "Published",
    }
    r = client.post("/api/admin/career/drives", json=body, headers=h)
    assert r.status_code == 200, r.text
    did = r.json()["id"]

    drives = client.get("/api/admin/career/all", headers=h).json()["drives"]
    row = next(d for d in drives if d["id"] == did)
    assert row["domain"] == "SaaS" and row["skills_text"] == ["Java", "SQL"] and row["other_skills_text"] == ["Communication"]

    ov = client.get("/api/admin/overview", headers=h).json()["drive_readiness"]
    assert any(d["company"] == "Acme Soft" and d["domain"] == "SaaS" for d in ov)

    body.update(domain="Fintech", role="Backend Engineer", skills_text=["Java", "SQL", "Git"])
    assert client.put(f"/api/admin/career/drives/{did}", json=body, headers=h).status_code == 200
    row = next(d for d in client.get("/api/admin/career/all", headers=h).json()["drives"] if d["id"] == did)
    assert row["domain"] == "Fintech" and row["role"] == "Backend Engineer" and "Git" in row["skills_text"]

    assert client.delete(f"/api/admin/career/drives/{did}", headers=h).json()["deleted"] is True
    assert all(d["id"] != did for d in client.get("/api/admin/career/all", headers=h).json()["drives"])


def test_loader_imports_all_companies_and_is_idempotent(db_and_client):
    _, Session = db_and_client
    assert Path(DEFAULT_XLSX).exists()
    with Session() as db:
        first = load_campus_recruiters(db)
        assert first["created"] == 28
        second = load_campus_recruiters(db)
        assert second == {"created": 0, "updated": 28}
        itc = db.query(Drive).filter(Drive.company_name == "ITC Infotech").one()
        assert itc.domain.startswith("IT services") and "SQL" in itc.skills_text and "Aptitude" in itc.other_skills_text

