"""Phase 3 & 4 tests: Cross-language RAG, PDF upload, safety gate, confirmation/rejection, TTL."""

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.core.config import Settings
from app.db.sqlite import SQLiteDatabase
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.confirmation_service import ConfirmationService
from app.services.seed_service import seed_demo_data


def _make_pdf_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.drawString(72, 720, text)
    c.showPage()
    c.save()
    return buf.getvalue()


def test_cross_language_rag_returns_sop402_page14_and_inc7712(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Verify Hinglish query retrieves English SOP-402 Page 14 and INC-7712."""
    res = client.post(
        "/api/v1/knowledge/search",
        headers=auth_headers,
        json={
            "query": "Rack 6 pe amber blink ho raha hai, PSU SOP check karo",
            "rack_id": "Rack 6",
            "hardware_model": "Dell PowerEdge R750",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["found"] is True
    assert any(
        p["document_id"] == "SOP-402" and p["page_number"] == 14 for p in data["passages"]
    )
    assert any(inc["incident_id"] == "INC-7712" for inc in data["related_incidents"])

    # Unrelated query must return found=False rather than fabricating citations
    miss = client.post(
        "/api/v1/knowledge/search",
        headers=auth_headers,
        json={"query": "quantum warp flux capacitor calibration"},
    )
    assert miss.status_code == 200
    assert miss.json()["found"] is False
    assert miss.json()["passages"] == []


def test_pdf_upload_validation_and_indexing(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify upload rejects non-PDFs and indexes valid PDFs in an isolated upload dir."""
    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(
        "app.api.v1.knowledge.get_settings",
        lambda: Settings(local_upload_dir=str(upload_dir)),
    )

    bad_ext = client.post(
        "/api/v1/knowledge/upload",
        headers=auth_headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
        data={"title": "Bad", "category": "sop"},
    )
    assert bad_ext.status_code == 422

    bad_magic = client.post(
        "/api/v1/knowledge/upload",
        headers=auth_headers,
        files={"file": ("fake.pdf", b"NOT_A_PDF", "application/pdf")},
        data={"title": "Fake", "category": "sop"},
    )
    assert bad_magic.status_code == 422

    valid_pdf = _make_pdf_bytes("UPS-3000 Battery Module Replacement Procedure")
    ok = client.post(
        "/api/v1/knowledge/upload",
        headers=auth_headers,
        files={"file": ("SOP-999_UPS.pdf", valid_pdf, "application/pdf")},
        data={"title": "UPS Battery Replacement", "category": "sop"},
    )
    assert ok.status_code == 201
    doc_id = ok.json()["document_id"]
    assert ok.json()["total_pages"] == 1
    assert len(list(upload_dir.glob("*.pdf"))) == 1

    search = client.post(
        "/api/v1/knowledge/search",
        headers=auth_headers,
        json={"query": "UPS-3000 Battery Replacement"},
    )
    assert search.status_code == 200
    passages = search.json()["passages"]
    assert any(p["document_id"] == doc_id and p["page_number"] == 1 for p in passages)


async def test_confirmation_safety_gate_confirm_reject_expiry_and_supersede(
    tmp_path: Path,
) -> None:
    """Verify pending action gate blocks unconfirmed writes, handles rejection, TTL, & barge-in."""
    db = SQLiteDatabase(tmp_path / "safety.db")
    await db.initialize()
    repo = SQLiteRepository(db)
    settings = Settings(sqlite_db_path=str(tmp_path / "safety.db"))
    await seed_demo_data(repo, settings)
    gate = ConfirmationService(repo, settings)

    # 1. Propose for Rack 4, then supersede on correction to Rack 6
    prop_r4 = await gate.prepare_work_order_proposal(
        session_id="SESS-1",
        technician_id="TECH-101",
        rack_id="Rack 4",
        part_id="PSU-750W",
        quantity=1,
        warehouse="HYD",
        issue_description="Amber LED blinking on Rack 4",
        diagnosed_issue="Primary PSU failure",
        recommended_action="Replace PSU-750W",
    )
    # Inventory must still be 4 before confirmation
    part_before = await repo.get_inventory_item("PSU-750W")
    assert part_before is not None and part_before["available_quantity"] == 4

    prop_r6 = await gate.prepare_work_order_proposal(
        session_id="SESS-1",
        technician_id="TECH-101",
        rack_id="Rack 6",
        part_id="PSU-750W",
        quantity=1,
        warehouse="HYD",
        issue_description="Amber LED blinking on Rack 6",
        diagnosed_issue="Primary PSU failure per SOP-402 Page 14",
        recommended_action="Replace PSU-750W",
        incident_id="INC-7712",
        citations=["SOP-402_ServerPowerSupply.pdf (Page 14)", "INC-7712"],
    )
    stale_r4 = await repo.get_pending_action(prop_r4.action_id)
    assert stale_r4 is not None and stale_r4["status"] == "SUPERSEDED"

    # 2. Confirming superseded Rack 4 action must fail
    try:
        await gate.confirm_action(prop_r4.action_id, "TECH-101", session_id="SESS-1")
        raise AssertionError("Expected ConflictError for superseded action")
    except Exception as exc:
        assert "SUPERSEDED" in str(exc.detail)  # type: ignore[attr-defined]

    # 3. Confirm Rack 6 action -> creates WO-9842 & reserves 1x PSU-750W
    exec_res = await gate.confirm_action(
        prop_r6.action_id,
        "TECH-101",
        session_id="SESS-1",
        source="voice",
        confirmation_utterance="Haan, kar do",
    )
    assert exec_res.executed is True
    assert exec_res.work_order_id == "WO-9842"
    assert exec_res.audit_hash is not None and exec_res.audit_hash.startswith("sha256:")

    part_after = await repo.get_inventory_item("PSU-750W")
    assert part_after is not None
    assert part_after["available_quantity"] == 3
    assert part_after["reserved_quantity"] == 1

    # 4. Duplicate confirm fails
    try:
        await gate.confirm_action(prop_r6.action_id, "TECH-101", session_id="SESS-1")
        raise AssertionError("Expected ConflictError on duplicate confirm")
    except Exception as exc:
        assert "CONFIRMED" in str(exc.detail)  # type: ignore[attr-defined]

    # 5. Rejection path leaves inventory unchanged (still 3)
    prop_rej = await gate.prepare_work_order_proposal(
        session_id="SESS-2",
        technician_id="TECH-101",
        rack_id="Rack 6",
        part_id="PSU-750W",
        quantity=1,
        warehouse="HYD",
        issue_description="Follow up check",
        diagnosed_issue="PSU failure",
        recommended_action="Replace PSU-750W",
    )
    rej_res = await gate.reject_action(prop_rej.action_id, "TECH-101", reason="Nahi, cancel karo")
    assert rej_res.executed is False
    part_after_rej = await repo.get_inventory_item("PSU-750W")
    assert part_after_rej is not None and part_after_rej["available_quantity"] == 3

    # 6. Expired proposal cannot execute
    prop_exp = await gate.prepare_work_order_proposal(
        session_id="SESS-3",
        technician_id="TECH-101",
        rack_id="Rack 6",
        part_id="PSU-750W",
        quantity=1,
        warehouse="HYD",
        issue_description="Expired check",
        diagnosed_issue="PSU failure",
        recommended_action="Replace PSU-750W",
    )
    past = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    async with db.write_transaction() as conn:
        await conn.execute(
            "UPDATE pending_actions SET expires_at = ? WHERE action_id = ?",
            (past, prop_exp.action_id),
        )
    try:
        await gate.confirm_action(prop_exp.action_id, "TECH-101")
        raise AssertionError("Expected ConflictError for expired action")
    except Exception as exc:
        assert "expired" in str(exc.detail).lower()  # type: ignore[attr-defined]
