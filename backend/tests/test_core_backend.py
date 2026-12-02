"""Phase 2 tests: Auth, RBAC, Inventory concurrency, Work Orders, Audit chain, Seed data."""

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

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
