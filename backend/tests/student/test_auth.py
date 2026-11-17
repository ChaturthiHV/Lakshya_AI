from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models.student.user import AuthSession, User

STUDENT = {"name": "Asha Rao", "email": "Asha@Example.com", "usn": "1vi21cs001", "password": "correct-horse-1"}


def register(client, **over):
    return client.post("/auth/register", json={**STUDENT, **over})


def login(client, email="asha@example.com", password="correct-horse-1"):
    return client.post("/auth/login", json={"email": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def token_for(client):
    register(client)
    return login(client).json()["access_token"]


def test_register_creates_account_and_hides_secrets(client):
    r = register(client)
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "asha@example.com" and body["role"] == "student"
    assert "password" not in body and "password_hash" not in body and "usn" not in body
    with SessionLocal() as db:
        user = db.scalar(select(User))
        assert user.usn == "1VI21CS001"  # normalised to upper case
        assert user.password_hash.startswith("$argon2")


def test_duplicate_email_and_usn_are_rejected(client):
    assert register(client).status_code == 201
    r = register(client, usn="1VI21CS002")
    assert r.status_code == 409 and "email" in r.json()["detail"]
    r = register(client, email="other@example.com")
    assert r.status_code == 409 and "USN" in r.json()["detail"]


def test_register_validation(client):
    assert register(client, password="short").status_code == 422
    assert register(client, usn="not-a-usn").status_code == 422
    assert register(client, email="nope").status_code == 422
    assert register(client, name=" ").status_code == 422


def test_login_returns_bearer_token(client):
    register(client)
    r = login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["access_token"] and body["expires_in"] > 0


def test_wrong_password_and_unknown_email_look_identical(client):
    register(client)
    a = login(client, password="wrong-password")
    b = login(client, email="ghost@example.com")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_me_returns_contract_fields(client):
    token = token_for(client)
    r = client.get("/auth/me", headers=bearer(token))
    assert r.status_code == 200
    assert set(r.json()) == {"id", "name", "email", "role", "consent_answered"}
    assert r.json()["role"] == "student" and r.json()["consent_answered"] is False


def test_protected_routes_need_a_valid_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=bearer("garbage")).status_code == 401


def test_logout_revokes_the_token(client):
    token = token_for(client)
    assert client.post("/auth/logout", headers=bearer(token)).status_code == 204
    assert client.get("/auth/me", headers=bearer(token)).status_code == 401
    with SessionLocal() as db:
        assert db.scalar(select(AuthSession)).revoked_at is not None


def test_expired_session_is_rejected(client):
    from datetime import datetime, timedelta, timezone

    token = token_for(client)
    with SessionLocal() as db:
        s = db.scalar(select(AuthSession))
        s.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert client.get("/auth/me", headers=bearer(token)).status_code == 401


def test_login_is_rate_limited_per_email(client):
    register(client)
    for _ in range(5):
        assert login(client, password="wrong-password").status_code == 401
    r = login(client)  # even the right password is refused while blocked
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_successful_login_clears_the_failure_count(client):
    register(client)
    for _ in range(4):
        login(client, password="wrong-password")
    assert login(client).status_code == 200
    for _ in range(4):
        assert login(client, password="wrong-password").status_code == 401


def test_register_is_rate_limited_per_ip(client):
    codes = [register(client, email=f"s{i}@example.com", usn=f"1VI21CS{i:03d}").status_code for i in range(11)]
    assert codes[:10] == [201] * 10 and codes[10] == 429


def test_disabled_account_cannot_sign_in(client):
    register(client)
    with SessionLocal() as db:
        db.scalar(select(User)).is_active = False
        db.commit()
    assert login(client).status_code == 403


def test_consent_flow(client):
    token = token_for(client)
    r = client.get("/consent", headers=bearer(token))
    assert r.status_code == 200 and "Gemini" in r.json()["text"]
    assert client.post("/consent", json={"gemini_allowed": False}, headers=bearer(token)).status_code == 204
    me = client.get("/auth/me", headers=bearer(token)).json()
    assert me["consent_answered"] is True
    with SessionLocal() as db:
        assert db.scalar(select(User)).gemini_allowed is False


def test_admin_role_is_reported_and_enforced(client):
    from app.core.deps import require_admin
    from app.main import app

    app.add_api_route("/_admin_probe", lambda user=__import__("fastapi").Depends(require_admin): {"ok": True})
    token = token_for(client)
    assert client.get("/_admin_probe", headers=bearer(token)).status_code == 403
    with SessionLocal() as db:
        db.scalar(select(User)).role = "admin"
        db.commit()
    assert client.get("/auth/me", headers=bearer(token)).json()["role"] == "admin"
    assert client.get("/_admin_probe", headers=bearer(token)).status_code == 200


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_hash_helper_is_salted():
    assert hash_password("same-password-1") != hash_password("same-password-1")
