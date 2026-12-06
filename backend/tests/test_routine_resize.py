"""Both ends of bath, meals, free time and sleep can be dragged on the wheel; the day is rebuilt around the new times."""
from test_history_stars import _login

BASE = "/api/student/planning"
DAY = "2026-03-17"  # a Tuesday


def _routine(client, h, travel=0):
    body = {"profile_kind": "college_day", "wake_time": "06:30", "sleep_time": "22:30", "bath_get_ready_start": "06:40",
            "bath_get_ready_mins": 35, "breakfast_time": "07:15", "breakfast_mins": 20, "leave_home_time": "08:00",
            "travel_to_mins": travel, "lunch_time": "13:00", "lunch_mins": 45, "travel_from_mins": travel, "snacks_time": "17:30",
            "snacks_mins": 20, "dinner_time": "19:30", "dinner_mins": 45, "free_time_start": "21:00", "free_time_mins": 30}
    assert client.put(BASE + "/routine", headers=h, json=body).status_code == 200


def _block(client, h, title):
    tl = client.get(f"{BASE}/day/{DAY}", headers=h).json()
    return next((b for b in tl["blocks"] if b["title"].startswith(title)), None)


def test_dinner_start_and_end_both_move(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _routine(client, h)
    r = client.post(BASE + "/routine-item/resize", headers=h, json={"date_str": DAY, "title": "Dinner", "start_min": 19 * 60, "end_min": 20 * 60 + 30})
    assert r.status_code == 200, r.text
    b = _block(client, h, "Dinner")
    assert (b["start_min"], b["end_min"]) == (19 * 60, 20 * 60 + 30)


def test_sleep_wake_and_bedtime(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _routine(client, h)
    assert client.post(BASE + "/routine-item/resize", headers=h, json={"date_str": DAY, "title": "Sleep (morning)", "start_min": 0, "end_min": 7 * 60}).status_code == 200
    assert _block(client, h, "Sleep (morning)")["end_min"] == 7 * 60
    assert client.post(BASE + "/routine-item/resize", headers=h, json={"date_str": DAY, "title": "Sleep (night)", "start_min": 23 * 60, "end_min": 1440}).status_code == 200
    assert _block(client, h, "Sleep (night)")["start_min"] == 23 * 60


def test_too_short_or_bad_sleep_is_refused(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _routine(client, h)
    assert client.post(BASE + "/routine-item/resize", headers=h, json={"date_str": DAY, "title": "Lunch", "start_min": 780, "end_min": 782}).status_code == 400
    assert client.post(BASE + "/routine-item/resize", headers=h, json={"date_str": DAY, "title": "Sleep (morning)", "start_min": 0, "end_min": 60}).status_code == 400
    assert client.post(BASE + "/routine-item/resize", headers=h, json={"date_str": DAY, "title": "Class", "start_min": 600, "end_min": 660}).status_code == 400


def test_travel_and_class_times_change_for_the_day(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    _routine(client, h)
    slot = {"day_of_week": 1, "start_time": "10:00", "end_time": "11:00", "label": "DBMS"}
    assert client.post(BASE + "/timetable/slots", headers=h, json=slot).status_code == 200
    tl = client.get(f"{BASE}/day/{DAY}", headers=h).json()
    cls = next(b for b in tl["blocks"] if b["layer"] == "L4_classes" and b["title"] == "DBMS")
    # class: stretch the end and then the start (a second drag changes the same changed class again)
    for s, e in ((cls["start_min"], cls["end_min"] + 30), (cls["start_min"] - 15, cls["end_min"] + 30)):
        cur = next(b for b in client.get(f"{BASE}/day/{DAY}", headers=h).json()["blocks"] if b["layer"] == "L4_classes" and b["title"] == "DBMS")
        r = client.post(BASE + "/routine-item/resize", headers=h, json={"date_str": DAY, "title": "DBMS", "start_min": s, "end_min": e, "layer": "L4_classes", "old_start_min": cur["start_min"], "old_end_min": cur["end_min"]})
        assert r.status_code == 200, r.text
    after = [b for b in client.get(f"{BASE}/day/{DAY}", headers=h).json()["blocks"] if b["layer"] == "L4_classes" and b["title"] == "DBMS"]
    assert [(b["start_min"], b["end_min"]) for b in after] == [(cls["start_min"] - 15, cls["end_min"] + 30)]
    # travel to college and back home
    _routine(client, h, travel=40)
    to = _block(client, h, "Travel to college")
    home = _block(client, h, "Travel home")
    assert to and home
    r = client.post(BASE + "/routine-item/resize", headers=h, json={"date_str": DAY, "title": "Travel to college", "start_min": to["start_min"] - 10, "end_min": to["end_min"]})
    assert r.status_code == 200, r.text
    to2 = _block(client, h, "Travel to college")
    assert (to2["start_min"], to2["end_min"]) == (to["start_min"] - 10, to["end_min"])
    r = client.post(BASE + "/routine-item/resize", headers=h, json={"date_str": DAY, "title": "Travel home", "start_min": home["start_min"], "end_min": home["end_min"] + 20})
    assert r.status_code == 200, r.text
    h2 = _block(client, h, "Travel home")
    assert h2["end_min"] == home["end_min"] + 20 and h2["start_min"] == home["start_min"]
