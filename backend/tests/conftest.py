"""Shared pytest configuration. Guarantees `app` is importable."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# backend/tests/conftest.py -> backend/tests -> backend -> repository root
_REPO_ROOT = Path(__file__).resolve().parents[2]

# These placeholders only apply when no .env exists yet (e.g. a fresh clone
# before secrets are provisioned), so Settings() doesn't raise a
# ValidationError during test collection. Once .env exists, real values must
# flow through untouched — setting these unconditionally would take priority
# over the .env file (pydantic-settings ranks real env vars above dotenv
# values) and silently break tests that need real credentials.
if not (_REPO_ROOT / ".env").exists():
    os.environ.setdefault("JWT_SECRET", "test-secret-not-used-in-production")
    os.environ.setdefault("GROQ_API_KEY", "test-key")
    os.environ.setdefault("MYSQL_PASSWORD", "test-password")

import pytest  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.session import get_db  # noqa: E402
import app.models  # noqa: E402,F401
from main import create_app  # noqa: E402

_engine = create_engine(get_settings().test_database_url, pool_pre_ping=True)
_TestSession = sessionmaker(bind=_engine, autocommit=False, autoflush=False)


@pytest.fixture()
def db() -> Iterator[Session]:
    """A clean schema for every test. Drops and recreates all tables."""
    Base.metadata.drop_all(_engine)
    Base.metadata.create_all(_engine)
    session = _TestSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db: Session) -> Iterator[TestClient]:
    """A TestClient whose get_db dependency is bound to the test database.

    Routers are NOT mounted here. `create_app()` already mounts every router,
    so mounting them again would register each route twice and let the fixture
    drift away from how the real application is assembled.
    """
    application = create_app()

    def _override_get_db() -> Iterator[Session]:
        yield db

    application.dependency_overrides[get_db] = _override_get_db
    with TestClient(application) as test_client:
        yield test_client
    application.dependency_overrides.clear()


@pytest.fixture()
def auth_client(client: TestClient) -> TestClient:
    """A TestClient already carrying a registered user's bearer token."""
    response = client.post(
        "/api/auth/register",
        json={"email": "user@example.com", "password": "Str0ngPass!", "full_name": "Test User"},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client
