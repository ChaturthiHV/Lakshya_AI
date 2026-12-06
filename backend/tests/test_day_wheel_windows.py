"""Day wheel: a task placed at an exact time stays there and the other tasks flow around it."""
from datetime import date, timedelta

from test_history_stars import _login

P = "/api/student/planning"


def _sunday():
    d = date.today() + timedelta(days=14)
    return (d + timedelta(days=(6 - d.weekday()) % 7)).isoformat()  # a weekend day: no classes in the way


def _bare(Session, email="ananya@lakshya.edu"):
    """A student who has not answered the routine questions yet: the wheel holds only the timetable and their own tasks."""
    from app.models import DailyRoutineProfile, User

    db = Session()
    uid = db.query(User).filter(User.email == email).one().id
    db.query(DailyRoutineProfile).filter(DailyRoutineProfile.user_id == uid).delete()
    db.commit()
    db.close()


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

    # the routine is fixed time: a task cannot sit on top of Evening snacks (17:30-17:50)
    r = client.put(f"{P}/tasks/{ids[0]}/window", headers=h, json={"start_time": "17:00", "end_time": "18:00"})
    assert r.status_code == 400 and "Evening snacks" in r.text

    # put T0 at 15:00-17:00: it stays there, resized to 2h
    r = client.put(f"{P}/tasks/{ids[0]}/window", headers=h, json={"start_time": "15:00", "end_time": "17:00"})
    assert r.status_code == 200, r.text
    after, tl = _starts(client, h, day)
    assert after[ids[0]] == ("15:00", "17:00")
    blk = next(b for b in tl["blocks"] if b["task_id"] == ids[0])
    assert blk["fixed"] is True
    # the others flowed around it: nothing overlaps the fixed window
    for tid in ids[1:]:
        if tid in after:
            s, e = after[tid]
            assert e <= "15:00" or s >= "17:00"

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


def test_extending_either_end_pushes_and_pulls_neighbours(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    day = _sunday()
    ids = [client.post(f"{P}/tasks", headers=h, json={"title": f"T{i}", "scheduled_date": day, "duration_minutes": 60}).json()["id"] for i in range(3)]
    # three tasks the student placed back to back: 09-10, 10-11, 11-12
    for i, tid in enumerate(ids):
        r = client.put(f"{P}/tasks/{tid}/window", headers=h, json={"start_time": f"{9 + i:02d}:00", "end_time": f"{10 + i:02d}:00"})
        assert r.status_code == 200, r.text
    w, _ = _starts(client, h, day)
    assert [w[i] for i in ids] == [("09:00", "10:00"), ("10:00", "11:00"), ("11:00", "12:00")]

    def ext(tid, mins, side):
        r = client.post(f"{P}/tasks/{tid}/extend", headers=h, json={"extra_minutes": mins, "side": side})
        assert r.status_code == 200, r.text
        return _starts(client, h, day)[0]

    # grow the middle task at its END by 30: the one after it is pushed later, the one before stays
    w = ext(ids[1], 30, "end")
    assert w[ids[0]] == ("09:00", "10:00") and w[ids[1]] == ("10:00", "11:30") and w[ids[2]] == ("11:30", "12:30")

    # grow it at its START by 30: the one before is pulled earlier, the one after stays
    w = ext(ids[1], 30, "start")
    assert w[ids[1]] == ("09:30", "11:30") and w[ids[0]] == ("08:30", "09:30") and w[ids[2]] == ("11:30", "12:30")

    # shrink the end by 30: the next task is pulled back up against it
    w = ext(ids[1], -30, "end")
    assert w[ids[1]] == ("09:30", "11:00") and w[ids[2]] == ("11:00", "12:00")

    # dragging a window over a neighbour moves the neighbour (and what follows it) instead of overlapping
    r = client.put(f"{P}/tasks/{ids[0]}/window", headers=h, json={"start_time": "08:30", "end_time": "10:00"})
    assert r.status_code == 200, r.text
    w, _ = _starts(client, h, day)
    assert w[ids[0]] == ("08:30", "10:00") and w[ids[1]] == ("10:00", "11:30") and w[ids[2]] == ("11:30", "12:30")


def test_auto_placed_task_can_grow_at_the_start_too(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    day = _sunday()
    tid = client.post(f"{P}/tasks", headers=h, json={"title": "Auto", "scheduled_date": day, "duration_minutes": 60}).json()["id"]
    w0, _ = _starts(client, h, day)
    s0, e0 = w0[tid]
    r = client.post(f"{P}/tasks/{tid}/extend", headers=h, json={"extra_minutes": 15, "side": "start"})
    assert r.status_code == 200, r.text
    w1, _ = _starts(client, h, day)
    assert w1[tid][1] == e0 and w1[tid][0] < s0
    r = client.post(f"{P}/tasks/{tid}/extend", headers=h, json={"extra_minutes": 15, "side": "end"})
    assert r.status_code == 200, r.text
    w2, _ = _starts(client, h, day)
    assert w2[tid][0] == w1[tid][0] and w2[tid][1] > e0


def test_every_task_extends_and_reduces_at_both_ends(db_and_client):
    """Added tasks, placed or not placed, next to a meal or not: +/- works at the start and at the end."""
    client, _ = db_and_client
    h = _login(client)
    day = _sunday()

    def span(tid):
        return _starts(client, h, day)[0][tid]

    def ext(tid, mins, side):
        r = client.post(f"{P}/tasks/{tid}/extend", headers=h, json={"extra_minutes": mins, "side": side})
        assert r.status_code == 200, r.text
        return r.json()

    for placed in (False, True):
        tid = client.post(f"{P}/tasks", headers=h, json={"title": f"Any{placed}", "scheduled_date": day, "duration_minutes": 60}).json()["id"]
        if placed:  # right before Evening snacks (17:30): a meal cannot move, so growing the end stops there
            assert client.put(f"{P}/tasks/{tid}/window", headers=h, json={"start_time": "16:30", "end_time": "17:30"}).status_code == 200
        s0, e0 = (int(x[:2]) * 60 + int(x[3:]) for x in span(tid))
        mins = lambda t: int(t[:2]) * 60 + int(t[3:])
        a, b = (mins(x) for x in span(tid))
        ext(tid, 15, "end")
        a2, b2 = (mins(x) for x in span(tid))
        grow = 0 if placed else 15  # a task that ends where the meal starts cannot grow into it
        assert (a2, b2 - a2) == (a, b - a + grow)
        ext(tid, 15, "start")
        a3, b3 = (mins(x) for x in span(tid))
        assert (a3, b3) == (a2 - 15, b2)
        ext(tid, -15, "end")
        a4, b4 = (mins(x) for x in span(tid))
        assert (a4, b4) == (a3, b3 - 15)
        ext(tid, -15, "start")
        a5, b5 = (mins(x) for x in span(tid))
        assert (a5, b5) == (a4 + 15, b4)


def test_clear_tasks_and_no_default_blocks(db_and_client):
    client, _ = db_and_client
    h = _login(client)
    day = _sunday()
    for i in range(2):
        client.post(f"{P}/tasks", headers=h, json={"title": f"X{i}", "scheduled_date": day, "duration_minutes": 30})
    tl = client.get(f"{P}/day/{day}", headers=h).json()
    assert any(b["task_id"] for b in tl["blocks"])
    assert not any(b["layer"] == "L7_buffer" for b in tl["blocks"])
    assert client.delete(f"{P}/tasks", headers=h, params={"date_str": day}).json()["removed"] == 2
    tl = client.get(f"{P}/day/{day}", headers=h).json()
    assert not any(b["task_id"] for b in tl["blocks"]) and not any(b["layer"] == "L7_buffer" for b in tl["blocks"])


def test_wheel_is_empty_except_timetable_and_own_tasks_and_times_are_free(db_and_client):
    """Before a routine is saved: no sleep, meals, bath, travel or free-time blocks. A task can sit at any hour and stretch or shrink at both ends."""
    client, Session = db_and_client
    _bare(Session)
    h = _login(client)
    day = _sunday()
    tl = client.get(f"{P}/day/{day}", headers=h).json()
    assert tl["blocks"] == []  # nothing invented

    # a task at night, outside any old default window
    tid = client.post(f"{P}/tasks", headers=h, json={"title": "Night owl", "scheduled_date": day, "start_time": "01:00", "end_time": "02:00"}).json()["id"]
    tl = client.get(f"{P}/day/{day}", headers=h).json()
    assert [(b["title"], b["start_hhmm"], b["end_hhmm"]) for b in tl["blocks"]] == [("Night owl", "01:00", "02:00")]

    def ext(mins, side):
        r = client.post(f"{P}/tasks/{tid}/extend", headers=h, json={"extra_minutes": mins, "side": side})
        assert r.status_code == 200, r.text

    def span():
        return _starts(client, h, day)[0][tid]

    ext(30, "end")
    assert span() == ("01:00", "02:30")
    ext(30, "start")
    assert span() == ("00:30", "02:30")
    ext(-15, "start")  # reduce from the starting point
    assert span() == ("00:45", "02:30")
    ext(-30, "end")  # reduce from the ending point
    assert span() == ("00:45", "02:00")

    # clearing removes every task, done or not
    assert client.put(f"{P}/tasks/{tid}/checkin", headers=h, json={"status": "done"}).status_code in (200, 422)
    assert client.delete(f"{P}/tasks?include_done=true&date_str={day}", headers=h).status_code == 200
    assert client.get(f"{P}/day/{day}", headers=h).json()["blocks"] == []


def test_add_task_by_text_in_english_and_native_digits_saves_nothing(db_and_client):
    """The parser only reads the sentence; the student confirms before anything is added."""
    from datetime import date as _d

    from app.services.planner_nlu import rules_parse_task

    today = _d(2026, 12, 7)  # a Monday
    r = rules_parse_task("DBMS revision tomorrow 4 to 6 pm", today)
    assert (r["title"], r["date"], r["start_time"], r["end_time"]) == ("DBMS revision", "2026-12-08", "16:00", "18:00")
    r = rules_parse_task("ಓಎಸ್ ಓದು at ೫ pm for 2 hours", today)  # Kannada words, Kannada digit
    assert r["start_time"] == "17:00" and r["end_time"] == "19:00"

    client, Session = db_and_client
    _bare(Session)
    h = _login(client)
    res = client.post(f"{P}/planner/add-task/parse", headers=h, json={"text": "Maths assignment today at 9 am for 1 hour"})
    assert res.status_code == 200, res.text
    assert res.json()["title"] and res.json()["start_time"] == "09:00"
    assert client.get(f"{P}/day/{_sunday()}", headers=h).json()["blocks"] == []


def test_free_time_life_events_never_show(db_and_client):
    client, Session = db_and_client
    _bare(Session)
    h = _login(client)
    day = _sunday()
    r = client.post(f"{P}/planner/apply", headers=h, json={"changes": [{"type": "busy", "title": "Free time", "start_date": day, "end_date": day, "start_time": "10:00", "end_time": "11:00", "reason": "x"}]})
    assert r.status_code == 200, r.text
    assert client.get(f"{P}/day/{day}", headers=h).json()["blocks"] == []
