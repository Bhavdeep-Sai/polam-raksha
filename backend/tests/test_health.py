from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError

from app.db.mongo import get_db
from app.main import app


def test_health_endpoint_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "PolamRaksha"
    assert "timestamp_utc" in data


def test_readiness_endpoint_succeeds_when_db_connected(client: TestClient) -> None:
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["database"] == "connected"


def test_readiness_endpoint_returns_503_when_db_unavailable(client: TestClient) -> None:
    mock_db = MagicMock()
    mock_db.command = AsyncMock(side_effect=PyMongoError("mongo down"))

    async def override_get_db() -> AsyncGenerator[MagicMock, None]:
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    data = response.json()
    assert data["error"]["code"] == "database_unavailable"


def test_openapi_schema_is_served(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/ready" in schema["paths"]
