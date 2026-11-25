import io
import uuid
from datetime import date
from app.models.planning.task import Task


def test_timeline_24_hour_grid(client, student, db):
    r = client.get("/calendar/timeline", headers=student)
    assert r.status_code == 200
    data = r.json()
    assert "timeline_24h" in data
    timeline = data["timeline_24h"]
    assert len(timeline) == 24
    for i, slot in enumerate(timeline):
        assert slot["hour"] == i
        assert slot["hour_tag"] == str(i)
        assert f"{i:02d}:00" in slot["label"]


def test_timetable_upload_and_extract(client, student):
    fake_image = io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR...")
    r = client.post(
        "/calendar/upload-timetable",
        headers=student,
        files={"file": ("timetable.png", fake_image, "image/png")},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["saved_periods"] > 0
    assert "timeline" in body
    assert len(body["timeline"]["timeline_24h"]) == 24


def test_mark_busy_and_dynamic_shift(client, student, db):
    # Fetch user ID from /auth/me
    me = client.get("/auth/me", headers=student).json()
    user_id = uuid.UUID(me["id"])

    # Add a task for today
    today = date.today()
    t = Task(
        user_id=user_id,
        day=today,
        title="Revise DBMS",
        kind="academic",
        minutes=60,
        start_hour=17,
        end_hour=18,
    )
    db.add(t)
    db.commit()

    # Mark 17:00 as busy with other work
    r = client.post(
        "/calendar/busy",
        headers=student,
        json={"date": today.isoformat(), "hour": 17, "reason": "College Project Work"},
    )
    assert r.status_code == 200
    data = r.json()
    slot_17 = next(s for s in data["timeline_24h"] if s["hour"] == 17)
    assert slot_17["type"] == "busy"
    assert "College Project Work" in slot_17["title"]

    # Verify task was dynamically shifted
    db.refresh(t)
    assert t.start_hour != 17


def test_upload_reports_sample_and_events(client, student):
    fake_image = io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR...")
    r = client.post(
        "/calendar/upload-timetable",
        headers=student,
        files={"file": ("timetable.png", fake_image, "image/png")},
    )
    body = r.json()
    assert body["is_sample"] is True  # no vision key in tests -> sample template, UI must say so
    assert body["calendar_events_found"] == len(body["calendar_events"]) > 0


def test_month_overview_has_events_and_class_summary(client, student):
    fake_image = io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR...")
    client.post(
        "/calendar/upload-timetable",
        headers=student,
        files={"file": ("timetable.png", fake_image, "image/png")},
    )
    # The sample semester exam window starts 80 days out and spans 15 days; ask for its month.
    from datetime import timedelta

    start = date.today() + timedelta(days=80)
    r = client.get(f"/calendar/month?year={start.year}&month={start.month}", headers=student)
    assert r.status_code == 200
    data = r.json()
    assert data["has_timetable"] is True
    assert len(data["days"]) >= 28
    assert any(d["events"] for d in data["days"].values())
    # Any Monday has the sample timetable's four periods
    mondays = [k for k in data["days"] if date.fromisoformat(k).weekday() == 0]
    assert data["days"][mondays[0]]["class_periods"] == 4


def test_month_rejects_bad_month(client, student):
    assert client.get("/calendar/month?year=2026&month=13", headers=student).status_code == 422
