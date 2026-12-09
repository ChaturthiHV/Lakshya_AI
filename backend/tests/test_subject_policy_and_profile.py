"""Subject exclusions + priorities for every department, and the editable Profile endpoints."""
from __future__ import annotations

import csv

from app.models import Branch, Subject
from app.services.notes_loader import CSV_PATH, load_notes_catalog
from app.services.roster_loader import load_roster
from tests.otp_helpers import admin_otp, student_otp
from app.services.subject_policy import (
    SUBJECT_PRIORITY,
    apply_subject_policy,
    default_priority,
    is_excluded,
)

ADMIN = {"name": "Chaturthi", "email": "chaturthihvphotos@gmail.com", "phone": "8105406326"}


def test_exclusion_rules():
    assert is_excluded("CSE", 5, "BCS515C") and is_excluded("cse", 5, "bcs515d")
    assert not is_excluded("ISE", 5, "BCS515C")  # only CSE drops them
    assert not is_excluded("CSE", 6, "BCS515C")


def test_every_imported_subject_has_a_priority():
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        codes = {r["subject_code"].strip().upper() for r in csv.DictReader(f)}
    missing = sorted(c for c in codes if c not in SUBJECT_PRIORITY)
    assert not missing, f"no explicit priority for {missing}"
    assert all(1 <= v <= 10 for v in SUBJECT_PRIORITY.values())
    assert SUBJECT_PRIORITY["BCS304"] > SUBJECT_PRIORITY["BRMK557"] > SUBJECT_PRIORITY["BYOK559"]
    assert default_priority("XYZ999", "Some Lab", "Lab") == 6 and default_priority("XYZ999", "Yoga") == 1


def test_cse_sem5_has_no_unix_or_distributed_but_ise_keeps_them(db_and_client):
    _client, Session = db_and_client
    db = Session()
    load_notes_catalog(db)
    apply_subject_policy(db)
    code = {b.id: b.code for b in db.query(Branch).all()}
    live = [s for s in db.query(Subject).filter(Subject.is_deleted == False).all()]  # noqa: E712
    cse5 = {s.code for s in live if code.get(s.branch_id) == "CSE" and s.semester == 5}
    ise5 = {s.code for s in live if code.get(s.branch_id) == "ISE" and s.semester == 5}
    assert {"BCS515C", "BCS515D"}.isdisjoint(cse5)
    assert {"BCS501", "BCS502", "BCS503", "BCS515B"} <= cse5
    assert {"BCS515C", "BCS515D"} <= ise5
    # every branch got real priorities in range, core subjects above awareness subjects
    assert all(1 <= s.priority <= 10 for s in live)
    pri = {(code.get(s.branch_id), s.code): s.priority for s in live}
    assert pri[("CSE", "BCS502")] > pri[("CSE", "BRMK557")]
    assert pri[("ECE", "BEC502")] > pri[("ECE", "BYOK559")]
    assert len({v for v in pri.values()}) > 3  # not everything at the default 5
    db.close()


def test_policy_keeps_admin_priority(db_and_client):
    _client, Session = db_and_client
    db = Session()
    load_notes_catalog(db)
    apply_subject_policy(db)
    from app.models import EditHistory, User

    sub = db.query(Subject).filter(Subject.code == "BCS502", Subject.is_deleted == False).first()  # noqa: E712
    sub.priority = 3
    db.add(EditHistory(table_name="subjects", record_id=sub.id, action="edit", actor_user_id=1, old_value={}, new_value={}))
    db.commit()
    apply_subject_policy(db)
    db.refresh(sub)
    assert sub.priority == 3
    db.close()


def _admin_token(client):
    r = client.post("/api/auth/admin/register", json={**ADMIN, "otp": admin_otp(client), "password": "Admin#1234", "confirm_password": "Admin#1234"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_admin_can_edit_profile_and_password(db_and_client):
    client, _ = db_and_client
    h = _admin_token(client)
    up = client.put("/api/auth/account", headers=h, json={"name": "Chaturthi H V", "phone": "98765 43210"})
    assert up.status_code == 200 and up.json()["name"] == "Chaturthi H V" and up.json()["phone"] == "9876543210"
    assert client.get("/api/auth/me", headers=h).json()["name"] == "Chaturthi H V"
    assert client.put("/api/auth/account", headers=h, json={"phone": "123"}).status_code == 400

    bad = client.put("/api/auth/password", headers=h, json={"current_password": "wrong-pass", "new_password": "Newpass#123", "confirm_password": "Newpass#123"})
    assert bad.status_code == 400
    ok = client.put("/api/auth/password", headers=h, json={"current_password": "Admin#1234", "new_password": "Newpass#123", "confirm_password": "Newpass#123"})
    assert ok.status_code == 200
    assert client.post("/api/auth/login", json={"email": ADMIN["email"], "password": "Newpass#123", "portal": "admin"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": ADMIN["email"], "password": "Admin#1234", "portal": "admin"}).status_code == 401


def test_student_profile_edit_and_roster_sync(db_and_client):
    client, Session = db_and_client
    db = Session()
    load_roster(db)
    db.close()
    hit = client.get("/api/auth/roster/search", params={"semester": 7, "branch": "CSE", "q": "4CB23CS001"}).json()[0]
    reg = client.post("/api/auth/student/register", json={"roster_id": hit["id"], "otp": student_otp(client, hit["id"]), "password": "Passw0rd!", "confirm_password": "Passw0rd!"})
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Students cannot edit name/phone, nor scheme, branch or semester: only the admin does (via the college list).
    assert client.put("/api/auth/account", headers=h, json={"name": "Someone Else", "phone": "9000000001"}).status_code == 403
    before = client.get("/api/auth/me", headers=h).json()
    assert "preferred_language" not in before["profile"] and "target_package_lpa" not in before["profile"]
    prof = client.put(
        "/api/auth/profile", headers=h,
        json={"section": "B", "lab_batch": "B2", "cgpa": 8.4, "backlogs": 1, "semester": 5, "scheme_id": 999, "branch_id": 999},
    ).json()["profile"]
    assert (prof["section"], prof["lab_batch"], prof["cgpa"], prof["backlogs"]) == ("B", "B2", 8.4, 1)
    assert prof["semester"] == before["profile"]["semester"] == 7
    assert prof["scheme_id"] == before["profile"]["scheme_id"] and prof["branch_id"] == before["profile"]["branch_id"]
    db = Session()
    from app.models import StudentRoster

    row = db.query(StudentRoster).filter(StudentRoster.id == hit["id"]).first()
    assert row.name == before["name"] and row.semester == 7
    db.close()
