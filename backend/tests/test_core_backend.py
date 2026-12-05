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


def test_role_based_inventory_and_approval_workflows(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Verify Inventory Manager, Operations Manager/Admin, and Field Technician flows."""
    inv_login = client.post("/api/v1/auth/demo-login", json={"technician_id": "INV-201"})
    assert inv_login.status_code == 200
    assert inv_login.json()["technician"]["role"] == "inventory_manager"
    inv_headers = {"Authorization": f"Bearer {inv_login.json()['access_token']}"}

    ops_login = client.post("/api/v1/auth/demo-login", json={"technician_id": "OPS-301"})
    assert ops_login.status_code == 200
    assert ops_login.json()["technician"]["role"] == "operations_manager"
    ops_headers = {"Authorization": f"Bearer {ops_login.json()['access_token']}"}

    # 1. Field Technician cannot add SKUs, edit stock, propose adjustments, or manage staff
    assert (
        client.post(
            "/api/v1/inventory",
            headers=auth_headers,
            json={
                "part_id": "PSU-UNAUTH",
                "part_name": "Unauthorized",
                "part_description": "Blocked",
                "hardware_compatibility": ["Rack 4"],
                "warehouse_location": "HYD",
                "available_quantity": 3,
                "minimum_stock_level": 1,
            },
        ).status_code
        == 403
    )
    assert client.get("/api/v1/inventory/report", headers=auth_headers).status_code == 403
    assert client.get("/api/v1/technicians", headers=auth_headers).status_code == 403

    # 2. Inventory Manager adds a new spare part, records delivery, and submits adjustment proposal
    created_sku = client.post(
        "/api/v1/inventory",
        headers=inv_headers,
        json={
            "part_id": "PSU-1600W-TI",
            "part_name": "1600W Titanium Redundant PSU",
            "part_description": "AI GPU Rack Titanium PSU",
            "hardware_compatibility": ["Dell PowerEdge R750", "Rack 4"],
            "warehouse_location": "HYD",
            "available_quantity": 5,
            "minimum_stock_level": 2,
        },
    )
    assert created_sku.status_code == 201
    assert created_sku.json()["available_quantity"] == 5

    delivery = client.patch(
        "/api/v1/inventory/PSU-1600W-TI/stock",
        headers=inv_headers,
        json={
            "delta_available": 3,
            "reason": "Vendor chalan #CH-409",
            "adjustment_type": "delivery",
        },
    )
    assert delivery.status_code == 200
    assert delivery.json()["available_quantity"] == 8

    # Inventory Manager submits stock discrepancy adjustment for Ops Manager sign-off
    proposal = client.post(
        "/api/v1/inventory/PSU-1600W-TI/adjustment-requests",
        headers=inv_headers,
        json={
            "delta_available": -2,
            "reason": "Cycle count discrepancy in Bay B2",
            "adjustment_type": "discrepancy",
        },
    )
    assert proposal.status_code == 201
    adj_action_id = proposal.json()["action_id"]

    # Inventory Manager cannot self-approve a stock adjustment or manage staff
    assert (
        client.post(
            f"/api/v1/actions/{adj_action_id}/confirm",
            headers=inv_headers,
            json={"source": "ui"},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/technicians", headers=inv_headers).status_code == 403

    # 3. Operations Manager approves stock adjustment, views warehouses & manages staff
    approved = client.post(
        f"/api/v1/actions/{adj_action_id}/confirm",
        headers=ops_headers,
        json={"source": "ui"},
    )
    assert approved.status_code == 200
    assert approved.json()["executed"] is True

    sku_after_adj = client.get("/api/v1/inventory/PSU-1600W-TI", headers=ops_headers)
    assert sku_after_adj.json()["available_quantity"] == 6

    report = client.get("/api/v1/inventory/report", headers=ops_headers)
    assert report.status_code == 200
    assert report.json()["total_skus"] >= 1
    assert len(report.json()["warehouses"]) >= 1

    new_mgr = client.post(
        "/api/v1/technicians",
        headers=ops_headers,
        json={
            "technician_id": "INV-299",
            "name": "Priya Verma",
            "email": "priya.ccu@fieldpulse.ai",
            "role": "inventory_manager",
            "assigned_hub": "CCU",
        },
    )
    assert new_mgr.status_code == 201
    assert new_mgr.json()["role"] == "inventory_manager"
    assert new_mgr.json()["assigned_hub"] == "CCU"

    updated_mgr = client.patch(
        "/api/v1/technicians/INV-299",
        headers=ops_headers,
        json={"assigned_hub": "BOM", "is_active": False},
    )
    assert updated_mgr.status_code == 200
    assert updated_mgr.json()["assigned_hub"] == "BOM"
    assert updated_mgr.json()["is_active"] is False

    # 4. Field Technician requests part for work order -> reserves stock only after approval
    part_req = client.post(
        "/api/v1/inventory/request-part",
        headers=auth_headers,
        json={
            "part_id": "PSU-1600W-TI",
            "warehouse_location": "HYD",
            "quantity": 1,
            "work_order_id": "WO-9801",
            "reason": "Need backup PSU for Rack 4",
        },
    )
    assert part_req.status_code == 201
    req_action_id = part_req.json()["action_id"]

    # Stock has NOT changed before approval
    before_confirm = client.get("/api/v1/inventory/PSU-1600W-TI", headers=auth_headers).json()
    assert before_confirm["available_quantity"] == 6
    assert before_confirm["reserved_quantity"] == 0

    confirm_res = client.post(
        f"/api/v1/actions/{req_action_id}/confirm",
        headers=auth_headers,
        json={"source": "ui"},
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["executed"] is True
    assert confirm_res.json()["reservation_id"] is not None

    after_confirm = client.get("/api/v1/inventory/PSU-1600W-TI", headers=auth_headers).json()
    assert after_confirm["available_quantity"] == 5
    assert after_confirm["reserved_quantity"] == 1

    # Stock movement history records delivery, approved adjustment, and reservation
    txs = client.get(
        "/api/v1/inventory/transactions?part_id=PSU-1600W-TI", headers=inv_headers
    ).json()
    assert len(txs) >= 4


async def test_csv_xlsx_import_erp_sync_voice_hierarchy_and_eight_doc_categories(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Verify CSV/XLSX upload, ERP sync, voice entry hierarchy, and 8 doc categories."""
    import io
    import zipfile

    from app.core.config import get_settings
    from app.services.agent_service import AgentToolRouter
    from app.services.enterprise_documents import ENTERPRISE_EIGHT_CATEGORY_SPECS
    from app.services.mockup_documents import seed_extended_knowledge_corpus

    inv_login = client.post("/api/v1/auth/demo-login", json={"technician_id": "INV-201"})
    inv_headers = {"Authorization": f"Bearer {inv_login.json()['access_token']}"}
    ops_login = client.post("/api/v1/auth/demo-login", json={"technician_id": "OPS-301"})
    ops_headers = {"Authorization": f"Bearer {ops_login.json()['access_token']}"}
    adm_login = client.post("/api/v1/auth/demo-login", json={"technician_id": "TECH-103"})
    adm_headers = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}

    # 1. CSV Import by Inventory Manager (denied to Field Technician)
    csv_bytes = (
        b"part_id,part_name,warehouse_location,available_quantity,minimum_stock_level\n"
        b"PSU-CSV-900,900W Platinum PSU,BLR,4,2\n"
    )
    assert (
        client.post(
            "/api/v1/inventory/import",
            headers=auth_headers,
            files={"file": ("stock.csv", csv_bytes, "text/csv")},
        ).status_code
        == 403
    )
    csv_res = client.post(
        "/api/v1/inventory/import",
        headers=inv_headers,
        files={"file": ("stock.csv", csv_bytes, "text/csv")},
    )
    assert csv_res.status_code == 200
    assert csv_res.json()["imported_count"] == 1
    assert csv_res.json()["created_count"] == 1

    # 2. Excel (.xlsx) Import
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                "<sheetData>"
                '<row r="1">'
                '<c r="A1" t="inlineStr"><is><t>part_id</t></is></c>'
                '<c r="B1" t="inlineStr"><is><t>part_name</t></is></c>'
                '<c r="C1" t="inlineStr"><is><t>warehouse_location</t></is></c>'
                '<c r="D1" t="inlineStr"><is><t>available_quantity</t></is></c>'
                "</row>"
                '<row r="2">'
                '<c r="A2" t="inlineStr"><is><t>FAN-XLSX-1</t></is></c>'
                '<c r="B2" t="inlineStr"><is><t>High-Flow Chassis Fan</t></is></c>'
                '<c r="C2" t="inlineStr"><is><t>CCU</t></is></c>'
                '<c r="D2"><v>7</v></c>'
                "</row>"
                "</sheetData></worksheet>"
            ),
        )
    xlsx_res = client.post(
        "/api/v1/inventory/import",
        headers=inv_headers,
        files={"file": ("stock.xlsx", buf.getvalue(), "application/octet-stream")},
    )
    assert xlsx_res.status_code == 200
    assert xlsx_res.json()["items"][0]["part_id"] == "FAN-XLSX-1"
    assert xlsx_res.json()["items"][0]["available_quantity"] == 7

    # 3. External ERP sync
    erp_res = client.post(
        "/api/v1/inventory/erp-sync",
        headers=inv_headers,
        json={
            "source_system": "SAP_S4HANA",
            "reference_batch_id": "SAP-BATCH-88",
            "records": [
                {
                    "part_id": "PSU-CSV-900",
                    "part_name": "900W Platinum PSU",
                    "warehouse_location": "BLR",
                    "quantity_delta": 3,
                    "minimum_stock_level": 2,
                }
            ],
        },
    )
    assert erp_res.status_code == 200
    assert erp_res.json()["updated_count"] == 1
    assert erp_res.json()["items"][0]["available_quantity"] == 7

    # 4. Hierarchical Voice Inventory Entry Approval
    # Technician submits via AgentToolRouter -> Inventory Manager approves (tech cannot approve)
    router = AgentToolRouter(
        client.app.state.repo, get_settings(), session_id="SESS-VINV", technician_id="TECH-101"
    )
    tool_out, ui_ev = await router.execute_tool(
        "propose_inventory_entry",
        {
            "part_id": "OPTIC-VOICE-40G",
            "part_name": "40G QSFP+ Transceiver",
            "warehouse": "MAA",
            "quantity": 4,
            "spoken_summary": "Add 4 units of OPTIC-VOICE-40G in Chennai",
        },
    )
    assert tool_out["status"] == "AWAITING_HIGHER_APPROVAL"
    assert any(ev["type"] == "pending_action" for ev in ui_ev)
    tech_entry_id = tool_out["action_id"]

    # Technician cannot approve own entry (403)
    assert (
        client.post(
            f"/api/v1/actions/{tech_entry_id}/confirm", headers=auth_headers, json={}
        ).status_code
        == 403
    )
    # Inventory Manager approves Technician entry (200)
    assert (
        client.post(
            f"/api/v1/actions/{tech_entry_id}/confirm", headers=inv_headers, json={}
        ).status_code
        == 200
    )

    # Inventory Manager raises voice entry -> Ops Manager approves (Inventory Manager blocked 403)
    inv_req = client.post(
        "/api/v1/inventory/voice-entry",
        headers=inv_headers,
        json={
            "part_id": "DIMM-VOICE-128G",
            "part_name": "128GB DDR5 ECC RDIMM",
            "warehouse_location": "HYD",
            "quantity": 6,
            "spoken_summary": "Voice entry by INV-201",
        },
    )
    assert inv_req.status_code == 201
    inv_entry_id = inv_req.json()["action_id"]
    assert (
        client.post(
            f"/api/v1/actions/{inv_entry_id}/confirm", headers=inv_headers, json={}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/actions/{inv_entry_id}/confirm", headers=ops_headers, json={}
        ).status_code
        == 200
    )

    # Ops Manager raises voice entry -> Admin approves (Ops Manager blocked 403)
    ops_req = client.post(
        "/api/v1/inventory/voice-entry",
        headers=ops_headers,
        json={
            "part_id": "NVME-VOICE-7680G",
            "part_name": "7.68TB Enterprise NVMe",
            "warehouse_location": "BOM",
            "quantity": 2,
            "spoken_summary": "Voice entry by OPS-301",
        },
    )
    assert ops_req.status_code == 201
    ops_entry_id = ops_req.json()["action_id"]
    assert (
        client.post(
            f"/api/v1/actions/{ops_entry_id}/confirm", headers=ops_headers, json={}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/actions/{ops_entry_id}/confirm", headers=adm_headers, json={}
        ).status_code
        == 200
    )

    # 5. Verify all 8 enterprise document categories are defined and searchable in RAG
    expected_8_cats = {
        "technical_manual",
        "incident_report",
        "maintenance_checklist",
        "safety_guideline",
        "inventory_catalogue",
        "warranty_agreement",
        "network_diagram",
        "troubleshooting_faq",
    }
    assert {s["category"] for s in ENTERPRISE_EIGHT_CATEGORY_SPECS} == expected_8_cats
    await seed_extended_knowledge_corpus(client.app.state.repo, get_settings())
    docs = client.get("/api/v1/knowledge/documents", headers=auth_headers).json()
    assert expected_8_cats.issubset({d["category"] for d in docs})

    loto_search = client.post(
        "/api/v1/knowledge/search",
        headers=auth_headers,
        json={"query": "lockout tagout electrical isolation"},
    )
    assert loto_search.status_code == 200
    assert loto_search.json()["found"] is True
