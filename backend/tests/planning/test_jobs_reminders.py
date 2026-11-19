from datetime import timedelta

from app.core.config import settings
from app.models.planning.task import Task
from tests.conftest import FROZEN, make_user


def run(client, secret="s3cret-s3cret"):
    return client.post("/jobs/daily", headers={"X-Job-Secret": secret})


def test_job_requires_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "job_secret", "s3cret-s3cret")
    assert client.post("/jobs/daily").status_code == 403
    assert run(client, "wrong").status_code == 403
    assert run(client).status_code == 200


def test_job_disabled_without_configured_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "job_secret", "")
    assert run(client, "").status_code == 403


def test_job_reschedules_creates_reminders_and_is_idempotent(client, ready, db, monkeypatch):
    monkeypatch.setattr(settings, "job_secret", "s3cret-s3cret")
    from app.models.student.user import User

    uid = db.query(User).filter_by(email="ana@example.com").one().id
    client.put("/attendance/CS5-DBMS", headers=ready, json={"held": 20, "attended": 10})
    client.put("/subjects/CS5-OS/inputs", headers=ready, json={"exam_date": (FROZEN + timedelta(days=3)).isoformat()})
    client.get("/roadmap/week", headers=ready)
    db.add(Task(user_id=uid, day=FROZEN - timedelta(days=1), title="Study DBMS", subject_id="CS5-DBMS", subject_name="DBMS", kind="academic", minutes=45, status="pending"))
    db.commit()

    first = run(client).json()
    assert first["processed"] == 1 and first["errors"] == 0 and first["reminders"] >= 2
    msgs = [r["message"] for r in client.get("/reminders", headers=ready).json()]
    assert any("Attendance in DBMS is 50.0%" in m for m in msgs)
    assert any("Operating Systems: exam in 3 days" in m for m in msgs)
    db.expire_all()
    assert db.query(Task).filter_by(user_id=uid, title="Study DBMS", status="missed").count() == 1

    second = run(client).json()
    assert second["skipped"] == 1 and second["processed"] == 0
    assert len(client.get("/reminders", headers=ready).json()) == len(msgs)


def test_reminders_read_state_and_privacy(client, ready, monkeypatch):
    monkeypatch.setattr(settings, "job_secret", "s3cret-s3cret")
    client.put("/attendance/CS5-DBMS", headers=ready, json={"held": 20, "attended": 10})
    run(client)
    rs = client.get("/reminders", headers=ready).json()
    assert rs and not any(r["read"] for r in rs)
    other = make_user(client, email="bo@example.com", name="Bo Kumar")
    assert client.post(f"/reminders/{rs[0]['id']}/read", headers=other).status_code == 404
    assert client.post(f"/reminders/{rs[0]['id']}/read", headers=ready).status_code == 204
    assert client.get("/reminders", headers=ready).json()[0]["read"] or any(r["read"] for r in client.get("/reminders", headers=ready).json())
    assert client.post("/reminders/read-all", headers=ready).status_code == 204
    assert all(r["read"] for r in client.get("/reminders", headers=ready).json())


def test_one_bad_student_does_not_stop_the_job(client, ready, monkeypatch):
    monkeypatch.setattr(settings, "job_secret", "s3cret-s3cret")
    make_user(client, email="bo@example.com", name="Bo Kumar")
    from app.services.planning import reschedule_service

    real = reschedule_service.reschedule_user
    calls = []

    def flaky(db, uid, today):
        calls.append(uid)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return real(db, uid, today)

    monkeypatch.setattr(reschedule_service, "reschedule_user", flaky)
    r = run(client).json()
    assert r["errors"] == 1 and r["processed"] == 1
