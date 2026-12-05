"""Populate additional realistic multi-city hackathon mockup records."""

import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.sqlite import SQLiteDatabase
from app.repositories.interfaces import FieldPulseRepository
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.audit_service import AuditService
from app.services.mockup_documents import seed_extended_knowledge_corpus


async def populate_mockup_data(
    repo: FieldPulseRepository | None = None,
    settings: Settings | None = None,
) -> dict[str, int]:
    """Idempotently onboard more cities, inventory SKUs, incidents, work orders, and PDFs."""
    active_settings = settings or get_settings()
    if repo is None:
        db = SQLiteDatabase(active_settings.resolve_path(active_settings.sqlite_db_path))
        await db.initialize()
        repo = SQLiteRepository(db)
    audit_service = AuditService(repo)
    now = datetime.now(UTC).isoformat()

    extra_technicians = [
        {
            "technician_id": "TECH-103",
            "name": "Karthik Subramanian",
            "email": "karthik.maa@fieldpulse.ai",
            "role": "technician",
            "assigned_hub": "MAA",
            "preferred_languages": ["Tamil-English", "English"],
        },
        {
            "technician_id": "TECH-104",
            "name": "Aarav Deshmukh",
            "email": "aarav.bom@fieldpulse.ai",
            "role": "lead_engineer",
            "assigned_hub": "BOM",
            "preferred_languages": ["Hinglish", "English"],
        },
        {
            "technician_id": "TECH-105",
            "name": "Rohan Malhotra",
            "email": "rohan.del@fieldpulse.ai",
            "role": "technician",
            "assigned_hub": "DEL",
            "preferred_languages": ["Hinglish", "Hindi"],
        },
        {
            "technician_id": "TECH-106",
            "name": "Ananya Chatterjee",
            "email": "ananya.ccu@fieldpulse.ai",
            "role": "technician",
            "assigned_hub": "CCU",
            "preferred_languages": ["Bengali", "Hinglish", "English"],
        },
        {
            "technician_id": "INV-201",
            "name": "Meera Nair",
            "email": "meera.inv@fieldpulse.ai",
            "role": "inventory_manager",
            "assigned_hub": "HYD",
            "preferred_languages": ["English", "Hinglish"],
        },
        {
            "technician_id": "INV-202",
            "name": "Suresh Kulkarni",
            "email": "suresh.inv@fieldpulse.ai",
            "role": "inventory_manager",
            "assigned_hub": "BOM",
            "preferred_languages": ["English", "Hinglish"],
        },
        {
            "technician_id": "OPS-301",
            "name": "Vikram Sethi",
            "email": "vikram.ops@fieldpulse.ai",
            "role": "operations_manager",
            "assigned_hub": "HYD",
            "preferred_languages": ["English", "Hinglish"],
        },
    ]
    for tech in extra_technicians:
        if not await repo.get_technician(tech["technician_id"]):
            await repo.upsert_technician(
                {
                    **tech,
                    "password_hash": hash_password("fieldpulse-demo"),
                    "is_active": True,
                    "created_at": now,
                }
            )

    extra_assets = [
        {
            "asset_id": "AST-RACK-12",
            "rack_id": "Rack 12",
            "site_hub": "MAA",
            "hardware_model": "Dell PowerEdge R750",
            "serial_number": "SN-MAA-R12-7741",
            "status": "fault_reported",
            "primary_psu_part_id": "PSU-750W",
            "metadata": {"aisle": "Row-D", "hub_city": "Chennai", "is_mockup_seed": True},
        },
        {
            "asset_id": "AST-NET-05",
            "rack_id": "Rack 5",
            "site_hub": "BOM",
            "hardware_model": "Arista 7050X3-48YC12",
            "serial_number": "SN-BOM-N05-5520",
            "status": "operational",
            "primary_psu_part_id": "PSU-500W-ARISTA",
            "metadata": {"aisle": "Row-A", "hub_city": "Mumbai", "is_mockup_seed": True},
        },
        {
            "asset_id": "AST-STR-08",
            "rack_id": "Rack 8",
            "site_hub": "DEL",
            "hardware_model": "NetApp AFF A400",
            "serial_number": "SN-DEL-S08-9104",
            "status": "operational",
            "primary_psu_part_id": "IOM-12G-CTRL",
            "metadata": {"aisle": "Row-E", "hub_city": "Delhi NCR", "is_mockup_seed": True},
        },
        {
            "asset_id": "AST-RACK-14",
            "rack_id": "Rack 14",
            "site_hub": "PNQ",
            "hardware_model": "HPE ProLiant DL380 Gen11",
            "serial_number": "SN-PNQ-R14-6632",
            "status": "operational",
            "primary_psu_part_id": "PSU-800W-HPE",
            "metadata": {"aisle": "Row-B", "hub_city": "Pune", "is_mockup_seed": True},
        },
        {
            "asset_id": "AST-RACK-16",
            "rack_id": "Rack 16",
            "site_hub": "CCU",
            "hardware_model": "Dell PowerEdge R750",
            "serial_number": "SN-CCU-R16-8812",
            "status": "fault_reported",
            "primary_psu_part_id": "PSU-1200W-PLAT",
            "metadata": {"aisle": "Row-A", "hub_city": "Kolkata", "is_mockup_seed": True},
        },
    ]
    for asset in extra_assets:
        if not await repo.get_asset(asset["asset_id"]):
            await repo.upsert_asset({**asset, "updated_at": now})

    extra_inventory = [
        {
            "part_id": "PSU-500W-ARISTA",
            "part_name": "Arista 500W AC Hot-Swap Switch PSU",
            "part_description": (
                "Mockup Seed: Front-to-back airflow PSU for Arista 7050X3 switches."
            ),
            "hardware_compatibility": ["Arista 7050X3-48YC12", "Rack 5"],
            "warehouse_location": "BOM",
            "available_quantity": 6,
            "reserved_quantity": 2,
            "minimum_stock_level": 3,
        },
        {
            "part_id": "OPTIC-100G-QSFP28",
            "part_name": "100GbE QSFP28 CWDM4 Optical Transceiver",
            "part_description": "Mockup Seed: High-speed 100G spine-leaf optical module.",
            "hardware_compatibility": [
                "Arista 7050X3-48YC12",
                "Cisco Catalyst 9300-48P",
                "Rack 12",
            ],
            "warehouse_location": "MAA",
            "available_quantity": 9,
            "reserved_quantity": 3,
            "minimum_stock_level": 4,
        },
        {
            "part_id": "RAID-PERC-H755",
            "part_name": "Dell PERC H755 NVMe Front RAID Adapter",
            "part_description": "Mockup Seed: Hardware RAID controller for PowerEdge R750 storage.",
            "hardware_compatibility": ["Dell PowerEdge R750", "Rack 8", "Rack 12"],
            "warehouse_location": "DEL",
            "available_quantity": 2,
            "reserved_quantity": 1,
            "minimum_stock_level": 3,
        },
        {
            "part_id": "IOM-12G-CTRL",
            "part_name": "NetApp 12Gb SAS Shelf I/O Controller Module",
            "part_description": "Mockup Seed: Hot-swap dual-path storage shelf I/O controller.",
            "hardware_compatibility": ["NetApp AFF A400", "Rack 8"],
            "warehouse_location": "DEL",
            "available_quantity": 4,
            "reserved_quantity": 1,
            "minimum_stock_level": 2,
        },
        {
            "part_id": "DIMM-64G-DDR5",
            "part_name": "64GB DDR5-4800 ECC Registered RDIMM",
            "part_description": "Mockup Seed: Server memory kit for compute density upgrades.",
            "hardware_compatibility": [
                "HPE ProLiant DL380 Gen11",
                "Dell PowerEdge R750",
                "Rack 14",
            ],
            "warehouse_location": "PNQ",
            "available_quantity": 14,
            "reserved_quantity": 4,
            "minimum_stock_level": 5,
        },
        {
            "part_id": "DAC-25G-3M",
            "part_name": "25GbE SFP28 Passive Twinax DAC Cable (3m)",
            "part_description": "Mockup Seed: Intra-rack copper patch cable for ToR server links.",
            "hardware_compatibility": ["Arista 7050X3-48YC12", "Cisco Catalyst 9300-48P", "Rack 5"],
            "warehouse_location": "BOM",
            "available_quantity": 18,
            "reserved_quantity": 2,
            "minimum_stock_level": 5,
        },
        {
            "part_id": "BBU-UPS-48V",
            "part_name": "Rack PDU Inline 48V Battery Backup Unit",
            "part_description": "Mockup Seed: Emergency hold-up battery module for edge POP racks.",
            "hardware_compatibility": ["Dell PowerEdge R750", "Rack 12"],
            "warehouse_location": "MAA",
            "available_quantity": 1,
            "reserved_quantity": 1,
            "minimum_stock_level": 2,
        },
        {
            "part_id": "FAN-MOD-DL380",
            "part_name": "HPE DL380 Gen11 High-Airflow Fan Module",
            "part_description": (
                "Mockup Seed: Redundant hot-plug cooling rotor for HPE ProLiant bays."
            ),
            "hardware_compatibility": ["HPE ProLiant DL380 Gen11", "Rack 14"],
            "warehouse_location": "PNQ",
            "available_quantity": 8,
            "reserved_quantity": 1,
            "minimum_stock_level": 3,
        },
        {
            "part_id": "PSU-1200W-PLAT",
            "part_name": "1200W Platinum Redundant Server PSU",
            "part_description": (
                "Mockup Seed: High-wattage hot-plug PSU for Kolkata compute racks."
            ),
            "hardware_compatibility": ["Dell PowerEdge R750", "Rack 16"],
            "warehouse_location": "CCU",
            "available_quantity": 5,
            "reserved_quantity": 1,
            "minimum_stock_level": 2,
        },
        {
            "part_id": "NIC-25G-DUAL",
            "part_name": "Dual-Port 25GbE OCP 3.0 Network Adapter",
            "part_description": (
                "Mockup Seed: Redundant dual-port SFP28 mezzanine NIC for Rack 16."
            ),
            "hardware_compatibility": ["Dell PowerEdge R750", "Rack 16"],
            "warehouse_location": "CCU",
            "available_quantity": 2,
            "reserved_quantity": 0,
            "minimum_stock_level": 3,
        },
    ]
    inv_added = 0
    for part in extra_inventory:
        if not await repo.get_inventory_item(part["part_id"]):
            await repo.upsert_inventory_item({**part, "last_updated": now})
            inv_added += 1

    extra_incidents = [
        {
            "incident_id": "INC-7804",
            "rack_id": "Rack 12",
            "hardware_model": "Dell PowerEdge R750",
            "symptom": "Chennai pod primary PSU amber alert during grid transfer",
            "root_cause": "Primary PSU-750W rectifier surge wear",
            "resolution_steps": "Swapped dual PSU-750W modules and checked PDU-A/B load",
            "replaced_part_id": "PSU-750W",
            "resolution_time_minutes": 18,
            "source_system": "servicenow",
        },
        {
            "incident_id": "INC-7819",
            "rack_id": "Rack 5",
            "hardware_model": "Arista 7050X3-48YC12",
            "symptom": "Mumbai spine switch PSU Bay 2 thermal shutdown",
            "root_cause": "Failed PSU-500W-ARISTA internal fan",
            "resolution_steps": "Replaced PSU-500W-ARISTA in Mumbai BOM hub",
            "replaced_part_id": "PSU-500W-ARISTA",
            "resolution_time_minutes": 14,
            "source_system": "jira",
        },
        {
            "incident_id": "INC-7832",
            "rack_id": "Rack 14",
            "hardware_model": "HPE ProLiant DL380 Gen11",
            "symptom": "Correctable ECC DIMM threshold exceeded on Pune compute node",
            "root_cause": "Degraded DIMM channel C1 memory stick",
            "resolution_steps": "Replaced DIMM-64G-DDR5 kit and ran POST verification",
            "replaced_part_id": "DIMM-64G-DDR5",
            "resolution_time_minutes": 25,
            "source_system": "servicenow",
        },
        {
            "incident_id": "INC-7845",
            "rack_id": "Rack 16",
            "hardware_model": "Dell PowerEdge R750",
            "symptom": "Kolkata Salt Lake pod PowerEdge PSU-1200W-PLAT rail drop",
            "root_cause": "Monsoon utility transfer sag caused PSU rectifier trip",
            "resolution_steps": "Swapped PSU-1200W-PLAT from Kolkata CCU hub stock",
            "replaced_part_id": "PSU-1200W-PLAT",
            "resolution_time_minutes": 16,
            "source_system": "servicenow",
        },
    ]
    for inc in extra_incidents:
        await repo.upsert_incident({**inc, "created_at": now})

    mockup_orders = [
        {
            "work_order_id": "WO-9815",
            "technician_id": "TECH-101",
            "incident_id": "INC-7589",
            "rack_id": "Rack 2",
            "asset_id": "AST-NET-02",
            "issue_description": (
                "Demo Mockup: Uplink port 49 flapping and CRC errors on ToR switch"
            ),
            "diagnosed_issue": "Degraded SFP28 laser transceiver (SOP-511 Page 9)",
            "recommended_action": "Clean LC fiber patch and install SFP28-25G-SR",
            "required_spare_part": "SFP28-25G-SR",
            "quantity": 2,
            "warehouse": "HYD",
            "status": "completed",
            "session_id": "MOCK-SESSION-002",
            "user_query": "Rack 2 switch lo port 49 link flap avutundi, SOP chudu",
            "detected_language": "Telugu-English",
            "doc_id": "SOP-511",
            "doc_name": "SOP-511_NetworkTransceivers.pdf",
            "page": 9,
            "ai_ms": 465.0,
            "rag_ms": 62.0,
            "inv_ms": 24.0,
            "wo_ms": 41.0,
        },
        {
            "work_order_id": "WO-9824",
            "technician_id": "TECH-101",
            "incident_id": None,
            "rack_id": "Rack 9",
            "asset_id": "AST-RACK-09",
            "issue_description": (
                "Demo Mockup: Secondary PSU preventive load-balance inspection in BLR"
            ),
            "diagnosed_issue": "Redundant PSU firmware & rail check (SOP-402 Page 1)",
            "recommended_action": "Inspect dual PDU feeds and verify PSU-800W-HPE standby",
            "required_spare_part": "PSU-800W-HPE",
            "quantity": 2,
            "warehouse": "BLR",
            "status": "in_progress",
            "session_id": "MOCK-SESSION-003",
            "user_query": "Check redundant power supply SOP for Rack 9 in Bengaluru",
            "detected_language": "English",
            "doc_id": "SOP-402",
            "doc_name": "SOP-402_ServerPowerSupply.pdf",
            "page": 1,
            "ai_ms": 392.0,
            "rag_ms": 54.0,
            "inv_ms": 19.0,
            "wo_ms": 38.0,
        },
        {
            "work_order_id": "WO-9831",
            "technician_id": "TECH-102",
            "incident_id": None,
            "rack_id": "Rack 2",
            "asset_id": "AST-NET-02",
            "issue_description": "Demo Mockup: Scheduled Catalyst 9300 PSU-B redundancy check",
            "diagnosed_issue": "Preventive AC power module verification (SOP-402 Page 1)",
            "recommended_action": "Confirm PWR-C1-715WAC input rail stability",
            "required_spare_part": "PWR-C1-715WAC",
            "quantity": 1,
            "warehouse": "HYD",
            "status": "open",
            "session_id": "MOCK-SESSION-004",
            "user_query": "Rack 2 ke Cisco switch ka power module status check karo",
            "detected_language": "Hinglish",
            "doc_id": "SOP-402",
            "doc_name": "SOP-402_ServerPowerSupply.pdf",
            "page": 1,
            "ai_ms": 510.0,
            "rag_ms": 71.0,
            "inv_ms": 22.0,
            "wo_ms": 44.0,
        },
        {
            "work_order_id": "WO-9850",
            "technician_id": "TECH-103",
            "incident_id": "INC-7804",
            "rack_id": "Rack 12",
            "asset_id": "AST-RACK-12",
            "issue_description": "Chennai Pod-2 dual PowerEdge R750 primary PSU replacement",
            "diagnosed_issue": "Primary PSU rectifier failure (SOP-402 Page 14)",
            "recommended_action": "Replace 2x PSU-750W modules and verify PDU redundancy",
            "required_spare_part": "PSU-750W",
            "quantity": 3,
            "warehouse": "MAA",
            "status": "completed",
            "session_id": "MOCK-SESSION-005",
            "user_query": "Rack 12 Chennai hub primary PSU amber blink check",
            "detected_language": "English",
            "doc_id": "SOP-402",
            "doc_name": "SOP-402_ServerPowerSupply.pdf",
            "page": 14,
            "ai_ms": 420.0,
            "rag_ms": 48.0,
            "inv_ms": 18.0,
            "wo_ms": 34.0,
        },
        {
            "work_order_id": "WO-9851",
            "technician_id": "TECH-104",
            "incident_id": "INC-7819",
            "rack_id": "Rack 5",
            "asset_id": "AST-NET-05",
            "issue_description": "Mumbai spine switch Arista 7050X3 redundant PSU swap",
            "diagnosed_issue": "Seized PSU-500W-ARISTA internal fan bearing",
            "recommended_action": "Swap 2x PSU-500W-ARISTA units and check airflow",
            "required_spare_part": "PSU-500W-ARISTA",
            "quantity": 2,
            "warehouse": "BOM",
            "status": "completed",
            "session_id": "MOCK-SESSION-006",
            "user_query": "Mumbai Rack 5 Arista switch PSU thermal fault check karo",
            "detected_language": "Hinglish",
            "doc_id": "SOP-402",
            "doc_name": "SOP-402_ServerPowerSupply.pdf",
            "page": 1,
            "ai_ms": 440.0,
            "rag_ms": 59.0,
            "inv_ms": 20.0,
            "wo_ms": 37.0,
        },
        {
            "work_order_id": "WO-9852",
            "technician_id": "TECH-103",
            "incident_id": None,
            "rack_id": "Rack 12",
            "asset_id": "AST-RACK-12",
            "issue_description": "Chennai edge uplink capacity upgrade (100GbE optics)",
            "diagnosed_issue": "High RX optical attenuation on leaf-spine links (SOP-511 Page 9)",
            "recommended_action": "Deploy 4x OPTIC-100G-QSFP28 transceivers",
            "required_spare_part": "OPTIC-100G-QSFP28",
            "quantity": 4,
            "warehouse": "MAA",
            "status": "in_progress",
            "session_id": "MOCK-SESSION-007",
            "user_query": "Chennai hub ke liye 100G QSFP28 optics stock check karo",
            "detected_language": "Hinglish",
            "doc_id": "SOP-511",
            "doc_name": "SOP-511_NetworkTransceivers.pdf",
            "page": 9,
            "ai_ms": 432.0,
            "rag_ms": 55.0,
            "inv_ms": 21.0,
            "wo_ms": 36.0,
        },
        {
            "work_order_id": "WO-9853",
            "technician_id": "TECH-105",
            "incident_id": None,
            "rack_id": "Rack 8",
            "asset_id": "AST-STR-08",
            "issue_description": "Delhi NCR NetApp shelf path failover & SAS controller check",
            "diagnosed_issue": "Intermittent SAS lane CRC drop on shelf IOM-B",
            "recommended_action": "Replace IOM-12G-CTRL and verify multipath I/O",
            "required_spare_part": "IOM-12G-CTRL",
            "quantity": 2,
            "warehouse": "DEL",
            "status": "open",
            "session_id": "MOCK-SESSION-008",
            "user_query": "Delhi Rack 8 storage SAS module check karo",
            "detected_language": "Hinglish",
            "doc_id": "SOP-318",
            "doc_name": "SOP-318_ThermalCooling.pdf",
            "page": 1,
            "ai_ms": 455.0,
            "rag_ms": 60.0,
            "inv_ms": 23.0,
            "wo_ms": 39.0,
        },
        {
            "work_order_id": "WO-9854",
            "technician_id": "TECH-104",
            "incident_id": "INC-7832",
            "rack_id": "Rack 14",
            "asset_id": "AST-RACK-14",
            "issue_description": "Pune compute cluster DDR5 memory expansion & ECC scrub",
            "diagnosed_issue": "Channel C1 DIMM correctable ECC alert threshold exceeded",
            "recommended_action": "Install 4x DIMM-64G-DDR5 modules and validate BIOS POST",
            "required_spare_part": "DIMM-64G-DDR5",
            "quantity": 4,
            "warehouse": "PNQ",
            "status": "completed",
            "session_id": "MOCK-SESSION-009",
            "user_query": "Pune Rack 14 memory ECC error aur DIMM stock check",
            "detected_language": "Hinglish",
            "doc_id": "SOP-318",
            "doc_name": "SOP-318_ThermalCooling.pdf",
            "page": 8,
            "ai_ms": 405.0,
            "rag_ms": 51.0,
            "inv_ms": 17.0,
            "wo_ms": 32.0,
        },
        {
            "work_order_id": "WO-9855",
            "technician_id": "TECH-105",
            "incident_id": None,
            "rack_id": "Rack 8",
            "asset_id": "AST-STR-08",
            "issue_description": "Delhi NCR PowerEdge front NVMe RAID cache battery warning",
            "diagnosed_issue": "PERC H755 controller cache backup degraded",
            "recommended_action": "Swap RAID-PERC-H755 adapter during maintenance window",
            "required_spare_part": "RAID-PERC-H755",
            "quantity": 1,
            "warehouse": "DEL",
            "status": "open",
            "session_id": "MOCK-SESSION-010",
            "user_query": "Delhi hub PERC RAID controller spare check",
            "detected_language": "English",
            "doc_id": "SOP-402",
            "doc_name": "SOP-402_ServerPowerSupply.pdf",
            "page": 15,
            "ai_ms": 398.0,
            "rag_ms": 49.0,
            "inv_ms": 16.0,
            "wo_ms": 31.0,
        },
        {
            "work_order_id": "WO-9856",
            "technician_id": "TECH-101",
            "incident_id": "INC-7712",
            "rack_id": "Rack 4",
            "asset_id": "AST-RACK-04",
            "issue_description": "Hyderabad Row-B server PSU-750W batch preventive swap",
            "diagnosed_issue": "Primary PSU voltage ripple warning (SOP-402 Page 14)",
            "recommended_action": "Replace 2x PSU-750W units from Hyderabad hub stock",
            "required_spare_part": "PSU-750W",
            "quantity": 2,
            "warehouse": "HYD",
            "status": "completed",
            "session_id": "MOCK-SESSION-011",
            "user_query": "Rack 4 Hyderabad PSU-750W preventive check karo",
            "detected_language": "Hinglish",
            "doc_id": "SOP-402",
            "doc_name": "SOP-402_ServerPowerSupply.pdf",
            "page": 14,
            "ai_ms": 415.0,
            "rag_ms": 53.0,
            "inv_ms": 19.0,
            "wo_ms": 35.0,
        },
        {
            "work_order_id": "WO-9857",
            "technician_id": "TECH-106",
            "incident_id": "INC-7845",
            "rack_id": "Rack 16",
            "asset_id": "AST-RACK-16",
            "issue_description": "Kolkata Row-A Rack 16 PSU-1200W-PLAT amber rail fault",
            "diagnosed_issue": "High-wattage PSU failure (SOP-402 Page 14)",
            "recommended_action": "Replace 2x PSU-1200W-PLAT units from Kolkata CCU hub",
            "required_spare_part": "PSU-1200W-PLAT",
            "quantity": 2,
            "warehouse": "CCU",
            "status": "in_progress",
            "session_id": "MOCK-SESSION-012",
            "user_query": "Kolkata Rack 16 power fault SOP check korun",
            "detected_language": "Bengali",
            "doc_id": "SOP-402",
            "doc_name": "SOP-402_ServerPowerSupply.pdf",
            "page": 14,
            "ai_ms": 425.0,
            "rag_ms": 56.0,
            "inv_ms": 20.0,
            "wo_ms": 36.0,
        },
        {
            "work_order_id": "WO-9858",
            "technician_id": "TECH-106",
            "incident_id": None,
            "rack_id": "Rack 16",
            "asset_id": "AST-RACK-16",
            "issue_description": "Kolkata Rack 16 OCP 25GbE mezzanine link drop",
            "diagnosed_issue": "Port 2 optical link loss (SOP-511 Page 9)",
            "recommended_action": "Swap NIC-25G-DUAL adapter and verify uplink",
            "required_spare_part": "NIC-25G-DUAL",
            "quantity": 1,
            "warehouse": "CCU",
            "status": "open",
            "session_id": "MOCK-SESSION-013",
            "user_query": "Rack 16 e 25G NIC card check korun",
            "detected_language": "Bengali",
            "doc_id": "SOP-511",
            "doc_name": "SOP-511_NetworkTransceivers.pdf",
            "page": 9,
            "ai_ms": 438.0,
            "rag_ms": 58.0,
            "inv_ms": 21.0,
            "wo_ms": 37.0,
        },
    ]

    wo_inserted = 0
    for item in mockup_orders:
        if await repo.get_work_order(item["work_order_id"]):
            continue
        total_ms = item["ai_ms"] + item["rag_ms"] + item["inv_ms"] + item["wo_ms"]
        citations = [f"{item['doc_name']} (Page {item['page']})"]
        if item["incident_id"]:
            citations.append(item["incident_id"])
        audit_ev = await audit_service.record_event(
            technician_id=item["technician_id"],
            session_id=item["session_id"],
            user_query=item["user_query"],
            detected_language=item["detected_language"],
            retrieved_documents=[
                {
                    "document_id": item["doc_id"],
                    "document_name": item["doc_name"],
                    "page_number": item["page"],
                }
            ],
            citations=citations,
            tools_invoked=["search_sop", "search_incident_history", "check_inventory"],
            tool_execution_status="SUCCESS",
            proposed_operation={
                "work_order_id": item["work_order_id"],
                "part_id": item["required_spare_part"],
                "rack_id": item["rack_id"],
                "quantity": item["quantity"],
                "warehouse": item["warehouse"],
            },
            confirmation_status="CONFIRMED",
            final_db_changes={
                "work_order_id": item["work_order_id"],
                "status": item["status"],
            },
            ai_latency_ms=item["ai_ms"],
            rag_latency_ms=item["rag_ms"],
            inventory_latency_ms=item["inv_ms"],
            work_order_latency_ms=item["wo_ms"],
            total_latency_ms=total_ms,
        )
        age_offset_h = (
            10
            if item["work_order_id"] == "WO-9852"
            else 8
            if item["work_order_id"] == "WO-9853"
            else 3
            if item["work_order_id"] in {"WO-9855", "WO-9858"}
            else 0
        )
        wo_created = (
            (datetime.now(UTC) - timedelta(hours=age_offset_h)).isoformat()
            if age_offset_h > 0
            else now
        )
        await repo.create_work_order_atomic(
            {
                "work_order_id": item["work_order_id"],
                "technician_id": item["technician_id"],
                "incident_id": item["incident_id"],
                "rack_id": item["rack_id"],
                "asset_id": item["asset_id"],
                "issue_description": item["issue_description"],
                "diagnosed_issue": item["diagnosed_issue"],
                "recommended_action": item["recommended_action"],
                "required_spare_part": item["required_spare_part"],
                "quantity": item["quantity"],
                "warehouse": item["warehouse"],
                "status": item["status"],
                "created_at": wo_created,
                "confirmation_timestamp": wo_created,
                "audit_reference": audit_ev.audit_id,
                "idempotency_key": (
                    f"mock-{item['work_order_id'].lower()}-"
                    f"{uuid.uuid5(uuid.NAMESPACE_DNS, item['work_order_id'])}"
                ),
            }
        )
        wo_inserted += 1

    docs_added = await seed_extended_knowledge_corpus(repo, active_settings)

    # Also seed sample historical recorded voice sessions for audit playback
    sample_sessions = [
        {
            "session_id": "MOCK-CONV-HYD-01",
            "technician_id": "TECH-101",
            "detected_language": "Hinglish",
            "active_asset_id": "AST-RACK-04",
            "active_rack_id": "Rack 4",
            "messages": [
                (
                    "technician",
                    "Rack 4 pe amber light blink ho raha hai, SOP check karo.",
                    "Hinglish",
                    False,
                    False,
                ),
                (
                    "ai",
                    (
                        "SOP-402 Page 14 ke hisab se Primary PSU failure hai. Hyderabad warehouse "
                        "mein 4x PSU-750W available hain."
                    ),
                    "Hinglish",
                    False,
                    True,
                ),
                ("technician", "ठीक है, कर दो।", "Hinglish", False, False),
                (
                    "system",
                    "Work order WO-9856 created and 2x PSU-750W reserved in HYD.",
                    "Hinglish",
                    False,
                    False,
                ),
                (
                    "ai",
                    "Theek hai, Work Order create ho gaya hai. Agar aur madad chahiye toh bataiye.",
                    "Hinglish",
                    False,
                    False,
                ),
            ],
        },
        {
            "session_id": "MOCK-CONV-NEP-01",
            "technician_id": "TECH-101",
            "detected_language": "Nepali-English",
            "active_asset_id": "AST-RACK-06",
            "active_rack_id": "Rack 6",
            "messages": [
                (
                    "technician",
                    "Rack 6 ma pahelo batti baliraheko chha, SOP check garnuhos.",
                    "Nepali-English",
                    False,
                    False,
                ),
                (
                    "ai",
                    (
                        "SOP-402 Page 14 anusar Primary PSU fail bhaeko chha. Hyderabad hub ma 4x "
                        "PSU-750W chha."
                    ),
                    "Nepali-English",
                    False,
                    True,
                ),
                ("technician", "Hunchha, garnuhos.", "Nepali-English", False, False),
                (
                    "ai",
                    (
                        "Hunchha, Work Order tayar gariyeko chha. Aru kehi sahayog chahinchha "
                        "bhane bhannuhola."
                    ),
                    "Nepali-English",
                    False,
                    False,
                ),
            ],
        },
    ]
    for sess in sample_sessions:
        if not await repo.get_voice_session(sess["session_id"]):
            await repo.upsert_voice_session(
                {
                    "session_id": sess["session_id"],
                    "technician_id": sess["technician_id"],
                    "status": "closed",
                    "ui_state": "idle",
                    "detected_language": sess["detected_language"],
                    "active_asset_id": sess["active_asset_id"],
                    "active_rack_id": sess["active_rack_id"],
                    "started_at": now,
                    "ended_at": now,
                }
            )
            for speaker, text_msg, lang, was_int, is_rb in sess["messages"]:
                await repo.append_conversation_message(
                    {
                        "session_id": sess["session_id"],
                        "speaker": speaker,
                        "text": text_msg,
                        "language": lang,
                        "was_interrupted": was_int,
                        "is_read_back": is_rb,
                    }
                )

    return {
        "inventory_added": inv_added,
        "work_orders_added": wo_inserted,
        "documents_added": docs_added,
    }
