"""Phase 2 tests: Auth, RBAC, Inventory concurrency, Work Orders, Audit chain, Seed data."""

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import _BACKEND_ENV_FILE, Settings
from app.db.sqlite import SQLiteDatabase
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.audit_service import AuditService


def test_auth_login_me_logout_and_rbac(client: TestClient) -> None:
    """Verify credential login, /me, RBAC denial for technician, and logout revocation."""
    bad = client.post(
        "/api/v1/auth/login",
        json={"identifier": "TECH-101", "password": "wrong-password"},
    )
    assert bad.status_code == 401

    good = client.post(
        "/api/v1/auth/login",
        json={"identifier": "demo.tech@fieldpulse.ai", "password": "FieldPulse@2026"},
    )
    assert good.status_code == 200
    token = good.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["technician_id"] == "TECH-101"

    # Technician cannot list all technicians or adjust stock
    denied = client.get("/api/v1/technicians", headers=headers)
    assert denied.status_code == 403

    stock_denied = client.patch(
        "/api/v1/inventory/PSU-750W/stock",
        headers=headers,
        json={"delta_available": 2, "reason": "restock"},
    )
    assert stock_denied.status_code == 403

    out = client.post("/api/v1/auth/logout", headers=headers)
    assert out.status_code == 200

    revoked_me = client.get("/api/v1/auth/me", headers=headers)
    assert revoked_me.status_code == 401


def test_seed_data_and_dashboard(client: TestClient, auth_headers: dict[str, str]) -> None:
    """Verify demo seed data (Rack 4/6, PSU-750W=4, SOP-402 p.14, WO-9801) and dashboard."""
    asset = client.get("/api/v1/assets/Rack 6", headers=auth_headers)
    assert asset.status_code == 200
    assert asset.json()["asset_id"] == "AST-RACK-06"
    assert asset.json()["primary_psu_part_id"] == "PSU-750W"

    inv = client.post(
        "/api/v1/inventory/check",
        headers=auth_headers,
        json={
            "part_id": "PSU-750W",
            "warehouse_location": "HYD",
            "hardware_model": "Dell PowerEdge R750",
        },
    )
    assert inv.status_code == 200
    data = inv.json()
    assert data["found"] is True
    assert data["sufficient_stock"] is True
    assert data["compatible"] is True
    assert data["items"][0]["available_quantity"] == 4

    summary = client.get("/api/v1/dashboard/summary", headers=auth_headers)
    assert summary.status_code == 200
    assert summary.json()["total_work_orders"] >= 1
    assert summary.json()["low_stock_components"] >= 2


def test_inventory_reservation_release_and_idempotency(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Verify reservation decrements stock, idempotency prevents double charge, release restores."""
    res1 = client.post(
        "/api/v1/inventory/reservations",
        headers=auth_headers,
        json={
            "part_id": "PSU-750W",
            "warehouse_location": "HYD",
            "quantity": 1,
            "idempotency_key": "idem-res-001",
        },
    )
    assert res1.status_code == 201
    res_id = res1.json()["reservation_id"]

    # Duplicate idempotency key returns same reservation without decrementing again
    res2 = client.post(
        "/api/v1/inventory/reservations",
        headers=auth_headers,
        json={
            "part_id": "PSU-750W",
            "warehouse_location": "HYD",
            "quantity": 1,
            "idempotency_key": "idem-res-001",
        },
    )
    assert res2.status_code == 201
    assert res2.json()["reservation_id"] == res_id

    part = client.get("/api/v1/inventory/PSU-750W", headers=auth_headers).json()
    assert part["available_quantity"] == 3
    assert part["reserved_quantity"] == 1

    rel = client.delete(f"/api/v1/inventory/reservations/{res_id}", headers=auth_headers)
    assert rel.status_code == 200
    assert rel.json()["status"] == "released"

    restored = client.get("/api/v1/inventory/PSU-750W", headers=auth_headers).json()
    assert restored["available_quantity"] == 4
    assert restored["reserved_quantity"] == 0


async def test_inventory_concurrency_prevents_overselling(tmp_path: Path) -> None:
    """Verify concurrent reservations cannot oversell limited stock."""
    db = SQLiteDatabase(tmp_path / "conc.db")
    await db.initialize()
    repo = SQLiteRepository(db)
    await repo.upsert_inventory_item(
        {
            "part_id": "PSU-TEST",
            "part_name": "Test PSU",
            "part_description": "Test",
            "hardware_compatibility": ["Rack 6"],
            "warehouse_location": "HYD",
            "available_quantity": 2,
            "reserved_quantity": 0,
            "minimum_stock_level": 1,
        }
    )

    async def attempt(idx: int) -> str:
        try:
            await repo.reserve_part_atomic(
                part_id="PSU-TEST",
                warehouse_location="HYD",
                quantity=1,
                technician_id="TECH-101",
                work_order_id=None,
                session_id=None,
                idempotency_key=f"conc-{idx}",
            )
            return "ok"
        except Exception:
            return "conflict"

    outcomes = await asyncio.gather(*(attempt(i) for i in range(5)))
    assert outcomes.count("ok") == 2
    assert outcomes.count("conflict") == 3
    final_part = await repo.get_inventory_item("PSU-TEST")
    assert final_part is not None
    assert final_part["available_quantity"] == 0
    assert final_part["reserved_quantity"] == 2


async def test_audit_hash_chain_links_previous_hash(tmp_path: Path) -> None:
    """Verify sequential audit events form a verifiable SHA-256 hash chain."""
    db = SQLiteDatabase(tmp_path / "audit.db")
    await db.initialize()
    repo = SQLiteRepository(db)
    audit = AuditService(repo)

    first = await audit.record_event(
        technician_id="TECH-101",
        tool_execution_status="SUCCESS",
        confirmation_status="NONE",
        user_query="Check SOP",
    )
    second = await audit.record_event(
        technician_id="TECH-101",
        tool_execution_status="SUCCESS",
        confirmation_status="CONFIRMED",
        user_query="Confirm WO",
    )
    assert first.audit_hash.startswith("sha256:")
    assert second.previous_hash == first.audit_hash


def test_settings_loads_backend_env_regardless_of_cwd_and_preserves_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify backend/.env is resolved outside backend/ while CWD .env and OS env override it."""
    assert _BACKEND_ENV_FILE.name == ".env"
    assert _BACKEND_ENV_FILE.parent.name == "backend"

    # When CWD has no .env, Settings still instantiates cleanly using backend/.env
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("APP_NAME", raising=False)
    base_settings = Settings()
    assert base_settings.gemini_live_model == "gemini-3.8-live"

    # CWD .env overrides backend/.env
    (tmp_path / ".env").write_text("APP_NAME=FieldPulse CWD Override\n", encoding="utf-8")
    cwd_settings = Settings()
    assert cwd_settings.app_name == "FieldPulse CWD Override"

    # OS environment variables override both .env files
    monkeypatch.setenv("APP_NAME", "FieldPulse Env Override")
    env_settings = Settings()
    assert env_settings.app_name == "FieldPulse Env Override"


async def test_voice_session_partial_upsert_preserves_omitted_and_clears_explicit_none(
    tmp_path: Path,
) -> None:
    """Verify presence-aware upsert preserves omitted fields and clears explicit None."""
    db = SQLiteDatabase(tmp_path / "voice_sessions.db")
    await db.initialize()
    repo = SQLiteRepository(db)

    # 1. Initial insert
    await repo.upsert_voice_session(
        {
            "session_id": "SESS-PARTIAL-1",
            "technician_id": "TECH-101",
            "status": "active",
            "ui_state": "connecting",
            "detected_language": "Telugu-English",
            "started_at": "2026-12-03T08:00:00+00:00",
        }
    )

    # 2. Partial update adding resumption_handle preserves language & started_at
    await repo.upsert_voice_session(
        {
            "session_id": "SESS-PARTIAL-1",
            "technician_id": "TECH-101",
            "status": "active",
            "ui_state": "listening",
            "resumption_handle": "handle-xyz-123",
        }
    )

    # 3. Partial update adding asset context preserves resumption_handle & language
    await repo.upsert_voice_session(
        {
            "session_id": "SESS-PARTIAL-1",
            "technician_id": "TECH-101",
            "status": "active",
            "ui_state": "processing",
            "active_asset_id": "AST-RACK-06",
            "active_rack_id": "Rack 6",
        }
    )

    # 4. Closing session preserves resumption_handle, asset context, and language
    await repo.upsert_voice_session(
        {
            "session_id": "SESS-PARTIAL-1",
            "technician_id": "TECH-101",
            "status": "closed",
            "ui_state": "idle",
            "ended_at": "2026-12-03T08:05:00+00:00",
        }
    )

    mid = await repo.get_voice_session("SESS-PARTIAL-1")
    assert mid is not None
    assert mid["status"] == "closed"
    assert mid["ui_state"] == "idle"
    assert mid["detected_language"] == "Telugu-English"
    assert mid["resumption_handle"] == "handle-xyz-123"
    assert mid["active_asset_id"] == "AST-RACK-06"
    assert mid["active_rack_id"] == "Rack 6"
    assert mid["started_at"] == "2026-12-03T08:00:00+00:00"
    assert mid["ended_at"] == "2026-12-03T08:05:00+00:00"

    # 5. No-op upsert (no mutable fields supplied) preserves everything
    await repo.upsert_voice_session(
        {
            "session_id": "SESS-PARTIAL-1",
            "technician_id": "TECH-101",
        }
    )
    after_noop = await repo.get_voice_session("SESS-PARTIAL-1")
    assert after_noop == mid

    # 6. Explicit None clears targeted nullable fields while preserving omitted ones
    await repo.upsert_voice_session(
        {
            "session_id": "SESS-PARTIAL-1",
            "technician_id": "TECH-101",
            "resumption_handle": None,
            "active_asset_id": None,
            "ended_at": None,
        }
    )

    cleared = await repo.get_voice_session("SESS-PARTIAL-1")
    assert cleared is not None
    assert cleared["resumption_handle"] is None
    assert cleared["active_asset_id"] is None
    assert cleared["ended_at"] is None
    assert cleared["active_rack_id"] == "Rack 6"
    assert cleared["detected_language"] == "Telugu-English"
    assert cleared["status"] == "closed"
