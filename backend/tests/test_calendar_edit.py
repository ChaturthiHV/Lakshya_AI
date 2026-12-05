"""Saved calendar events can be edited (title, type, start date, optional end date) and only by their owner."""
from test_history_stars import _login

BASE = "/api/student/planning/calendar"


def test_edit_saved_event_and_optional_end_date(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    r = client.post(BASE + "/confirm", headers=h, json={"events": [
        {"title": "CIE-1 DBMS", "event_type": "internal test", "start_date": "2026-03-16", "end_date": None},
    ]})
    assert r.json()["saved"] == 1
    ev = next(e for e in client.get(BASE, headers=h).json()["events"] if e["title"] == "CIE-1 DBMS")
    assert ev["end_date"] == ev["start_date"]  # end date is optional: defaults to the start date

    r = client.put(f"{BASE}/events/{ev['id']}", headers=h, json={
        "title": "CIE-1 DBMS (moved)", "event_type": "internal test", "start_date": "2026-03-18", "end_date": "2026-03-19"})
    assert r.status_code == 200
    ev2 = next(e for e in client.get(BASE, headers=h).json()["events"] if e["id"] == ev["id"])
    assert (ev2["title"], ev2["start_date"], ev2["end_date"]) == ("CIE-1 DBMS (moved)", "2026-03-18", "2026-03-19")

    bad = client.put(f"{BASE}/events/{ev['id']}", headers=h, json={"title": "x y", "start_date": "2026-03-20", "end_date": "2026-03-19"})
    assert bad.status_code == 400

    other = _login(client, "admin@lakshya.edu", "Admin@123")
    assert client.put(f"{BASE}/events/{ev['id']}", headers=other, json={"title": "hack", "start_date": "2026-03-18"}).status_code == 404
