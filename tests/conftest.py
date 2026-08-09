from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from config import Settings, get_settings
from database import Base, get_db
from fastiAPI import create_app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)
    settings = Settings(
        database_url="sqlite://",
        file_storage_path=tmp_path / "files",
        max_upload_bytes=1024 * 1024,
        cors_origins=[],
        admin_users=["admin"],
    )

    def override_db() -> Generator[Session]:
        with testing_session() as session:
            yield session

    monkeypatch.setenv("DATAHORT_CORS_ORIGINS", "*")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client

    Base.metadata.drop_all(engine)
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture
def headers() -> dict[str, str]:
    return {"X-Datahort-User": "jonas"}


@pytest.fixture
def app_id(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post("/api/v1/apps", headers=headers, json={"slug": "todo", "name": "Todo"})
    assert response.status_code == 201
    return response.json()["id"]


@pytest.fixture
def collection_id(client: TestClient, headers: dict[str, str], app_id: str) -> str:
    response = client.post(
        f"/api/v1/apps/{app_id}/collections",
        headers=headers,
        json={"slug": "tasks", "type": "task-list", "attributes": {"title": "Tasks"}},
    )
    assert response.status_code == 201
    return response.json()["id"]
