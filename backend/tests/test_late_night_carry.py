"""Bedtime after midnight: a task that reaches 24:00 carries on into the small hours, up to bedtime."""
from datetime import date, timedelta

from test_history_stars import _login

P = "/api/student/planning"


def _sat():
    d = date.today() + timedelta(days=14)
    return d + timedelta(days=(5 - d.weekday()) % 7)  # a Saturday: the next day is a Sunday, both are weekend routines


def _routine(client, h, sleep):
    for kind in ("weekend", "college_day"):
        body = {"profile_kind": kind, "wake_time": "06:30", "sleep_time": sleep, "bath_get_ready_start": "06:40", "bath_get_ready_mins": 35,
                "breakfast_time": "07:15", "breakfast_mins": 20, "leave_home_time": "08:00", "travel_to_mins": 0, "lunch_time": "13:00",
                "lunch_mins": 45, "travel_from_mins": 0, "snacks_time": "17:30", "snacks_mins": 20, "dinner_time": "19:30",
                "dinner_mins": 45, "free_time_start": "21:00", "free_time_mins": 0}
        assert client.put(f"{P}/routine", headers=h, json=body).status_code == 200


def _blocks(client, h, day):
    return client.get(f"{P}/day/{day}", headers=h).json()["blocks"]


def test_task_from_last_evening_continues_until_a_00_30_bedtime(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _routine(client, h, "00:30")
    sat = _sat()
    nxt = sat + timedelta(days=1)
    tid = client.post(f"{P}/tasks", headers=h, json={"title": "Night study", "scheduled_date": sat.isoformat(), "start_time": "22:30", "end_time": "23:30"}).json()["id"]
    r = client.post(f"{P}/tasks/{tid}/extend", headers=h, json={"extra_minutes": 60, "side": "end"})
    assert r.status_code == 200, r.text
    mine = [b for b in _blocks(client, h, sat.isoformat()) if b["task_id"] == tid]
    assert (mine[0]["start_hhmm"], mine[-1]["end_min"]) == ("22:30", 1439)  # runs to midnight
    cont = [b for b in _blocks(client, h, nxt.isoformat()) if b["title"] == "Night study"]
    assert [(b["start_hhmm"], b["end_hhmm"]) for b in cont] == [("00:00", "00:30")]  # and on to bedtime, not further
    assert "carries on after midnight" in r.json()["note"]
    # the small hours before bedtime are open time: a task can be placed there directly
    assert client.post(f"{P}/tasks", headers=h, json={"title": "Late read", "scheduled_date": nxt.isoformat(), "start_time": "00:00", "end_time": "00:20"}).status_code == 200


def test_early_bedtime_stops_at_midnight(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _routine(client, h, "23:30")
    sat = _sat()
    tid = client.post(f"{P}/tasks", headers=h, json={"title": "Owl", "scheduled_date": sat.isoformat(), "start_time": "22:00", "end_time": "23:00"}).json()["id"]
    r = client.post(f"{P}/tasks/{tid}/extend", headers=h, json={"extra_minutes": 30, "side": "end"})
    assert r.status_code == 200, r.text
    assert not [b for b in _blocks(client, h, (sat + timedelta(days=1)).isoformat()) if b["title"] == "Owl"]


def test_extending_again_at_midnight_updates_the_same_continuation(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _routine(client, h, "00:30")
    sat = _sat()
    nxt = (sat + timedelta(days=1)).isoformat()
    tid = client.post(f"{P}/tasks", headers=h, json={"title": "Marathon", "scheduled_date": sat.isoformat(), "start_time": "22:30", "end_time": "23:30"}).json()["id"]
    for mins in (45, 15):  # 23:30 -> 00:00 + 15 min carried, then 15 min more
        assert client.post(f"{P}/tasks/{tid}/extend", headers=h, json={"extra_minutes": mins, "side": "end"}).status_code == 200
    cont = [b for b in _blocks(client, h, nxt) if b["title"] == "Marathon"]
    assert len(cont) == 1 and (cont[0]["start_hhmm"], cont[0]["end_hhmm"]) == ("00:00", "00:30")  # one growing continuation, not two tasks


def test_a_task_typed_across_midnight_and_a_different_bedtime(db_and_client):
    """Not tied to 00:30: any bedtime after midnight works, from the add form and from moving a task."""
    client, _ = db_and_client
    h = _login(client)
    _routine(client, h, "01:15")
    sat = _sat()
    nxt = (sat + timedelta(days=1)).isoformat()
    r = client.post(f"{P}/tasks", headers=h, json={"title": "Revise", "scheduled_date": sat.isoformat(), "start_time": "23:00", "end_time": "00:45"})
    assert r.status_code == 200, r.text
    cont = [b for b in _blocks(client, h, nxt) if b["title"] == "Revise"]
    assert [(b["start_hhmm"], b["end_hhmm"]) for b in cont] == [("00:00", "00:45")]
    # moving a task so it ends at 02:30: the part after midnight is cut at the 01:15 bedtime
    tid = client.post(f"{P}/tasks", headers=h, json={"title": "Long", "scheduled_date": sat.isoformat(), "start_time": "21:30", "end_time": "22:30"}).json()["id"]
    r = client.put(f"{P}/tasks/{tid}/window", headers=h, json={"start_time": "22:30", "end_time": "02:30"})
    assert r.status_code == 200, r.text
    assert "01:15" in r.json()["note"]
    cont = [b for b in _blocks(client, h, nxt) if b["title"] == "Long"]
    assert cont and cont[0]["end_hhmm"] == "01:15"
