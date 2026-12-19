from fastapi.testclient import TestClient


def test_root_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "OmniMind AI"
    assert payload["status"] == "running"
    assert payload["health"] == "/api/v1/health"
    assert payload["ready"] == "/api/v1/health/ready"


def test_liveness_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "OmniMind AI"
    assert "timestamp" in payload


def test_readiness_endpoint_database_pgvector_redis(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200, f"Readiness failed: {response.text}"
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["database"]["connected"] is True
    assert payload["database"]["pgvector_enabled"] is True
    assert payload["database"]["pgvector_version"] is not None
    assert payload["redis"]["connected"] is True
    assert payload["redis"]["redis_version"] is not None


def test_openapi_schema_loads(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "OmniMind AI"
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/health/ready" in schema["paths"]
