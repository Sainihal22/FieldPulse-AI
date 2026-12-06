"""Shared pytest fixtures using isolated temporary SQLite databases."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db.sqlite import SQLiteDatabase
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    """Yield a TestClient backed by an isolated temporary SQLite database."""
    app = create_app()
    app.state.sqlite_db_override = SQLiteDatabase(tmp_path / "test_fieldpulse.db")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth_headers(client: TestClient) -> dict[str, str]:
    """Authenticate as seeded Demo Technician (TECH-101)."""
    res = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-101"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def lead_headers(client: TestClient) -> dict[str, str]:
    """Authenticate as seeded Lead Engineer (TECH-102)."""
    res = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-102"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
