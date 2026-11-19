"""Feature 53: the copilot only sees pseudonymous data. These tests fail if a name, email or USN leaks."""
import json

from app.services.learning import context_builder
from tests.conftest import make_user

NAME, EMAIL, USN = "Zubin Nairobi", "zubin.nairobi@example.com", "1VI21CS001"


def test_context_has_no_personal_data(client, seed, db, frozen_today):
    h = make_user(client, email=EMAIL, name=NAME, usn=USN)
    client.put("/profile", headers=h, json={"branch": "CS", "semester": 5, "weekly_hours": 14, "career_goal_id": "g1"})
    client.put("/attendance/CS5-DBMS", headers=h, json={"held": 20, "attended": 10})
    client.get("/roadmap/week", headers=h)
    from app.models.student.user import User

    user = db.query(User).filter_by(email=EMAIL).one()
    ctx = context_builder.build_context(db, user.id)
    blob = json.dumps(ctx).lower()
    for secret in (EMAIL, USN, "zubin", "nairobi", NAME):
        assert secret.lower() not in blob
    assert ctx["student_id"].startswith("S-")
    assert ctx["career_goal"] == "Test Goal" and ctx["attendance_alerts"]


def test_scrub_removes_personal_values_from_message(db, client, seed):
    h = make_user(client, email=EMAIL, name=NAME, usn=USN)
    from app.models.student.user import User

    user = db.query(User).filter_by(email=EMAIL).one()
    out = context_builder.scrub(f"Hi I am Zubin Nairobi, mail {EMAIL}, usn {USN.lower()}", user)
    for secret in ("zubin", "nairobi", EMAIL, USN.lower()):
        assert secret not in out.lower()
