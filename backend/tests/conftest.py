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
