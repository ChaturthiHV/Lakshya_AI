from app.core.security import verify_password
from app.models import User
from app.services import email_service

URL = "/api/auth/password"


def _capture(monkeypatch):
    sent = []
    monkeypatch.setattr(email_service, "send_otp_email", lambda to, name, code, minutes, purpose="": sent.append((to, code, purpose)))
    return sent


def _flow(client, sent, email, portal, old, new):
    who = {"email": email, "portal": portal}
    assert client.post(f"{URL}/send-otp", json=who).status_code == 200
    to, code, purpose = sent[-1]
    assert to == email and purpose == "password_reset"
    wrong = "000000" if code != "000000" else "111111"
    assert client.post(f"{URL}/verify-otp", json={**who, "otp": wrong}).status_code == 400
    assert client.post(f"{URL}/verify-otp", json={**who, "otp": code}).status_code == 200
    body = {**who, "otp": code, "new_password": new, "confirm_password": new}
    assert client.post(f"{URL}/reset", json=body).status_code == 200
    assert client.post(f"{URL}/reset", json=body).status_code == 400  # the code works once
    assert client.post("/api/auth/login", json={"email": email, "password": old}).status_code == 401
    assert client.post("/api/auth/login", json={"email": email, "password": new}).status_code == 200


def test_student_and_admin_can_reset(db_and_client, monkeypatch):
    client, _ = db_and_client
    sent = _capture(monkeypatch)
    _flow(client, sent, "ananya@lakshya.edu", "student", "Student@123", "NewStudent@456")
    _flow(client, sent, "admin@lakshya.edu", "admin", "Admin@123", "NewAdmin@456")


def test_unknown_email_or_wrong_tab_sends_nothing(db_and_client, monkeypatch):
    client, Session = db_and_client
    sent = _capture(monkeypatch)
    for who in ({"email": "nobody@example.com", "portal": "student"}, {"email": "ananya@lakshya.edu", "portal": "admin"}):
        assert client.post(f"{URL}/send-otp", json=who).status_code == 200
        body = {**who, "otp": "123456", "new_password": "Hacked@1234", "confirm_password": "Hacked@1234"}
        assert client.post(f"{URL}/reset", json=body).status_code == 400
    assert sent == []
    db = Session()
    assert verify_password("Student@123", db.query(User).filter(User.email == "ananya@lakshya.edu").one().password_hash)
    db.close()
