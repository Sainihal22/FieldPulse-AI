"""Idempotent hackathon demo seeder generating real multi-page SOP PDFs and DB fixtures."""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.core.config import Settings
from app.core.security import hash_password
from app.repositories.interfaces import FieldPulseRepository
from app.services.audit_service import AuditService


def _build_pdf(target_path: Path, doc_code: str, doc_title: str, pages: dict[int, tuple[str, list[str]]]) -> None:
    """Create a multi-page enterprise PDF document using ReportLab."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    max_page = max(pages.keys())
    c = canvas.Canvas(str(target_path), pagesize=letter)
    for page_num in range(1, max_page + 1):
        c.setFont("Helvetica-Bold", 13)
        c.drawString(54, 748, f"{doc_code} — {doc_title} (Demo Seed Document)")
        c.setFont("Helvetica", 9)
        c.drawString(54, 732, f"Enterprise Data Center Operations | Page {page_num} of {max_page}")
        c.line(54, 724, 558, 724)

        section_title, lines = pages.get(
            page_num,
            (
                f"Section {page_num}.1 General Operational Reference",
                [
                    f"Standard compliance and ESD safety checklist for {doc_title}.",
                    "Technicians must wear grounded ESD wrist straps before servicing rack FRUs.",
                    "Refer to specific fault code sections for part numbers and escalation thresholds.",
                ],
            ),
        )
        c.setFont("Helvetica-Bold", 11)
        c.drawString(54, 698, section_title)
        c.setFont("Helvetica", 10)
        y = 674
        for line in lines:
            c.drawString(54, y, line)
            y -= 18
        c.showPage()
    c.save()


def _extract_pdf_chunks(pdf_path: Path, document_id: str, document_name: str) -> tuple[int, list[dict[str, Any]]]:
    """Extract text page-by-page using pypdf so citations reflect exact page numbers."""
    reader = PdfReader(str(pdf_path))
    chunks: list[dict[str, Any]] = []
    for idx, page in enumerate(reader.pages, start=1):
        raw_text = (page.extract_text() or "").strip()
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        section_title = lines[2] if len(lines) > 2 else f"Page {idx}"
        content = " ".join(lines)
        tokens = sorted({tok.strip(".,:;()[]").lower() for tok in content.split() if len(tok) > 2})
        chunks.append(
            {
                "chunk_id": f"{document_id}-P{idx:02d}",
                "document_id": document_id,
                "document_name": document_name,
                "page_number": idx,
                "section_title": section_title[:140],
                "content": content,
                "keywords": tokens[:60],
            }
        )
    return len(reader.pages), chunks


def _ensure_demo_pdfs(sop_dir: Path) -> list[dict[str, Any]]:
    """Generate demo SOP PDFs if missing and return metadata descriptors."""
    specs = [
        {
            "document_id": "SOP-402",
            "document_name": "SOP-402_ServerPowerSupply.pdf",
            "title": "Server Power Supply Fault Diagnostics & Hot-Swap Replacement",
            "category": "sop",
            "pages": {
                1: (
                    "1. Scope & Safety Precautions",
                    [
                        "Covers Dell PowerEdge R750 / R650 redundant AC/DC PSU modules in Tier-2/3 hubs.",
                        "Confirm dual-feed PDU redundancy (PDU-A and PDU-B) prior to hot-swap removal.",
                    ],
                ),
                14: (
                    "14.3 Power Supply LED Fault Matrix & PSU-750W Replacement",
                    [
                        "Amber LED Blinking (1 Hz) on PSU Bay 1 or Bay 2 indicates Primary PSU Failure or DC rail fault.",
                        "Symptom: Amber light blinking, PSU redundancy lost alert in iDRAC / rack telemetry.",
                        "Recommended Replacement Component: PSU-750W (750W Platinum Hot-Plug Power Supply).",
                        "Procedure: 1) Verify spare PSU-750W availability in regional warehouse (HYD/BLR).",
                        "2) Confirm Rack ID and release retention latch on failed PSU bay while PDU redundancy holds.",
                        "3) Slide replacement PSU-750W firmly until latch clicks; verify solid green AC/DC LED.",
                        "4) Create Work Order and log part reservation before leaving rack bay.",
                    ],
                ),
                15: (
                    "15. Post-Replacement Verification",
                    [
                        "Verify iDRAC Health Status returns to OK and power redundancy reads Full Redundant.",
                    ],
                ),
            },
        },
        {
            "document_id": "SOP-318",
            "document_name": "SOP-318_ThermalCooling.pdf",
            "title": "Data Center Rack Thermal & Fan Module Maintenance",
            "category": "hardware_manual",
            "pages": {
                1: (
                    "1. Airflow & Thermal Thresholds",
                    [
                        "Standard cold-aisle inlet temperature range: 18C to 27C.",
                    ],
                ),
                6: (
                    "6.2 Chassis Fan Bay Tachometer Fault & FAN-MOD-R750 Swap",
                    [
                        "Warning: Fan RPM below 1500 RPM or Amber Fan LED indicates seized rotor bearing.",
                        "Recommended Replacement Component: FAN-MOD-R750 (High-Performance Chassis Fan Module).",
                        "Procedure: Lift blue release tab, extract failed fan module, seat FAN-MOD-R750.",
                    ],
                ),
                8: (
                    "8. Escalation Matrix",
                    ["Escalate to site HVAC lead if inlet temperature exceeds 32C after fan swap."],
                ),
            },
        },
        {
            "document_id": "SOP-511",
            "document_name": "SOP-511_NetworkTransceivers.pdf",
            "title": "Top-of-Rack Switch Optical Uplink & SFP28 Troubleshooting",
            "category": "network_doc",
            "pages": {
                1: (
                    "1. Optical Safety & Fiber Cleaning",
                    ["Always inspect and clean LC/UPC connectors before inserting optical transceivers."],
                ),
                9: (
                    "9.4 Link Flapping & SFP28-25G-SR Replacement",
                    [
                        "Symptom: Uplink interface link flapping, CRC errors, or RX optical power below -14 dBm.",
                        "Recommended Replacement Component: SFP28-25G-SR (25GbE SFP28 Optical Transceiver).",
                        "Verify compatibility with Cisco Catalyst 9300-48P and Arista 7050X3 uplinks.",
                    ],
                ),
                10: (
                    "10. Post-Swap Validation",
                    ["Confirm zero CRC increments over 5 minutes and BGP/LACP neighbors Up."],
                ),
            },
        },
    ]

    results: list[dict[str, Any]] = []
    for spec in specs:
        pdf_path = sop_dir / spec["document_name"]
        if not pdf_path.exists():
            _build_pdf(pdf_path, spec["document_id"], spec["title"], spec["pages"])
        total_pages, chunks = _extract_pdf_chunks(pdf_path, spec["document_id"], spec["document_name"])
        results.append(
            {
                "doc": {
                    "document_id": spec["document_id"],
                    "document_name": spec["document_name"],
                    "title": spec["title"],
                    "category": spec["category"],
                    "file_path": str(pdf_path),
                    "mime_type": "application/pdf",
                    "file_size_bytes": pdf_path.stat().st_size,
                    "total_pages": total_pages,
                    "storage_uri": f"local://{pdf_path.name}",
                    "is_demo_seeded": True,
                    "uploaded_by": "SYSTEM_SEED",
                    "created_at": datetime.now(UTC).isoformat(),
                },
                "chunks": chunks,
            }
        )
    return results


async def seed_demo_data(repo: FieldPulseRepository, settings: Settings) -> None:
    """Seed technicians, assets, inventory, incidents, SOP PDFs, and baseline activity."""
    sample_dir = settings.resolve_path(settings.sample_data_dir)
    now = datetime.now(UTC).isoformat()

    tech_path = sample_dir / "technicians.json"
    if tech_path.exists():
        for tech in json.loads(tech_path.read_text(encoding="utf-8")):
            await repo.upsert_technician(
                {
                    "technician_id": tech["technician_id"],
                    "name": tech["name"],
                    "email": tech["email"],
                    "password_hash": hash_password(tech["demo_password"]),
                    "role": tech["role"],
                    "assigned_hub": tech["assigned_hub"],
                    "preferred_languages": tech["preferred_languages"],
                    "is_active": True,
                    "created_at": now,
                }
            )

    assets_path = sample_dir / "assets.json"
    if assets_path.exists():
        for asset in json.loads(assets_path.read_text(encoding="utf-8")):
            await repo.upsert_asset({**asset, "updated_at": now})

    inv_path = sample_dir / "inventory.json"
    if inv_path.exists():
        for part in json.loads(inv_path.read_text(encoding="utf-8")):
            await repo.upsert_inventory_item({**part, "last_updated": now})

    inc_path = sample_dir / "incident_tickets" / "incidents.json"
    if inc_path.exists():
        for inc in json.loads(inc_path.read_text(encoding="utf-8")):
            await repo.upsert_incident({**inc, "created_at": now})

    for doc_bundle in _ensure_demo_pdfs(sample_dir / "sop_documents"):
        await repo.upsert_knowledge_document(doc_bundle["doc"], doc_bundle["chunks"])

    # Seed one completed historical work order + baseline audit event if database is fresh
    existing_wos = await repo.list_work_orders()
    if not existing_wos:
        audit_service = AuditService(repo)
        baseline_audit = await audit_service.record_event(
            technician_id="TECH-102",
            session_id="SEED-SESSION-001",
            user_query="Rack 4 pe fan noise aa raha hai, SOP check karo",
            detected_language="Hinglish",
            retrieved_documents=[
                {
                    "document_id": "SOP-318",
                    "document_name": "SOP-318_ThermalCooling.pdf",
                    "page_number": 6,
                }
            ],
            citations=["SOP-318_ThermalCooling.pdf (Page 6)", "INC-7640"],
            tools_invoked=["search_sop", "search_incident_history", "check_inventory"],
            tool_execution_status="SUCCESS",
            proposed_operation={
                "work_order_id": "WO-9801",
                "part_id": "FAN-MOD-R750",
                "rack_id": "Rack 4",
                "quantity": 1,
                "warehouse": "HYD",
            },
            confirmation_status="CONFIRMED",
            final_db_changes={"work_order_id": "WO-9801", "status": "completed"},
            ai_latency_ms=410.0,
            rag_latency_ms=85.0,
            inventory_latency_ms=32.0,
            work_order_latency_ms=48.0,
            total_latency_ms=575.0,
        )
        await repo.create_work_order_atomic(
            {
                "work_order_id": "WO-9801",
                "technician_id": "TECH-102",
                "incident_id": "INC-7640",
                "rack_id": "Rack 4",
                "asset_id": "AST-RACK-04",
                "issue_description": "Demo Seed: Fan Bay 3 thermal warning resolved earlier",
                "diagnosed_issue": "Seized cooling fan bearing (SOP-318 Page 6)",
                "recommended_action": "Replace FAN-MOD-R750 and verify inlet temp",
                "required_spare_part": "FAN-MOD-R750",
                "quantity": 1,
                "warehouse": "HYD",
                "status": "completed",
                "created_at": now,
                "confirmation_timestamp": now,
                "audit_reference": baseline_audit.audit_id,
                "idempotency_key": f"seed-wo-9801-{uuid.uuid5(uuid.NAMESPACE_DNS, 'wo-9801')}",
            }
        )
