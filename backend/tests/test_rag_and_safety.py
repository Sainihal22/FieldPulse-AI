"""Phase 3 & 4 tests: Cross-language RAG, PDF upload, safety gate, confirmation/rejection, TTL."""

import asyncio
import io
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.core.security import create_access_token
from app.db.sqlite import SQLiteDatabase
from app.repositories.sqlite_repo import SQLiteRepository
from app.schemas.knowledge import KnowledgeSearchRequest
from app.services.confirmation_service import ConfirmationService
from app.services.rag_service import CATEGORY_ID_PREFIXES, RagService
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
    assert doc_id.startswith("SOP-")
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


async def test_category_specific_sequential_document_ids_all_12_categories(
    tmp_path: Path,
) -> None:
    """Verify all 12 categories use exact prefixes, initial defaults, and independent sequences."""
    db = SQLiteDatabase(tmp_path / "empty_kb.db")
    await db.initialize()
    repo = SQLiteRepository(db)
    settings = Settings(
        sqlite_db_path=str(tmp_path / "empty_kb.db"),
        local_upload_dir=str(tmp_path / "uploads"),
    )
    rag = RagService(repo, settings)
    pdf_bytes = _make_pdf_bytes("FieldPulse sequential ID indexing test content")

    expected_first = {
        "technical_manual": "TECHM-401",
        "incident_report": "INCR-401",
        "maintenance_checklist": "MCHK-401",
        "safety_guideline": "SAFE-401",
        "inventory_catalogue": "INVC-401",
        "warranty_agreement": "WARR-401",
        "network_diagram": "NDIAG-401",
        "troubleshooting_faq": "TFAQ-401",
        "sop": "SOP-401",
        "hardware_manual": "HWM-101",
        "network_doc": "NET-201",
        "rca": "RCA-301",
    }
    assert set(expected_first.keys()) == set(CATEGORY_ID_PREFIXES.keys())

    for category, first_id in expected_first.items():
        created = await rag.ingest_pdf(
            filename=f"{category}.pdf",
            content=pdf_bytes,
            title=f"Title {category}",
            category=category,  # type: ignore[arg-type]
            uploaded_by="TECH-101",
        )
        assert created.document_id == first_id
        assert not created.document_id.startswith("DOC-")

    # Upload a second technical manual and second hardware manual independently
    second_techm = await rag.ingest_pdf(
        filename="techm_second.pdf",
        content=pdf_bytes,
        title="Second Tech Manual",
        category="technical_manual",
        uploaded_by="TECH-101",
    )
    second_hwm = await rag.ingest_pdf(
        filename="hwm_second.pdf",
        content=pdf_bytes,
        title="Second Hardware Manual",
        category="hardware_manual",
        uploaded_by="TECH-101",
    )
    assert second_techm.document_id == "TECHM-402"
    assert second_hwm.document_id == "HWM-102"

    # Detail retrieval & chunk IDs still work
    detail = await rag.get_document_with_chunks("TECHM-402")
    assert detail["document"].document_id == "TECHM-402"
    assert detail["chunks"][0].chunk_id == "TECHM-402-P01"

    search_res = await rag.search(KnowledgeSearchRequest(query="TECHM-402 sequential indexing"))
    assert any(p.document_id == "TECHM-402" for p in search_res.passages)


async def test_legacy_sop_and_doc_ids_preserved_and_do_not_skew_sequences(
    tmp_path: Path,
) -> None:
    """Verify legacy SOP-xxx and DOC-xxxxxx records stay retrievable and isolated from sequences."""
    db = SQLiteDatabase(tmp_path / "seeded_like.db")
    await db.initialize()
    repo = SQLiteRepository(db)
    settings = Settings(
        sqlite_db_path=str(tmp_path / "seeded_like.db"),
        local_upload_dir=str(tmp_path / "uploads"),
    )
    rag = RagService(repo, settings)

    seed_docs = [
        ("TECHM-404", "technical_manual"),
        ("DOC-9E3FEB", "technical_manual"),
        ("INCR-404", "incident_report"),
        ("DOC-B7EAD1", "incident_report"),
        ("SOP-632", "sop"),
        ("HWM-130", "hardware_manual"),
        ("SOP-318", "hardware_manual"),
        ("SOP-627", "hardware_manual"),
        ("NET-230", "network_doc"),
        ("SOP-511", "network_doc"),
        ("SOP-630", "network_doc"),
        ("RCA-330", "rca"),
        ("SOP-621", "rca"),
    ]
    for doc_id, cat in seed_docs:
        await repo.upsert_knowledge_document(
            {
                "document_id": doc_id,
                "document_name": f"{doc_id}.pdf",
                "title": f"Seed {doc_id}",
                "category": cat,
                "file_path": str(tmp_path / f"{doc_id}.pdf"),
                "mime_type": "application/pdf",
                "file_size_bytes": 512,
                "total_pages": 1,
                "storage_uri": f"local://{doc_id}.pdf",
                "is_demo_seeded": not doc_id.startswith("DOC-"),
                "uploaded_by": "SYSTEM_SEED",
            },
            [
                {
                    "chunk_id": f"{doc_id}-P01",
                    "document_id": doc_id,
                    "document_name": f"{doc_id}.pdf",
                    "page_number": 1,
                    "section_title": "Overview",
                    "content": f"Content for {doc_id}",
                    "keywords": ["content", doc_id.lower()],
                }
            ],
        )

    pdf_bytes = _make_pdf_bytes("Next sequential document verification")
    next_techm = await rag.ingest_pdf(
        "t.pdf", pdf_bytes, "New Tech", "technical_manual", "TECH-101"
    )
    next_incr = await rag.ingest_pdf("i.pdf", pdf_bytes, "New Inc", "incident_report", "TECH-101")
    next_sop = await rag.ingest_pdf("s.pdf", pdf_bytes, "New SOP", "sop", "TECH-101")
    next_hwm = await rag.ingest_pdf("h.pdf", pdf_bytes, "New HWM", "hardware_manual", "TECH-101")
    next_net = await rag.ingest_pdf("n.pdf", pdf_bytes, "New NET", "network_doc", "TECH-101")
    next_rca = await rag.ingest_pdf("r.pdf", pdf_bytes, "New RCA", "rca", "TECH-101")

    assert next_techm.document_id == "TECHM-405"
    assert next_incr.document_id == "INCR-405"
    assert next_sop.document_id == "SOP-633"
    assert next_hwm.document_id == "HWM-131"
    assert next_net.document_id == "NET-231"
    assert next_rca.document_id == "RCA-331"

    # Legacy DOC-xxxxxx documents remain intact and retrievable
    legacy_detail = await rag.get_document_with_chunks("DOC-9E3FEB")
    assert legacy_detail["document"].title == "Seed DOC-9E3FEB"
    assert legacy_detail["chunks"][0].content == "Content for DOC-9E3FEB"


async def test_concurrent_uploads_and_insert_only_duplicate_protection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify concurrent uploads get distinct IDs and duplicates never overwrite docs."""
    db = SQLiteDatabase(tmp_path / "concurrent.db")
    await db.initialize()
    repo = SQLiteRepository(db)
    upload_dir = tmp_path / "uploads"
    settings = Settings(
        sqlite_db_path=str(tmp_path / "concurrent.db"),
        local_upload_dir=str(upload_dir),
    )
    rag = RagService(repo, settings)
    pdf_bytes = _make_pdf_bytes("Concurrent upload isolation test")

    # 1. Concurrent uploads in the same category get strictly distinct sequential IDs
    res_a, res_b = await asyncio.gather(
        rag.ingest_pdf("a.pdf", pdf_bytes, "Doc A", "technical_manual", "TECH-101"),
        rag.ingest_pdf("b.pdf", pdf_bytes, "Doc B", "technical_manual", "TECH-101"),
    )
    assert {res_a.document_id, res_b.document_id} == {"TECHM-401", "TECHM-402"}

    # 2. Insert-only creation rejects duplicate document_id and preserves existing title & chunks
    with pytest.raises(ConflictError):
        await repo.create_knowledge_document(
            {
                "document_id": "TECHM-401",
                "document_name": "overwrite.pdf",
                "title": "OVERWRITTEN",
                "category": "technical_manual",
                "file_path": str(upload_dir / "overwrite.pdf"),
                "mime_type": "application/pdf",
                "file_size_bytes": 123,
                "total_pages": 1,
                "storage_uri": "local://overwrite.pdf",
                "is_demo_seeded": False,
                "uploaded_by": "TECH-999",
            },
            [
                {
                    "chunk_id": "TECHM-401-P01",
                    "document_id": "TECHM-401",
                    "document_name": "overwrite.pdf",
                    "page_number": 1,
                    "section_title": "Bad",
                    "content": "Overwritten chunk content",
                    "keywords": ["bad"],
                }
            ],
        )

    preserved = await rag.get_document_with_chunks("TECHM-401")
    assert preserved["document"].title in {"Doc A", "Doc B"}
    assert "Concurrent upload isolation test" in preserved["chunks"][0].content

    # 3. Storage failure after DB insert rolls back DB record and leaves no orphaned file
    def _fail_write_bytes(self: Path, data: bytes) -> int:
        raise OSError("Simulated disk full")

    monkeypatch.setattr(Path, "write_bytes", _fail_write_bytes)
    with pytest.raises(OSError, match="Simulated disk full"):
        await rag.ingest_pdf("c.pdf", pdf_bytes, "Doc C", "technical_manual", "TECH-101")

    assert await repo.get_knowledge_document("TECHM-403") is None
    assert not (upload_dir / "TECHM-403_c.pdf").exists()


def test_admin_only_knowledge_document_deletion_and_rbac(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Admin DELETE endpoint, 403 RBAC, 404, seeded protection, and audit cleanup."""
    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(
        "app.api.v1.knowledge.get_settings",
        lambda: Settings(local_upload_dir=str(upload_dir)),
    )

    admin_token, _ = create_access_token("TECH-103", "admin", "HYD", "Arjun Verma")
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Upload an isolated PDF
    pdf_bytes = _make_pdf_bytes("Deletable Admin Guide Content")
    up_res = client.post(
        "/api/v1/knowledge/upload",
        headers=admin_headers,
        files={"file": ("admin-del.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Admin Deletable Guide", "category": "technical_manual"},
    )
    assert up_res.status_code == 201
    doc_id = up_res.json()["document_id"]
    stored_pdf = upload_dir / f"{doc_id}_admin-del.pdf"
    assert stored_pdf.exists()

    # Non-Admin roles (technician, inventory_manager, operations_manager, lead_engineer) get 403
    for tech_id, non_admin_role in (
        ("TECH-101", "technician"),
        ("INV-201", "inventory_manager"),
        ("OPS-301", "operations_manager"),
        ("TECH-102", "lead_engineer"),
    ):
        tok, _ = create_access_token(tech_id, non_admin_role, "HYD", "Non Admin")
        res = client.delete(
            f"/api/v1/knowledge/documents/{doc_id}",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert res.status_code == 403
    assert stored_pdf.exists()

    # Technician token from fixture also gets 403
    fixture_del = client.delete(
        f"/api/v1/knowledge/documents/{doc_id}",
        headers=auth_headers,
    )
    assert fixture_del.status_code == 403

    # Missing document returns 404 for Admin
    missing_res = client.delete("/api/v1/knowledge/documents/TECHM-999", headers=admin_headers)
    assert missing_res.status_code == 404

    # Seeded document (SOP-402) is protected and cannot be deleted
    seeded_res = client.delete("/api/v1/knowledge/documents/SOP-402", headers=admin_headers)
    assert seeded_res.status_code == 409
    assert (
        client.get("/api/v1/knowledge/documents/SOP-402", headers=admin_headers).status_code
        == 200
    )

    # Admin deletes uploaded document -> removes DB doc, chunks, PDF file, and records audit event
    del_res = client.delete(f"/api/v1/knowledge/documents/{doc_id}", headers=admin_headers)
    assert del_res.status_code == 200
    body = del_res.json()
    assert body["status"] == "deleted"
    assert body["document_id"] == doc_id
    assert body["storage_cleaned"] is True
    assert body["audit_id"].startswith("AUD-")

    assert not stored_pdf.exists()
    assert (
        client.get(f"/api/v1/knowledge/documents/{doc_id}", headers=admin_headers).status_code
        == 404
    )

    search_after = client.post(
        "/api/v1/knowledge/search",
        headers=admin_headers,
        json={"query": "Deletable Admin Guide Content"},
    )
    assert not any(p["document_id"] == doc_id for p in search_after.json()["passages"])

    audits = client.get("/api/v1/audit-logs?limit=10", headers=admin_headers).json()
    assert any(
        a["audit_id"] == body["audit_id"]
        and a["technician_id"] == "TECH-103"
        and "delete_knowledge_document" in a["tools_invoked"]
        and a["final_db_changes"]["deleted_document_id"] == doc_id
        and a["final_db_changes"]["title"] == "Admin Deletable Guide"
        and a["final_db_changes"]["category"] == "technical_manual"
        for a in audits
    )


async def test_knowledge_delete_path_traversal_and_storage_failure_safety(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify path traversal is rejected and storage failures preserve DB records."""
    db = SQLiteDatabase(tmp_path / "delete_safety.db")
    await db.initialize()
    repo = SQLiteRepository(db)
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    outside_file = tmp_path / "outside_secret.pdf"
    outside_file.write_bytes(b"%PDF-1.4\noutside")

    settings = Settings(
        sqlite_db_path=str(tmp_path / "delete_safety.db"),
        local_upload_dir=str(upload_dir),
        sample_data_dir=str(tmp_path / "sample_data"),
    )
    rag = RagService(repo, settings)

    # 1. Path traversal in storage_uri / file_path is rejected and external file stays intact
    await repo.create_knowledge_document(
        {
            "document_id": "TECHM-450",
            "document_name": "evil.pdf",
            "title": "Traversal Test",
            "category": "technical_manual",
            "file_path": str(outside_file),
            "mime_type": "application/pdf",
            "file_size_bytes": 16,
            "total_pages": 1,
            "storage_uri": "local://../outside_secret.pdf",
            "is_demo_seeded": False,
            "uploaded_by": "TECH-101",
        },
        [
            {
                "chunk_id": "TECHM-450-P01",
                "document_id": "TECHM-450",
                "document_name": "evil.pdf",
                "page_number": 1,
                "section_title": "Test",
                "content": "Traversal content",
                "keywords": ["traversal"],
            }
        ],
    )
    with pytest.raises(Exception, match="path traversal"):
        await rag.delete_document("TECHM-450", "TECH-103")
    assert outside_file.exists()
    assert await repo.get_knowledge_document("TECHM-450") is not None

    # 2. Storage unlink failure preserves DB document and chunks
    pdf_bytes = _make_pdf_bytes("Protected against storage failure")
    created = await rag.ingest_pdf(
        "safe.pdf", pdf_bytes, "Safe Doc", "technical_manual", "TECH-101"
    )
    target_pdf = upload_dir / f"{created.document_id}_safe.pdf"
    assert target_pdf.exists()

    def _fail_unlink(self: Path, missing_ok: bool = False) -> None:
        raise OSError("Simulated unlink failure")

    monkeypatch.setattr(Path, "unlink", _fail_unlink)
    with pytest.raises(Exception, match="Failed to delete stored PDF file"):
        await rag.delete_document(created.document_id, "TECH-103")

    assert await repo.get_knowledge_document(created.document_id) is not None
    assert len(await repo.list_knowledge_chunks(created.document_id)) == 1
