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
