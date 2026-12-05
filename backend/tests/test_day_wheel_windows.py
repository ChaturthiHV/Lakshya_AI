"""Day wheel: a task placed at an exact time stays there and the other tasks flow around it."""
from datetime import date, timedelta

from test_history_stars import _login

P = "/api/student/planning"


def _sunday():
    d = date.today() + timedelta(days=14)
    return (d + timedelta(days=(6 - d.weekday()) % 7)).isoformat()  # a weekend day: no classes in the way


def _starts(client, h, day):
    tl = client.get(f"{P}/day/{day}", headers=h).json()
    return {b["task_id"]: (b["start_hhmm"], b["end_hhmm"]) for b in tl["blocks"] if b.get("task_id")}, tl


def test_move_resize_add_release_and_conflicts(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    day = _sunday()
    ids = [client.post(f"{P}/tasks", headers=h, json={"title": f"T{i}", "scheduled_date": day, "duration_minutes": 60}).json()["id"] for i in range(3)]
    base, _ = _starts(client, h, day)
    assert set(ids) <= set(base)

    # put T0 at 16:00-18:00: it stays there, resized to 2h
    r = client.put(f"{P}/tasks/{ids[0]}/window", headers=h, json={"start_time": "16:00", "end_time": "18:00"})
    assert r.status_code == 200, r.text
    after, tl = _starts(client, h, day)
    assert after[ids[0]] == ("16:00", "18:00")
    blk = next(b for b in tl["blocks"] if b["task_id"] == ids[0])
    assert blk["fixed"] is True
    # the others flowed around it: nothing overlaps the fixed window
    for tid in ids[1:]:
        if tid in after:
            s, e = after[tid]
            assert e <= "16:00" or s >= "18:00"

    # add a new task at an exact time
    r = client.post(f"{P}/tasks", headers=h, json={"title": "Gym", "scheduled_date": day, "start_time": "10:00", "end_time": "11:30"})
    assert r.status_code == 200
    after2, _ = _starts(client, h, day)
    assert after2[r.json()["id"]] == ("10:00", "11:30")

    # bad windows are rejected
    assert client.put(f"{P}/tasks/{ids[1]}/window", headers=h, json={"start_time": "11:00", "end_time": "11:02"}).status_code == 400
    assert client.put(f"{P}/tasks/{ids[1]}/window", headers=h, json={"start_time": "9:xx", "end_time": "11:00"}).status_code == 400

    # release T0: planner places it again, one hour long again
    r = client.put(f"{P}/tasks/{ids[0]}/unfix", headers=h, json={"duration_minutes": 60})
    assert r.status_code == 200
    back, tl = _starts(client, h, day)
    assert next(b for b in tl["blocks"] if b["task_id"] == ids[0])["fixed"] is False

    # not your task
    other = _login(client, "admin@lakshya.edu", "Admin@123")
    assert client.put(f"{P}/tasks/{ids[0]}/window", headers=other, json={"start_time": "09:00", "end_time": "10:00"}).status_code == 404
