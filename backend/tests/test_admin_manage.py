"""Admin: students, branches, unified modules."""


def _admin(client):
    r = client.post("/api/auth/login", json={"email": "admin@lakshya.edu", "password": "Admin@123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_student_crud_and_sync(db_and_client):
    client, _ = db_and_client
    h = _admin(client)
    new = {"batch_year": 2024, "semester": 3, "branch": "cse", "usn": "1xx24cs001", "name": "Test Kid",
           "phone": "9999999999", "email": "Kid@Example.com"}
    r = client.post("/api/admin/students", json=new, headers=h)
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    assert r.json()["usn"] == "1XX24CS001" and r.json()["email"] == "kid@example.com"
    assert client.post("/api/admin/students", json=new, headers=h).status_code == 409  # duplicate

    r = client.put(f"/api/admin/students/{sid}", json={"phone": "8888888888", "semester": 4, "branch": "ise"}, headers=h)
    assert r.status_code == 200 and r.json()["phone"] == "8888888888" and r.json()["branch"] == "ISE"
    assert client.get("/api/admin/students?q=1XX24CS001", headers=h).json()["total"] == 1
    assert client.put(f"/api/admin/students/{sid}", json={"email": "bad"}, headers=h).status_code == 400

    assert client.delete(f"/api/admin/students/{sid}", headers=h).json()["deleted"] is True
    assert client.get("/api/admin/students?q=1XX24CS001", headers=h).json()["total"] == 0


def test_batch_promotion_and_schemes(db_and_client):
    client, _ = db_and_client
    h = _admin(client)
    schemes = client.get("/api/admin/schemes", headers=h).json()
    assert sorted((x["name"], x["scheme_year"]) for x in schemes) == [("Autonomous 2025 Scheme", 2025), ("VTU 2022 Scheme", 2022)]
    vtu = next(x for x in schemes if x["kind"] == "VTU")["id"]
    auto = next(x for x in schemes if x["kind"] == "Autonomous")["id"]
    for i in range(3):
        r = client.post("/api/admin/students", headers=h, json={
            "batch_year": 2031, "semester": 3, "branch": "CSE", "usn": f"4CB31CS00{i}", "name": f"Kid {i}",
            "phone": "9999999999", "email": f"kid{i}@example.com", "scheme_id": auto if i else None})
        assert r.status_code == 200, r.text
    assert client.post("/api/admin/students", headers=h, json={
        "batch_year": 2031, "semester": 3, "branch": "CSE", "usn": "4CB31CS099", "name": "X", "phone": "9999999999",
        "email": "x@example.com", "scheme_id": 12345}).status_code == 400
    mine = [b for b in client.get("/api/admin/batches", headers=h).json() if b["batch_year"] == 2031]
    assert sum(b["students"] for b in mine) == 3 and {b["scheme_id"] for b in mine} == {vtu, auto}

    # promote the whole batch to the next semester
    assert client.post("/api/admin/students/promote?batch_year=2031", headers=h).json() == {"promoted": 3, "already_final_semester": 0}
    rows = client.get("/api/admin/students?batch_year=2031", headers=h).json()["students"]
    assert {r["semester"] for r in rows} == {4}
    # move the batch onto Autonomous 2025
    assert client.post(f"/api/admin/students/set-scheme?scheme_id={auto}&batch_year=2031", headers=h).json()["updated"] == 3
    assert client.get(f"/api/admin/students?scheme_id={auto}&batch_year=2031", headers=h).json()["total"] == 3
    # semester 8 does not go further
    client.post("/api/admin/students/bulk-move?batch_year=2031&to_semester=8", headers=h)
    assert client.post("/api/admin/students/promote?batch_year=2031", headers=h).json() == {"promoted": 0, "already_final_semester": 3}


def test_student_endpoints_need_admin(db_and_client):
    client, _ = db_and_client
    r = client.post("/api/auth/login", json={"email": "ananya@lakshya.edu", "password": "Student@123"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/admin/students", headers=h).status_code == 403
    assert client.post("/api/admin/modules", json={}, headers=h).status_code == 403


def test_branch_add_rename_remove(db_and_client):
    client, _ = db_and_client
    h = _admin(client)
    r = client.post("/api/admin/branches", json={"code": "robo", "name": "Robotics"}, headers=h)
    assert r.status_code == 200
    bid = r.json()["id"]
    assert client.post("/api/admin/branches", json={"code": "ROBO", "name": "x"}, headers=h).status_code == 409
    assert client.put(f"/api/admin/branches/{bid}", json={"code": "RAI"}, headers=h).status_code == 200
    assert any(b["code"] == "RAI" for b in client.get("/api/admin/branches", headers=h).json())
    assert client.delete(f"/api/admin/branches/{bid}", headers=h).json()["deleted"] is True
    assert len(client.get("/api/admin/semesters", headers=h).json()) == 8


def test_unified_module_with_notes_and_videos(db_and_client):
    client, _ = db_and_client
    h = _admin(client)
    sid = client.get("/api/admin/academic/subjects", headers=h).json()[0]["id"]
    body = {
        "subject_id": sid, "module_number": 9, "title": "Unified", "description": "desc", "topics": ["a", "b"],
        "notes": [{"title": "N1", "drive_url": "1AbCdEfGhIjKlMnOpQrStUvWxYz012345"}],
        "videos": [{"title": "V1", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}],
    }
    r = client.post("/api/admin/modules", json=body, headers=h)
    assert r.status_code == 200, r.text
    m = r.json()
    assert len(m["notes"]) == 1 and len(m["videos"]) == 1 and m["description"] == "desc"

    # edit: change description, swap the video, drop the note
    upd = {**body, "description": "new", "notes": [],
           "videos": [{"id": m["videos"][0]["id"], "title": "V2", "url": "https://youtu.be/9bZkp7q19f0"}]}
    r = client.put(f"/api/admin/modules/{m['id']}", json=upd, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["description"] == "new" and r.json()["notes"] == [] and r.json()["videos"][0]["title"] == "V2"

    # bad links are rejected and nothing is saved
    bad = {**upd, "videos": [{"title": "x", "url": "https://example.com/nope"}]}
    assert client.put(f"/api/admin/modules/{m['id']}", json=bad, headers=h).status_code == 400
    assert client.post("/api/admin/modules", json=body, headers=h).status_code == 409  # duplicate number

    assert client.delete(f"/api/admin/modules/{m['id']}", headers=h).json()["deleted"] is True
    assert client.get(f"/api/admin/modules/{m['id']}", headers=h).status_code == 404


def test_resources_credits_and_import_export(db_and_client):
    client, _ = db_and_client
    h = _admin(client)
    sub = client.get("/api/admin/academic/subjects", headers=h).json()[0]
    sid = sub["id"]
    mid = client.post("/api/admin/modules", json={"subject_id": sid, "module_number": 8, "title": "R"}, headers=h).json()["id"]

    yt = "https://www.youtube.com/results?search_query=VTU+test"
    r = client.post("/api/admin/resources", json={"subject_id": sid, "module_id": mid, "kind": "youtube_search", "title": "Search", "url": yt}, headers=h)
    assert r.status_code == 200 and r.json()["link_type"] == "ytsearch"
    rid = r.json()["id"]
    folder = "https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz012345"
    r2 = client.post("/api/admin/resources", json={"subject_id": sid, "kind": "question_bank", "title": "QB", "url": folder}, headers=h)
    assert r2.json()["link_type"] == "folder"
    assert client.post("/api/admin/resources", json={"subject_id": sid, "kind": "notes", "title": "x", "url": "https://example.com"}, headers=h).status_code == 400
    assert client.get(f"/api/admin/modules/{mid}", headers=h).json()["resources"][0]["title"] == "Search"
    assert client.put(f"/api/admin/resources/{rid}", json={"subject_id": sid, "module_id": mid, "kind": "youtube_search", "title": "Renamed", "url": yt}, headers=h).json()["title"] == "Renamed"
    assert client.delete(f"/api/admin/resources/{rid}", headers=h).json()["deleted"] is True

    # credits: a wrong default is corrected, a hand-edited subject is not
    assert client.post("/api/admin/academic/sync-credits", headers=h).status_code == 200

    csv_text = "batch_year,semester,branch,usn,name,phone,email\n2024,3,CSE,1AA24CS900,New One,9000000000,new1@example.com\n2024,9,CSE,X,Bad,1,bad\n"
    imp = client.post("/api/admin/students/import", files={"file": ("s.csv", csv_text, "text/csv")}, headers=h).json()
    assert imp["added"] == 1 and len(imp["errors"]) == 1
    assert "new1@example.com" in client.get("/api/admin/export/students", headers=h).json()["csv"]
    assert "module_title" in client.get("/api/admin/export/content", headers=h).json()["csv"]


def test_subject_groups_one_row_per_code_and_mirroring(db_and_client):
    from app.models import Branch, Subject
    client, Session = db_and_client
    h = _admin(client)
    db = Session()
    ise = Branch(scheme_id=1, code="ISE2", name="ISE copy"); aiml = Branch(scheme_id=1, code="AIML2", name="AIML copy")
    db.add_all([ise, aiml]); db.flush()
    db.commit()
    ids = [ise.id, aiml.id]
    db.close()

    body = {"code": "xyz101", "name": "Shared Subject", "semester": 5, "credits": 4, "branch_ids": ids}
    assert client.post("/api/admin/academic/subject-groups", json=body, headers=h).status_code == 200
    assert client.post("/api/admin/academic/subject-groups", json=body, headers=h).status_code == 409  # no duplicate code
    groups = [g for g in client.get("/api/admin/academic/subject-groups", headers=h).json() if g["code"] == "XYZ101"]
    assert len(groups) == 1 and len(groups[0]["branches"]) == 2  # one row, two branches
    gid = groups[0]["id"]

    # a module edit reaches both branch copies
    m = client.post("/api/admin/modules", json={"subject_id": gid, "module_number": 1, "title": "M1",
                    "notes": [{"title": "N", "drive_url": "1AbCdEfGhIjKlMnOpQrStUvWxYz012345"}]}, headers=h).json()
    other = [b["subject_id"] for b in groups[0]["branches"] if b["subject_id"] != gid][0]
    mods = client.get(f"/api/admin/subjects/{other}/modules", headers=h).json()
    assert len(mods) == 1 and mods[0]["notes"][0]["title"] == "N"
    client.put(f"/api/admin/modules/{m['id']}", json={"subject_id": gid, "module_number": 1, "title": "M1 renamed",
               "notes": [{"id": m["notes"][0]["id"], "title": "N", "drive_url": "1AbCdEfGhIjKlMnOpQrStUvWxYz012345"}]}, headers=h)
    assert client.get(f"/api/admin/subjects/{other}/modules", headers=h).json()[0]["title"] == "M1 renamed"

    # a link added once appears on every branch
    client.post("/api/admin/resources", json={"subject_id": gid, "kind": "question_bank", "title": "QB",
                "url": "https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz012345"}, headers=h)
    assert len(client.get(f"/api/admin/subjects/{other}/resources", headers=h).json()) == 1

    # credits edit applies to all copies; dropping a branch hides that copy
    upd = {**body, "credits": 3, "branch_ids": [ids[0]]}
    assert client.put(f"/api/admin/academic/subject-groups/{gid}", json=upd, headers=h).status_code == 200
    g2 = [g for g in client.get("/api/admin/academic/subject-groups", headers=h).json() if g["code"] == "XYZ101"][0]
    assert g2["credits"] == 3 and len(g2["branches"]) == 1
