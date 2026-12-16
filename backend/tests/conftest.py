import os
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_storage
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app
from app.services.rate_limiter import (
    admin_login_limiter,
    ai_generation_limiter,
    analytics_event_limiter,
)
from app.services.seed import create_admin_user, seed_academic_reference_data
from app.services.storage import LocalDiskStorage

# Isolate test suite from developer .env external API keys so pytest runs offline deterministically
os.environ["VISION_AI_PROVIDER"] = "none"
os.environ["GEMINI_API_KEY"] = ""
os.environ["OCR_ENABLED"] = "true"
get_settings.cache_clear()

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://vinayakchaubey01@localhost:5432/vidyapeethh_test",
)

test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
TestingSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


@pytest.fixture(autouse=True)
def reset_database():
    ai_generation_limiter.reset()
    admin_login_limiter.reset()
    analytics_event_limiter.reset()
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    with TestingSessionLocal() as db:
        seed_academic_reference_data(db)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db_session() -> Session:
    with TestingSessionLocal() as db:
        yield db


@pytest.fixture
def storage_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def client(storage_dir: Path) -> TestClient:
    def override_get_db():
        with TestingSessionLocal() as db:
            yield db

    def override_get_storage():
        return LocalDiskStorage(storage_dir)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_storage] = override_get_storage
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def admin_headers(client: TestClient, db_session: Session) -> dict[str, str]:
    create_admin_user(
        db_session,
        email="admin@example.com",
        full_name="Test Admin",
        plain_password="TestPassword123!",
    )
    resp = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@example.com", "password": "TestPassword123!"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
