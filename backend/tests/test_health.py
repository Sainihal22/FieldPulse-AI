"""Phase 1 smoke test for health and readiness endpoints."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_endpoint() -> None:
    """Verify /health and /api/v1/health return healthy status."""
    with TestClient(create_app()) as client:
        res_root = client.get("/health")
        assert res_root.status_code == 200
        payload = res_root.json()
        assert payload["status"] == "healthy"
        assert payload["adapters"]["database"] == "sqlite"
        assert "X-Request-ID" in res_root.headers

        res_v1 = client.get("/api/v1/health")
        assert res_v1.status_code == 200
        assert res_v1.json()["adapters"]["gemini_live_model"] == "gemini-3.8-live"
