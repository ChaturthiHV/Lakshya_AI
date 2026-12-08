"""Pytest fixtures for Lakshya AI backend tests."""
from __future__ import annotations

import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base, get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from seed import seed_all  # noqa: E402
from tests.otp_helpers import OTP_OUTBOX  # noqa: E402


@pytest.fixture(autouse=True)
def capture_otp_emails(monkeypatch):
    """Never call Brevo in tests: keep the last code 'sent' to each address."""
    from app.api.deps import limiter

    OTP_OUTBOX.clear()
    limiter.reset()  # the in-memory rate limiter is process-wide; keep tests independent

    def fake_send(to_email, to_name, code, minutes, purpose=""):
        OTP_OUTBOX[to_email.lower()] = code

    monkeypatch.setattr("app.services.email_service.send_otp_email", fake_send)
    from app.core.config import get_settings

    monkeypatch.setenv("OTP_RESEND_SECONDS", "0")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def no_live_job_apis(monkeypatch):
    """The free job/internship APIs are public: never reach them from tests (CI has internet, so they would return real postings).
    Tests that need postings replace job_apis.fetch_postings themselves."""
    from app.services import job_apis

    async def _none(kind, goals, today_iso, limit=80):
        return []

    monkeypatch.setattr(job_apis, "fetch_postings", _none)


@pytest.fixture()
def db_and_client(tmp_path):
    db_file = tmp_path / "test_lakshya.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    db = TestingSession()
    seed_all(db, demo_users=True)
    db.close()

    def override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSession