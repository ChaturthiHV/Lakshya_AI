"""Helpers for the emailed registration OTP (shared by conftest and the tests)."""
from __future__ import annotations

OTP_OUTBOX: dict[str, str] = {}


def student_otp(client, roster_id: int) -> str:
    """Ask for a student registration OTP and return the code the fake mailer received."""
    r = client.post("/api/auth/student/send-otp", json={"roster_id": roster_id})
    assert r.status_code == 200, r.text
    detail = client.get(f"/api/auth/roster/{roster_id}").json()
    return OTP_OUTBOX[detail["email"].lower()]


def admin_otp(client) -> str:
    r = client.post("/api/auth/admin/send-otp")
    assert r.status_code == 200, r.text
    return OTP_OUTBOX["chaturthihvphotos@gmail.com"]
