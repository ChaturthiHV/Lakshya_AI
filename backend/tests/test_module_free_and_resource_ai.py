"""Labs, projects and NSS/Yoga have no chapters (their files stay as additional resources), and the AI explains those resources."""
from app.models import Module, NoteResource, Subject, SubjectResource
from app.services.subject_policy import apply_module_free_policy, is_module_free
from test_history_stars import _login

API = "/api/student/academic"


def test_which_subjects_have_no_chapters():
    assert is_module_free("Lab", "Data Structures Lab")
    assert is_module_free("Non-credit", "NSS / Physical Education / Yoga")
    for name in ("Mini Project", "Major Project Phase-II", "Internship", "Major Project Phase-I"):
        assert is_module_free("Theory", name)
    assert not is_module_free("Theory", "Software Engineering and Project Management (SEPM)")
    assert not is_module_free("Theory", "Database Management System")


def _mk(db, **kw):
    base = db.query(Subject).first()
    s = Subject(scheme_id=base.scheme_id, branch_id=base.branch_id, semester=base.semester, credits=1, description="", **kw)
    db.add(s)
    db.flush()
    return s


def test_chapters_removed_and_their_files_kept_as_resources(db_and_client):
    client, Session = db_and_client
    db = Session()
    lab = _mk(db, code="ZLAB1", name="Zeta Programming Lab", subject_type="Lab")
    sepm = _mk(db, code="ZTH1", name="Zeta Software Project Management", subject_type="Theory")
    m_lab = Module(subject_id=lab.id, module_number=1, title="Lab programs")
    m_th = Module(subject_id=sepm.id, module_number=1, title="Planning")
    db.add_all([m_lab, m_th])
    db.flush()
    db.add(NoteResource(subject_id=lab.id, module_id=m_lab.id, title="Program 1 to 5", drive_file_id="FILE_A"))
    db.add(SubjectResource(subject_id=lab.id, module_id=m_lab.id, kind="lab", title="Lab manual", link_type="file", drive_id="FILE_B"))
    db.commit()
    lab_id, sepm_id = lab.id, sepm.id

    out = apply_module_free_policy(db)
    assert out["modules_removed"] >= 1 and out["notes_kept"] >= 1
    assert apply_module_free_policy(db) == {"modules_removed": 0, "notes_kept": 0}  # nothing left to do the second time
    db.close()

    h = _login(client)
    d = client.get(f"{API}/subjects/{lab_id}", headers=h).json()
    assert d["module_free"] is True and d["modules"] == []
    titles = {r["title"]: r for r in d["resources"]}
    assert {"Program 1 to 5", "Lab manual"} <= set(titles)  # the module note and the lab file both stay
    assert titles["Program 1 to 5"]["kind"] == "notes" and titles["Lab manual"]["module_number"] is None
    th = client.get(f"{API}/subjects/{sepm_id}", headers=h).json()
    assert th["module_free"] is False and len(th["modules"]) == 1  # a theory subject keeps its chapters


def test_ai_explains_a_resource_and_a_whole_lab_subject(db_and_client):
    client, Session = db_and_client
    db = Session()
    lab = _mk(db, code="ZLAB2", name="Zeta Web Lab", subject_type="Lab")
    r = SubjectResource(subject_id=lab.id, kind="lab", title="Experiment list", link_type="file", drive_id="FILE_C")
    db.add(r)
    db.commit()
    lab_id, rid = lab.id, r.id
    db.close()
    h = _login(client)

    one = client.post(f"{API}/ai/explain-resource", headers=h, json={"subject_id": lab_id, "resource_id": rid}).json()
    assert one["topic"] == "Experiment list" and one["resource"]["id"] == rid
    assert one["sections"] and "Experiment list" in one["source"]

    whole = client.post(f"{API}/ai/explain-resource", headers=h, json={"subject_id": lab_id}).json()
    assert whole["resource"] is None and "Zeta Web Lab" in whole["topic"] and "aim" in whole["topic"]

    assert client.post(f"{API}/ai/explain-resource", headers=h, json={"subject_id": lab_id, "resource_id": 999999}).status_code == 404
    assert client.post(f"{API}/ai/explain-resource", headers=h, json={"subject_id": 999999}).status_code == 404
