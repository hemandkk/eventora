import os

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://eventora:eventora@localhost:5433/eventora_test"
)
# The suite flushes Redis, so it must not share the database that holds dev sessions.
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
os.environ["SEED_SUPERADMIN_EMAIL"] = "admin@eventora.com"
os.environ["SEED_SUPERADMIN_PASSWORD"] = "ChangeMeNow!23"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.redis import get_redis
from app.main import app
from app.models.base import Base
from app.seed import run_seed

get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def prepare_database() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(text("SELECT 1"))
    db = SessionLocal()
    try:
        run_seed(db)
    finally:
        db.close()
    get_redis().flushdb()


@pytest.fixture
def client() -> TestClient:
    get_redis().flushdb()
    with TestClient(app) as test_client:
        yield test_client


def csrf_headers(client: TestClient) -> dict[str, str]:
    response = client.get("/api/v1/auth/csrf")
    token = response.json()["csrf_token"]
    return {"X-CSRF-Token": token}


def login(client: TestClient, email: str, password: str) -> None:
    headers = csrf_headers(client)
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password}, headers=headers)
    assert response.status_code == 200, response.text
    csrf = client.cookies.get("eventora_csrf")
    client.headers.update({"X-CSRF-Token": csrf})
