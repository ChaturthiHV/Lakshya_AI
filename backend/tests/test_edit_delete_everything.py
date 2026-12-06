"""Every block on the wheel can be changed or removed: tasks, sleep, meals, bath, free time, travel, busy blocks."""
from datetime import date, timedelta

from test_history_stars import _login

P = "/api/student/planning"


def _sun():
    d = date.today() + timedelta(days=14)
    return (d + timedelta(days=(6 - d.weekday()) % 7)).isoformat()


def _titles(client, h, day):
    return [b["title"] for b in client.get(f"{P}/day/{day}", headers=h).json()["blocks"]]


def test_remove_and_restore_any_routine_block_for_one_day(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    day, other = _sun(), (date.fromisoformat(_sun()) + timedelta(days=7)).isoformat()
    before = _titles(client, h, day)
    for t in ("Lunch", "Evening snacks", "Bath & get ready", "Free time", "Sleep (morning)", "Sleep (night)", "Wake up", "Dinner", "Breakfast"):
        if t in before:
            r = client.post(f"{P}/routine-item/remove", headers=h, json={"date_str": day, "title": t})
            assert r.status_code == 200, (t, r.text)
    after = _titles(client, h, day)
    assert not [t for t in after if t in ("Lunch", "Evening snacks", "Bath & get ready", "Sleep (morning)", "Sleep (night)", "Wake up", "Dinner", "Breakfast")]
    assert "Lunch" in _titles(client, h, other)  # only that day
    assert "Lunch" in client.get(f"{P}/day/{day}", headers=h).json()["hidden_items"]
    # a task can now sit where the meal was
    assert client.post(f"{P}/tasks", headers=h, json={"title": "Skip lunch study", "scheduled_date": day, "start_time": "13:00", "end_time": "14:00"}).status_code == 200
    assert client.post(f"{P}/routine-item/restore", headers=h, json={"date_str": day, "title": "Lunch"}).status_code == 200
    assert "Lunch" in _titles(client, h, day)


def test_remove_a_meal_from_the_routine_for_good(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    day, other = _sun(), (date.fromisoformat(_sun()) + timedelta(days=7)).isoformat()
    assert client.post(f"{P}/routine-item/remove", headers=h, json={"date_str": day, "title": "Evening snacks", "scope": "always"}).status_code == 200
    assert "Evening snacks" not in _titles(client, h, day) and "Evening snacks" not in _titles(client, h, other)
    assert client.post(f"{P}/routine-item/remove", headers=h, json={"date_str": day, "title": "Sleep (night)", "scope": "always"}).status_code == 400
    assert client.post(f"{P}/routine-item/remove", headers=h, json={"date_str": day, "title": "Quokka", "scope": "day"}).status_code == 400


def test_busy_block_and_task_can_be_edited_and_deleted(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    day = _sun()
    r = client.post(f"{P}/life-events/confirm", headers=h, json={"title": "Cousin wedding", "kind": "function", "start_date": day, "end_date": day, "start_time": "10:00", "end_time": "12:00"})
    assert r.status_code == 200, r.text
    blk = next(b for b in client.get(f"{P}/day/{day}", headers=h).json()["blocks"] if b["layer"] == "L6_life")
    assert blk["life_event_id"]
    assert client.put(f"{P}/life-events/{blk['life_event_id']}", headers=h, json={"title": "Wedding", "start_time": "10:30", "end_time": "13:00"}).status_code == 200
    blk = next(b for b in client.get(f"{P}/day/{day}", headers=h).json()["blocks"] if b["layer"] == "L6_life")
    assert (blk["start_hhmm"], blk["end_hhmm"]) == ("10:30", "13:00") and "Wedding" in blk["title"]
    assert client.put(f"{P}/life-events/{blk['life_event_id']}", headers=h, json={"start_time": "14:00", "end_time": "13:00"}).status_code == 400
    assert client.delete(f"{P}/life-events/{blk['life_event_id']}", headers=h).status_code == 200
    assert not [b for b in client.get(f"{P}/day/{day}", headers=h).json()["blocks"] if b["layer"] == "L6_life"]
    other = _login(client, "admin@lakshya.edu", "Admin@123")
    assert client.delete(f"{P}/life-events/{blk['life_event_id']}", headers=other).status_code == 404


def test_edit_task_name_kind_length_and_day(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    day, nxt = _sun(), (date.fromisoformat(_sun()) + timedelta(days=1)).isoformat()
    tid = client.post(f"{P}/tasks", headers=h, json={"title": "Course video", "kind": "learning", "scheduled_date": day, "start_time": "15:00", "end_time": "16:00"}).json()["id"]
    r = client.put(f"{P}/tasks/{tid}", headers=h, json={"title": "Course video 2", "kind": "career", "duration_minutes": 90})
    assert r.status_code == 200 and r.json()["duration_minutes"] == 90
    blk = next(b for b in client.get(f"{P}/day/{day}", headers=h).json()["blocks"] if b["task_id"] == tid)
    assert (blk["start_hhmm"], blk["end_hhmm"], blk["task_kind"]) == ("15:00", "16:30", "career")
    assert client.put(f"{P}/tasks/{tid}", headers=h, json={"scheduled_date": nxt}).status_code == 200
    assert any(b["task_id"] == tid for b in client.get(f"{P}/day/{nxt}", headers=h).json()["blocks"])
    assert client.put(f"{P}/tasks/{tid}", headers=h, json={"scheduled_date": "not-a-date"}).status_code == 400
    assert client.delete(f"{P}/tasks/{tid}", headers=h).status_code == 200
