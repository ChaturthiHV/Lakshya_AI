import os

# Must be set before the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-123456"
os.environ["APP_ENV"] = "dev"

import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.core.db import Base, engine
from app.core.model_loader import load_models
from app.main import app

load_models()


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.create_all(engine)
    for limiter in (security.login_email_limiter, security.login_ip_limiter, security.register_limiter):
        limiter.clear()
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------- shared helpers for integration tests
from datetime import date, datetime  # noqa: E402

from app.core import config as _config  # noqa: E402
from app.core.db import SessionLocal  # noqa: E402
from app.models.student.user import User  # noqa: E402
from app.services.student import csv_importer  # noqa: E402
from tests import fixtures_data  # noqa: E402

FROZEN = date(2026, 11, 18)  # a Wednesday


@pytest.fixture
def frozen_today(monkeypatch):
    class _Fake(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(FROZEN.year, FROZEN.month, FROZEN.day, 9, 0, tzinfo=tz)

    monkeypatch.setattr(_config, "datetime", _Fake)
    return FROZEN


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def seed(db):
    for name, content in fixtures_data.ORDER:
        report = csv_importer.commit(db, name, content)
        assert report.rows_written > 0, name


def make_user(client, email="ana@example.com", name="Ana Rao", usn=None, admin=False):
    body = {"name": name, "email": email, "password": "correct-horse-1"}
    if usn:
        body["usn"] = usn
    assert client.post("/auth/register", json=body).status_code == 201
    if admin:
        with SessionLocal() as s:
            u = s.query(User).filter_by(email=email).one()
            u.role = "admin"
            s.commit()
    token = client.post("/auth/login", json={"email": email, "password": "correct-horse-1"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def student(client):
    return make_user(client)


@pytest.fixture
def admin(client):
    return make_user(client, email="admin@example.com", name="Admin User", admin=True)


@pytest.fixture
def ready(client, seed, student, frozen_today):
    """A student with branch, semester, goal and weekly hours set."""
    r = client.put("/profile", headers=student, json={"branch": "CS", "semester": 5, "interests": [], "weekly_hours": 14, "career_goal_id": "g1"})
    assert r.status_code == 200, r.text
    return student
