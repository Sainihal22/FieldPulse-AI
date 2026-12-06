"""Extended 32-document enterprise PDF corpus for multi-city Knowledge Base seeding."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.repositories.interfaces import FieldPulseRepository
from app.services.enterprise_documents import ENTERPRISE_EIGHT_CATEGORY_SPECS
from app.services.seed_service import _build_pdf, _extract_pdf_chunks

EXTENDED_DOCUMENT_SPECS: list[dict[str, Any]] = [
    {
        "document_id": "SOP-601",
        "document_name": "SOP-601_DellPowerEdgeR750_BIOS_Firmware.pdf",
        "title": "Dell PowerEdge R750 BIOS & iDRAC9 Lifecycle Recovery",
        "category": "hardware_manual",
        "pages": {
            1: (
                "1. iDRAC9 Pre-Update Verification",
                [
                    "Verify dual PSU redundancy (PSU-750W) before flashing BIOS.",
                    "Capture current LC log and SEL event snapshot.",
                ],
            ),
            2: (
                "2. NVRAM Clear & Recovery Jumper",
                [
                    "Drain flea power for 30 seconds after removing AC cords.",
                    "Verify POST finishes under 180 seconds on Rack 4 / Rack 6 nodes.",
                ],
            ),
            3: (
                "3. Post-Flash Health Validation",
                ["Confirm iDRAC GUI reports Green Healthy and Redundant Power."],
            ),
        },
    },
    {
        "document_id": "SOP-602",
        "document_name": "SOP-602_HPE_DL380_Gen11_PowerFaults.pdf",
        "title": "HPE ProLiant DL380 Gen11 Flex Slot PSU-800W-HPE Guide",
        "category": "sop",
        "pages": {
            1: (
                "1. Amber Health LED Fault Matrix",
                [
                    (
                        "Solid amber or blinking amber on Flex Slot bay 1/2 indicates "
                        "PSU-800W-HPE rail drop."
                    ),
                    "Applies to Bengaluru (BLR) Rack 9 and Pune (PNQ) Rack 14 clusters.",
                ],
            ),
            2: (
                "2. Hot-Swap Procedure",
                [
                    (
                        "Check iLO 6 power meter < 480W single-feed load before unlatching failed "
                        "unit."
                    ),
                    "Slide replacement PSU-800W-HPE until release handle locks flush.",
                ],
            ),
            3: (
                "3. Escalation Criteria",
                ["If PDU input voltage < 200V AC, escalate to facilities electrical team."],
            ),
        },
    },
    {
        "document_id": "SOP-603",
        "document_name": "SOP-603_Arista_7050X3_SpineLeaf_Optics.pdf",
        "title": "Arista 7050X3-48YC12 100GbE QSFP28 & PSU-500W-ARISTA Manual",
        "category": "network_doc",
        "pages": {
            1: (
                "1. Switch PSU Airflow & Faults",
                [
                    "Verify front-to-back fan direction matches PSU-500W-ARISTA part color coding.",
                    "Amber PSU LED on Rack 5 Mumbai switch requires immediate standby PSU check.",
                ],
            ),
            2: (
                "2. 100G QSFP28 CWDM4 Troubleshooting",
                [
                    "Run show interfaces transceiver DOM to inspect TX/RX optical dBm.",
                    "Clean MPO/LC duplex connector before inserting OPTIC-100G-QSFP28.",
                ],
            ),
            3: (
                "3. EVPN Uplink Reconvergence",
                ["Confirm BGP neighbor state Established and zero PCS link errors for 3 minutes."],
            ),
        },
    },
    {
        "document_id": "SOP-604",
        "document_name": "SOP-604_Cisco_Catalyst9300_StackWise.pdf",
        "title": "Cisco Catalyst 9300-48P StackWise & PWR-C1-715WAC Maintenance",
        "category": "network_doc",
        "pages": {
            1: (
                "1. Redundant AC Power Bay Swap",
                [
                    "PWR-C1-715WAC bay B provides N+1 redundancy on Rack 2 ToR switch.",
                    "Verify show env power indicates OK on primary unit before removal.",
                ],
            ),
            2: (
                "2. StackWise-480 Cable Seating",
                [
                    "Torque stack cable thumbscrews evenly after inspecting bent backplane pins.",
                    "Confirm Stack Member state Ready without version mismatch.",
                ],
            ),
            3: (
                "3. SFP28 / SFP+ Uplink Validation",
                ["Verify zero input CRC/giants increments on TenGigabitEthernet1/1/1."],
            ),
        },
    },
    {
        "document_id": "SOP-605",
        "document_name": "SOP-605_NetApp_AFF_A400_SAS_Failover.pdf",
        "title": "NetApp AFF A400 Storage Shelf IOM-12G-CTRL Replacement SOP",
        "category": "sop",
        "pages": {
            1: (
                "1. SAS Multipath Verification",
                [
                    (
                        "Confirm both Path A and Path B report optimal before servicing "
                        "IOM-12G-CTRL on Rack 8."
                    ),
                    "Do not disconnect both mini-SAS HD cables simultaneously.",
                ],
            ),
            2: (
                "2. Controller Replacement Steps",
                [
                    "Depress cam latch on failed IOM-12G-CTRL, wait 15 seconds for spin-down.",
                    "Insert replacement IOM-12G-CTRL until orange attention LED clears.",
                ],
            ),
            3: (
                "3. Storage Failback Check",
                ["Verify storage shelf status Optimal and SAS PHY errors remain zero."],
            ),
        },
    },
    {
        "document_id": "SOP-606",
        "document_name": "SOP-606_NVMe_U3_SSD_WearLevel_Swap.pdf",
        "title": "1.92TB NVMe U.3 Enterprise SSD Hot-Plug & Rebuild Procedure",
        "category": "hardware_manual",
        "pages": {
            1: (
                "1. Drive Predictive Failure & SMART Alerts",
                [
                    "Media wear indicator below 5% or amber bay LED requires NVME-1920G-U3 swap.",
                    "Confirm RAID mirror/parity state Degraded-Redundant before pulling carrier.",
                ],
            ),
            2: (
                "2. Hot-Plug Swap Timing",
                [
                    (
                        "Wait 30 seconds after unlatching caddy before sliding drive out of PCIe "
                        "midplane."
                    ),
                    (
                        "Insert replacement NVME-1920G-U3 smoothly and verify green rebuild "
                        "activity LED."
                    ),
                ],
            ),
            3: (
                "3. Verification",
                ["Confirm virtual disk transitions to Rebuilding cleanly in PERC / Smart Storage."],
            ),
        },
    },
    {
        "document_id": "SOP-607",
        "document_name": "SOP-607_DDR5_ECC_DIMM_Triage.pdf",
        "title": "64GB DDR5-4800 ECC RDIMM Channel Fault Isolation & Replacement",
        "category": "hardware_manual",
        "pages": {
            1: (
                "1. Correctable vs Uncorrectable ECC Thresholds",
                [
                    (
                        "Over 50 correctable ECC events per hour on a DIMM slot triggers "
                        "DIMM-64G-DDR5 replacement."
                    ),
                    (
                        "Always match rank, speed (4800 MT/s), and vendor pair on Pune / BLR "
                        "compute nodes."
                    ),
                ],
            ),
            2: (
                "2. ESD & Seating Procedure",
                [
                    "Power node down cleanly after migrating VM workloads.",
                    "Press DIMM-64G-DDR5 down firmly until outer retaining clips click vertically.",
                ],
            ),
            3: (
                "3. Memory Scrub Validation",
                ["Run extended POST memory test and verify zero ECC counter growth."],
            ),
        },
    },
    {
        "document_id": "SOP-608",
        "document_name": "SOP-608_ColdAisle_Containment_HVAC.pdf",
        "title": "Cold-Aisle Containment Thermal Excursion & CRAC Balancing",
        "category": "sop",
        "pages": {
            1: (
                "1. Temperature Alarm Thresholds",
                [
                    "Warning at 27C inlet; critical threshold at 32C inlet on all regional pods.",
                    (
                        "Verify perforated floor tiles and blanking panels are sealed before "
                        "escalating."
                    ),
                ],
            ),
            2: (
                "2. CRAC Unit Airflow Check",
                [
                    "Inspect chilled-water valve actuator % and return air delta-T.",
                    "Log ambient vs rack telemetry in work order before closing.",
                ],
            ),
            3: (
                "3. Thermal Recovery Checklist",
                ["Wait 15 minutes for aisle stabilization and confirm chassis fan RPM < 65%."],
            ),
        },
    },
    {
        "document_id": "SOP-609",
        "document_name": "SOP-609_Rack_PDU_DualFeed_Balancing.pdf",
        "title": "Dual-Feed 3-Phase Rack PDU Load Balancing & Breaker Reset",
        "category": "sop",
        "pages": {
            1: (
                "1. A/B Feed Load Split Policy",
                [
                    (
                        "Maintain each PDU feed below 45% continuous breaker capacity so A+B "
                        "failover never trips."
                    ),
                    "Inspect PDU-A and PDU-B ammeters before hot-swapping any server PSU.",
                ],
            ),
            2: (
                "2. Breaker Trip Triage",
                ["Never re-close a tripped branch breaker without isolating the shorted PSU cord."],
            ),
            3: (
                "3. Sign-Off Telemetry",
                ["Record L1/L2/L3 phase currents in the maintenance work order notes."],
            ),
        },
    },
    {
        "document_id": "SOP-610",
        "document_name": "SOP-610_Inline_48V_BBU_UPS_Maintenance.pdf",
        "title": "Rack Inline 48V Battery Backup Unit (BBU-UPS-48V) Service Guide",
        "category": "sop",
        "pages": {
            1: (
                "1. BBU State-of-Charge Alarms",
                [
                    (
                        "Runtime prediction below 4 minutes or amber battery fault requires BBU- "
                        "UPS-48V swap."
                    ),
                    "Applies to edge POP racks in Chennai (MAA) and Delhi NCR (DEL).",
                ],
            ),
            2: (
                "2. Hot-Swap Isolation",
                ["Engage maintenance bypass switch before removing spent battery pack."],
            ),
            3: (
                "3. Float Charge Confirmation",
                ["Confirm charger status transitions to Absorption/Float at 54.0V DC."],
            ),
        },
    },
    {
        "document_id": "SOP-611",
        "document_name": "SOP-611_DAC_Twinax_ShortReach_Cabling.pdf",
        "title": "25GbE SFP28 Twinax DAC Cable (DAC-25G-3M) Routing & CRC Guide",
        "category": "network_doc",
        "pages": {
            1: (
                "1. Minimum Bend Radius",
                [
                    "Maintain minimum 35mm bend radius for passive copper DAC-25G-3M assemblies.",
                    "Pinched cables inside vertical managers cause intermittent FEC/CRC bursts.",
                ],
            ),
            2: (
                "2. Replacement & Labeling",
                ["Swap faulty cable with tested DAC-25G-3M and apply Tier-1 rack port labels."],
            ),
            3: (
                "3. Port Counter Verification",
                ["Clear interface counters and verify zero FCS/symbol errors over 5 minutes."],
            ),
        },
    },
    {
        "document_id": "SOP-612",
        "document_name": "SOP-612_HPE_DL380_Cooling_FanArray.pdf",
        "title": "HPE DL380 Gen11 High-Airflow Fan Module (FAN-MOD-DL380) SOP",
        "category": "hardware_manual",
        "pages": {
            1: (
                "1. Fan Zone Redundancy",
                [
                    "A single failed fan rotor drives remaining rotors to 100% RPM acoustic alert.",
                    "Identify amber fan bay LED under chassis top cover.",
                ],
            ),
            2: (
                "2. Hot-Plug Swap",
                ["Lift FAN-MOD-DL380 straight out using purple latch; reseat new module firmly."],
            ),
            3: (
                "3. Acoustic & Thermal Normalization",
                ["Verify fan speed drops back to baseline 28-35% PWM in iLO."],
            ),
        },
    },
    {
        "document_id": "SOP-613",
        "document_name": "SOP-613_PERC_H755_CacheVault_Replace.pdf",
        "title": "Dell PERC H755 NVMe RAID Adapter (RAID-PERC-H755) Service SOP",
        "category": "sop",
        "pages": {
            1: (
                "1. Write-Back Cache Fallback Warning",
                [
                    (
                        "Degraded CacheVault supercapacitor forces controller into write-through "
                        "mode, reducing IOPS."
                    )
                ],
            ),
            2: (
                "2. Replacement Workflow",
                [
                    (
                        "Drain OS I/O, pull riser cage, swap RAID-PERC-H755 adapter, and "
                        "reconnect SL8 cables."
                    )
                ],
            ),
            3: (
                "3. Foreign Config Import",
                ["Import foreign RAID metadata from backplane and confirm Virtual Disk Optimal."],
            ),
        },
    },
    {
        "document_id": "SOP-614",
        "document_name": "SOP-614_BGP_EVPN_SpineFailover.pdf",
        "title": "Top-of-Rack BGP EVPN & LACP Port-Channel Maintenance Drain",
        "category": "network_doc",
        "pages": {
            1: (
                "1. Pre-Maintenance BGP Grace Drain",
                [
                    (
                        "Apply route-map MAINTENANCE-OUT before servicing spine optics or power "
                        "supplies."
                    )
                ],
            ),
            2: (
                "2. LACP Active Fallback Check",
                ["Confirm LACP member ports redistribute cleanly across remaining spine uplinks."],
            ),
            3: (
                "3. Restore Traffic",
                ["Remove maintenance policy and confirm symmetric ECMP counters."],
            ),
        },
    },
    {
        "document_id": "SOP-615",
        "document_name": "SOP-615_ESD_ZeroDowntime_SafetyProtocol.pdf",
        "title": "Data Center ESD Protection, LOTO & Zero-Downtime Safety SOP",
        "category": "sop",
        "pages": {
            1: (
                "1. Mandatory ESD & PPE Rules",
                [
                    (
                        "Attach grounded ESD wrist strap to chassis earth lug before touching "
                        "DIMMs, optics, or RAID cards."
                    )
                ],
            ),
            2: (
                "2. Live PSU Bay Safety",
                ["Never insert fingers or conductive probes into open power supply bay slots."],
            ),
            3: (
                "3. Read-Back Gate Compliance",
                [
                    (
                        "Confirm Rack ID, Part SKU, Quantity, and City Hub verbally prior to "
                        "booking spares."
                    )
                ],
            ),
        },
    },
    {
        "document_id": "SOP-616",
        "document_name": "SOP-616_HYD_PodB_Thermal_Incident_RCA.pdf",
        "title": "RCA Report: Hyderabad Pod-B Chiller Valve & FAN-MOD-R750 Excursion",
        "category": "rca",
        "pages": {
            1: (
                "1. Incident Timeline (HYD Pod-B)",
                ["Rack 4 inlet rose to 30.8C while FAN-MOD-R750 rotor #3 failed simultaneously."],
            ),
            2: (
                "2. Root Cause & Corrective Action",
                ["Replaced FAN-MOD-R750 and recalibrated cold-aisle CRAC damper actuator."],
            ),
            3: (
                "3. Preventive Guardrails",
                ["Added automated alert when chassis fan PWM stays > 80% for 10 minutes."],
            ),
        },
    },
    {
        "document_id": "SOP-617",
        "document_name": "SOP-617_BLR_RowC_DualPSU_Incident_RCA.pdf",
        "title": "RCA Report: Bengaluru Row-C ATS Transfer & PSU-800W-HPE Failure",
        "category": "rca",
        "pages": {
            1: (
                "1. Incident Summary (BLR Row-C)",
                ["Rack 9 experienced PSU Bay 1 rectifier trip during scheduled ATS diesel test."],
            ),
            2: (
                "2. Resolution & Parts Consumed",
                ["Installed PSU-800W-HPE from Bengaluru hub stock and verified PDU-C1/C2 balance."],
            ),
            3: (
                "3. Stock Policy Update",
                ["Raised minimum_stock_level for PSU-800W-HPE in BLR to 3 units."],
            ),
        },
    },
    {
        "document_id": "SOP-618",
        "document_name": "SOP-618_MAA_EdgePOP_GridSurge_RCA.pdf",
        "title": "RCA Report: Chennai Edge POP Grid Transfer & PSU-750W Swap",
        "category": "rca",
        "pages": {
            1: (
                "1. Event Overview (Chennai MAA)",
                [
                    (
                        "Grid voltage sag triggered primary PSU fault and BBU-UPS-48V discharge "
                        "on Rack 12."
                    )
                ],
            ),
            2: (
                "2. Remediation Executed",
                ["Replaced PSU-750W units and restored surge suppression breaker."],
            ),
            3: (
                "3. Follow-Up Action",
                ["Maintain minimum 3x BBU-UPS-48V standby inventory in MAA coastal hub."],
            ),
        },
    },
    {
        "document_id": "SOP-619",
        "document_name": "SOP-619_BOM_CoreSpine_OpticClean_RCA.pdf",
        "title": "RCA Report: Mumbai Core Spine Link Flapping & Fiber Ferrule Contamination",
        "category": "rca",
        "pages": {
            1: (
                "1. Symptom Analysis (Mumbai BOM)",
                ["Arista 7050X3 Rack 5 experienced periodic 100G flap and -16 dBm RX drops."],
            ),
            2: (
                "2. Root Cause & Fix",
                ["Cleaned LC ferrule end-faces and replaced PSU-500W-ARISTA standby unit."],
            ),
            3: (
                "3. Standard Checklist Enforcement",
                ["Mandatory one-click fiber cleaner pass logged on all optical swaps."],
            ),
        },
    },
    {
        "document_id": "SOP-620",
        "document_name": "SOP-620_DEL_StorageFabric_IOM_RCA.pdf",
        "title": "RCA Report: Delhi NCR NetApp Shelf IOM-12G-CTRL Multipath Event",
        "category": "rca",
        "pages": {
            1: (
                "1. Summary (Delhi NCR DEL)",
                ["Rack 8 NetApp AFF A400 logged SAS lane resets on controller path B."],
            ),
            2: (
                "2. Resolution",
                ["Swapped IOM-12G-CTRL with zero client I/O interruption via active path A."],
            ),
            3: (
                "3. Preventive Check",
                ["Audit mini-SAS HD latch locking clicks during quarterly PM."],
            ),
        },
    },
    {
        "document_id": "SOP-621",
        "document_name": "SOP-621_PNQ_AICluster_DIMM_Scrub_RCA.pdf",
        "title": "RCA Report: Pune AI Compute Cluster DDR5 ECC Multi-Bit Alert",
        "category": "rca",
        "pages": {
            1: (
                "1. Detection (Pune PNQ)",
                ["HPE DL380 Gen11 Rack 14 triggered iLO degraded memory warning on channel C1."],
            ),
            2: ("2. Resolution", ["Live-migrated containers and replaced 4x DIMM-64G-DDR5 kits."]),
            3: ("3. Post-Fix Telemetry", ["Full patrol scrub passed cleanly over 24 hours."]),
        },
    },
    {
        "document_id": "SOP-622",
        "document_name": "SOP-622_LiquidCooling_Manifold_Inspection.pdf",
        "title": "Direct-to-Chip Liquid Cooling Manifold & Drip Sensor Inspection SOP",
        "category": "hardware_manual",
        "pages": {
            1: (
                "1. Quick-Disconnect Inspection",
                [
                    (
                        "Inspect orange/blue manifold quick-disconnect couplings for "
                        "crystallization or weeping."
                    )
                ],
            ),
            2: (
                "2. Leak Rope Alarm Response",
                [
                    (
                        "If leak detection rope trips, close manifold isolation valve immediately "
                        "and log ticket."
                    )
                ],
            ),
            3: (
                "3. Coolant Pressure Check",
                ["Verify differential manifold pressure stays within 1.1 - 1.4 bar nominal band."],
            ),
        },
    },
    {
        "document_id": "SOP-623",
        "document_name": "SOP-623_OutOfBand_iLO_iDRAC_Lockout.pdf",
        "title": "Out-of-Band Management (iDRAC / iLO) Hang Recovery & VLAN Check",
        "category": "sop",
        "pages": {
            1: (
                "1. BMC Watchdog Soft Reset",
                [
                    (
                        "Hold chassis UID / ID button for 16 seconds to soft-reset hung iDRAC "
                        "without rebooting OS."
                    )
                ],
            ),
            2: (
                "2. Dedicated Mgmt Port Link Check",
                ["Verify 1GbE RJ45 OOB port link LED on top-of-rack management switch."],
            ),
            3: (
                "3. Certificate & SSH Access",
                ["Restore TACACS+ authentication sync before leaving rack."],
            ),
        },
    },
    {
        "document_id": "SOP-624",
        "document_name": "SOP-624_Fiber_OTDR_Attenuation_SOP.pdf",
        "title": "Fiber Optic Patch Panel Loss Budget & OTDR Testing Standard",
        "category": "network_doc",
        "pages": {
            1: (
                "1. Loss Budget Limits",
                ["Maximum channel attenuation for 25G/100G OM4 SR links is 1.9 dB end-to-end."],
            ),
            2: (
                "2. Inspection Microscope Standard",
                ["Clean and inspect MPO-12 / LC connectors per IEC 61300-3-35 pass criteria."],
            ),
            3: (
                "3. Polarity Check",
                ["Verify Type-B vs Type-A polarity alignment across spine patch cassettes."],
            ),
        },
    },
    {
        "document_id": "SOP-625",
        "document_name": "SOP-625_NTP_PTP_Grandmaster_Sync.pdf",
        "title": "Data Center NTP Stratum-1 & IEEE 1588 PTP Time Synchronization SOP",
        "category": "network_doc",
        "pages": {
            1: (
                "1. Clock Offset Thresholds",
                ["Financial and telemetry clusters require PTP offset under 1 microsecond."],
            ),
            2: (
                "2. GNSS Holdover Diagnostics",
                [
                    (
                        "Inspect rooftop GPS coax lightning arrestor if grandmaster enters "
                        "holdover mode."
                    )
                ],
            ),
            3: (
                "3. Audit Log Timestamp Consistency",
                ["Verify UTC clock lock across all regional compute nodes."],
            ),
        },
    },
    {
        "document_id": "SOP-626",
        "document_name": "SOP-626_Chassis_Backplane_Pin_Inspection.pdf",
        "title": "Server Storage & Power Midplane Connector Pin Inspection Guide",
        "category": "hardware_manual",
        "pages": {
            1: (
                "1. Before Inserting Replacement FRUs",
                [
                    (
                        "Use LED inspection torch to confirm no bent gold fingers inside PSU or "
                        "SAS bay sockets."
                    )
                ],
            ),
            2: (
                "2. Arcing / Soot Indicators",
                [
                    (
                        "If scorch marks appear on busbar tabs, do NOT insert a new PSU-750W; "
                        "escalate chassis swap."
                    )
                ],
            ),
            3: ("3. Photo Evidence", ["Attach fault bay photograph to work order record."]),
        },
    },
    {
        "document_id": "SOP-627",
        "document_name": "SOP-627_GPU_Riser_PCIeGen5_Thermals.pdf",
        "title": "PCIe Gen5 GPU Riser & High-Wattage Retimer Thermal Management",
        "category": "hardware_manual",
        "pages": {
            1: (
                "1. Riser Seating & Airflow Baffles",
                ["Never boot high-wattage GPU nodes with missing plastic air shrouds."],
            ),
            2: (
                "2. Link Width Degradation Triage",
                ["If PCIe drops from x16 Gen5 to x8/Gen3, reseat riser edge connector carefully."],
            ),
            3: (
                "3. Power Capping Safety",
                ["Confirm dual-1400W/800W PSU sharing balance before releasing node to scheduler."],
            ),
        },
    },
    {
        "document_id": "SOP-628",
        "document_name": "SOP-628_FireSuppression_VESDA_Drill.pdf",
        "title": "VESDA Early Smoke Detection & Clean-Agent Suppression Field Protocol",
        "category": "sop",
        "pages": {
            1: (
                "1. Alert vs Pre-Action Escalation",
                [
                    (
                        "Stage-1 VESDA alert triggers immediate aisle inspection for overheated "
                        "PSUs or burning dust."
                    )
                ],
            ),
            2: (
                "2. Manual Abort Switch Rules",
                ["Follow regional hub EHS warden instructions before entering suppression zone."],
            ),
            3: (
                "3. Post-Incident HVAC Purge",
                ["Verify O2 sensor readings normalize prior to technician re-entry."],
            ),
        },
    },
    {
        "document_id": "SOP-629",
        "document_name": "SOP-629_Spares_RMA_Quarantine_Workflow.pdf",
        "title": "Defective FRU ESD Packaging, Quarantine Cage & Vendor RMA SOP",
        "category": "sop",
        "pages": {
            1: (
                "1. Labeling Defective Parts",
                [
                    (
                        "Tag every pulled PSU, SFP28, or DIMM with Work Order ID and fault "
                        "symptom immediately."
                    )
                ],
            ),
            2: (
                "2. Separate Quarantine Bins",
                ["Never return a failed unit into active regional hub good-stock shelves."],
            ),
            3: (
                "3. Inventory Ledger Reconciliation",
                ["Match physical quarantine bin count against reservation ledger weekly."],
            ),
        },
    },
    {
        "document_id": "SOP-630",
        "document_name": "SOP-630_ZeroTouch_PXE_Bootstrap_Guide.pdf",
        "title": "Zero-Touch Provisioning (ZTP) & UEFI PXE Server Rebuild Checklist",
        "category": "network_doc",
        "pages": {
            1: (
                "1. Provisioning VLAN Verification",
                [
                    (
                        "Confirm access port native VLAN matches regional ZTP subnet before "
                        "booting bare-metal."
                    )
                ],
            ),
            2: (
                "2. NIC MAC Address Binding",
                ["Verify primary LOM / SFP28 MAC matches asset registry serial tag."],
            ),
            3: (
                "3. Post-Install Security Hardening",
                ["Ensure SSH keys and telemetry agents check in cleanly."],
            ),
        },
    },
    {
        "document_id": "SOP-631",
        "document_name": "SOP-631_ShiftHandover_Audit_Checklist.pdf",
        "title": "Data Center Shift Handover & Immutable Audit Reconciliation SOP",
        "category": "sop",
        "pages": {
            1: (
                "1. Open Work Order Review",
                [
                    (
                        "Outgoing shift verifies all in_progress work orders have updated status "
                        "and spare reservations."
                    )
                ],
            ),
            2: (
                "2. Low-Stock Escalation",
                ["Flag any regional hub SKU below minimum_stock_level to supply-chain lead."],
            ),
            3: (
                "3. Audit Hash Integrity Check",
                ["Confirm zero unconfirmed stale pending actions remain in queue."],
            ),
        },
    },
    {
        "document_id": "SOP-632",
        "document_name": "SOP-632_Vernacular_FieldVoice_Glossary.pdf",
        "title": "Multi-City Vernacular Voice Symptom Glossary (Hinglish, Nepali, Telugu)",
        "category": "sop",
        "pages": {
            1: (
                "1. Hinglish & Hindi Technical Terms",
                [
                    (
                        "Peeli batti / amber blink -> Primary PSU fault (SOP-402); Pankha / garam "
                        "-> Fan cooling fault (SOP-318)."
                    )
                ],
            ),
            2: (
                "2. Nepali Technical Terms",
                [
                    (
                        "Pahelo batti baliraheko chha -> Amber LED blinking; Bijuli / power "
                        "bigriyeko -> PSU fault; Tato -> Thermal excursion."
                    )
                ],
            ),
            3: (
                "3. Telugu-English Technical Terms",
                [
                    (
                        "Velugutundi / link flap avutundi -> Blinking LED or flapping SFP28 "
                        "transceiver (SOP-511)."
                    )
                ],
            ),
        },
    },
]

_HARDWARE_TOPICS: tuple[tuple[str, str, str, str], ...] = (
    (
        "PowerEdgeR750_SystemBoard",
        "Dell PowerEdge R750 System Board & VRM Service Manual",
        "PSU-750W",
        "Dell PowerEdge R750",
    ),
    (
        "PowerEdgeR750_PSUBayLatches",
        "Dell PowerEdge R750 PSU Bay Cage & Busbar Guide",
        "PSU-750W",
        "Dell PowerEdge R750",
    ),
    (
        "HPE_DL380_FlexSlot_Backplane",
        "HPE DL380 Gen11 Flex Slot Power Backplane Manual",
        "PSU-800W-HPE",
        "HPE ProLiant DL380 Gen11",
    ),
    (
        "HPE_DL380_ProcessorThermal",
        "HPE DL380 Gen11 Dual-Socket Heatsink & TIM Guide",
        "FAN-MOD-DL380",
        "HPE ProLiant DL380 Gen11",
    ),
    (
        "NetApp_A400_ChassisService",
        "NetApp AFF A400 Dual-Controller Chassis Service Guide",
        "IOM-12G-CTRL",
        "NetApp AFF A400",
    ),
    (
        "NetApp_DS224C_DriveShelf",
        "NetApp DS224C NVMe/SAS Shelf Midplane Hardware Manual",
        "IOM-12G-CTRL",
        "NetApp AFF A400",
    ),
    (
        "Arista_7050X3_FanTray",
        "Arista 7050X3 Switch Fan Module & Airflow Manual",
        "PSU-500W-ARISTA",
        "Arista 7050X3-48YC12",
    ),
    (
        "Cisco_C9300_PowerStack",
        "Cisco Catalyst 9300 PowerStack & FRU Chassis Manual",
        "PWR-C1-715WAC",
        "Cisco Catalyst 9300-48P",
    ),
    (
        "OCP3_NIC_Mezzanine_Install",
        "OCP 3.0 Dual-Port 25GbE Mezzanine Pull-Tab Manual",
        "NIC-25G-DUAL",
        "Dell PowerEdge R750",
    ),
    (
        "NVMe_U3_Backplane_Routing",
        "PCIe Gen4/Gen5 U.3 Tri-Mode Backplane Cabling Guide",
        "NVME-1920G-U3",
        "Dell PowerEdge R750",
    ),
    (
        "DDR5_RDIMM_Population_Rules",
        "24-Slot DDR5-4800 RDIMM Channel Population Matrix",
        "DIMM-64G-DDR5",
        "HPE ProLiant DL380 Gen11",
    ),
    (
        "PERC_H755_Supercap_Bracket",
        "Dell PERC H755 Adapter & Supercapacitor Mounting Guide",
        "RAID-PERC-H755",
        "Dell PowerEdge R750",
    ),
    (
        "PSU_1200W_Platinum_Specs",
        "1200W Platinum High-Line 240V PSU Hardware Manual",
        "PSU-1200W-PLAT",
        "Dell PowerEdge R750",
    ),
    (
        "Rack_48V_BBU_CellReplace",
        "Inline 48V BBU Lithium-Iron Cell Cartridge Manual",
        "BBU-UPS-48V",
        "Dell PowerEdge R750",
    ),
    (
        "CMOS_RTC_Battery_Service",
        "Server System Board CR2032 RTC Battery Service Guide",
        "PSU-750W",
        "Dell PowerEdge R750",
    ),
    (
        "TPM20_Module_Provisioning",
        "Hardware TPM 2.0 Security Cryptographic Module Manual",
        "PSU-800W-HPE",
        "HPE ProLiant DL380 Gen11",
    ),
    (
        "Chassis_SlideRail_Torque",
        "42U Data Center ReadyRails II Rack Mounting Manual",
        "FAN-MOD-R750",
        "Dell PowerEdge R750",
    ),
    (
        "CableMgmt_Arm_Clearance",
        "Rear Cable Management Arm & Bend Radius Manual",
        "DAC-25G-3M",
        "Dell PowerEdge R750",
    ),
    (
        "BOSS_N1_BootController",
        "M.2 NVMe Dual-Mirror Boot Optimized Storage Guide",
        "NVME-1920G-U3",
        "Dell PowerEdge R750",
    ),
    (
        "HPE_NS204i_OSBoot_Card",
        "HPE NS204i-u Gen11 Hot-Plug OS Boot Device Manual",
        "PSU-800W-HPE",
        "HPE ProLiant DL380 Gen11",
    ),
    (
        "Delta_FanRotor_Acoustic",
        "Dual-Rotor 60mm PWM Fan Assembly Calibration Manual",
        "FAN-MOD-R750",
        "Dell PowerEdge R750",
    ),
    (
        "PDU_3Phase_MeterBoard",
        "Smart Rack PDU OLED Metering & Current Transformer",
        "PSU-1200W-PLAT",
        "Rack PDU 32A",
    ),
    (
        "ATS_DualFeed_RelayModule",
        "Automatic Transfer Switch Relay & Contactor Manual",
        "BBU-UPS-48V",
        "Rack ATS 230V",
    ),
    (
        "KVM_IP_ConsoleAdapter",
        "Crash-Cart USB-C & VGA/DisplayPort KVM Interface Manual",
        "NIC-25G-DUAL",
        "Dell PowerEdge R750",
    ),
    (
        "Thermal_TIM_PhaseChange",
        "CPU/GPU Phase-Change Thermal Interface Pad Guide",
        "FAN-MOD-DL380",
        "HPE ProLiant DL380 Gen11",
    ),
    (
        "Liquid_QD_DriplessCoupling",
        "Direct-Liquid-Cooling Dripless Quick-Disconnect Guide",
        "FAN-MOD-DL380",
        "HPE ProLiant DL380 Gen11",
    ),
    (
        "PCIe_Gen5_RiserLock_FRU",
        "PCIe x16 Gen5 Butterfly Riser Latch Maintenance Guide",
        "RAID-PERC-H755",
        "Dell PowerEdge R750",
    ),
    (
        "LED_FrontBezel_Diagnostics",
        "Front LCD Bezel & Quick-Sync Amber LED Hardware Key",
        "PSU-750W",
        "Dell PowerEdge R750",
    ),
    (
        "Intrusion_Switch_MicroSensor",
        "Top-Cover Chassis Intrusion Switch Calibration Manual",
        "PSU-800W-HPE",
        "HPE ProLiant DL380 Gen11",
    ),
    (
        "Grounding_Bonding_Busbar",
        "Rack Copper Bonding Strap & ESD Earth Lug Manual",
        "PSU-1200W-PLAT",
        "42U Enterprise Rack",
    ),
)

_NETWORK_TOPICS: tuple[tuple[str, str, str], ...] = (
    (
        "EVPN_VXLAN_SpineLeaf_Arch",
        "BGP EVPN VXLAN Spine-Leaf Fabric Design Reference",
        "OPTIC-100G-QSFP28",
    ),
    (
        "LACP_8023ad_HostBonding",
        "Server Dual-Homed LACP 802.3ad Active Bonding Guide",
        "NIC-25G-DUAL",
    ),
    (
        "SFP28_25G_SR_DOM_Thresholds",
        "25GbE SFP28 Optical DOM Power & Bias Thresholds",
        "SFP28-25G-SR",
    ),
    (
        "QSFP28_100G_CWDM4_Diagnostics",
        "100GbE QSFP28 CWDM4 Pre-FEC BER Troubleshooting",
        "OPTIC-100G-QSFP28",
    ),
    (
        "Twinax_DAC_SignalIntegrity",
        "25G Passive Copper Twinax DAC Insertion Loss Guide",
        "DAC-25G-3M",
    ),
    (
        "Cisco_C9300_IOSXE_Upgrade",
        "Catalyst 9300-48P ISSU & IOS-XE Image Verification",
        "PWR-C1-715WAC",
    ),
    (
        "Arista_EOS_ZTP_Provisioning",
        "Arista 7050X3 EOS Zero-Touch Provisioning Guide",
        "PSU-500W-ARISTA",
    ),
    (
        "RoCEv2_PFC_ECN_Tuning",
        "Lossless RoCEv2 PFC Watchdog & ECN Marking Tuning",
        "OPTIC-100G-QSFP28",
    ),
    (
        "LLDP_DCBX_HostDiscovery",
        "LLDP Port Description & Switch-to-Rack Cable Audit",
        "SFP28-25G-SR",
    ),
    (
        "Management_VRF_OOB_Design",
        "Out-of-Band Dedicated Management VRF Segmentation",
        "NIC-25G-DUAL",
    ),
    (
        "BFD_Subsecond_Failover",
        "Bidirectional Forwarding Detection 50ms Timer Profile",
        "OPTIC-100G-QSFP28",
    ),
    ("MLAG_vPC_PeerLink_Check", "Arista MLAG Peer-Link Split-Brain Prevention Doc", "DAC-25G-3M"),
    (
        "TACACS_AAA_RBAC_Policy",
        "Network Switch TACACS+ Role-Based Access Standards",
        "PWR-C1-715WAC",
    ),
    ("SNMPv3_gNMI_Telemetry", "Streaming gNMI & SNMPv3 Trap Collector Integration", "NIC-25G-DUAL"),
    (
        "Jumbo_MTU9216_Validation",
        "End-to-End 9216-Byte Jumbo Frame Path Verification",
        "SFP28-25G-SR",
    ),
    (
        "Anycast_DNS_BGP_Routing",
        "Regional Hub Anycast Recursive DNS BGP Health Checks",
        "OPTIC-100G-QSFP28",
    ),
    ("DHCP_Relay_Option82", "Rack Provisioning VLAN DHCP Relay & Option-82 Guide", "PWR-C1-715WAC"),
    (
        "Fiber_Polarity_TypeB_Guide",
        "MPO-12 Parallel Singlemode/OM4 Polarity Standard",
        "OPTIC-100G-QSFP28",
    ),
    (
        "MACsec_256GCM_Encryption",
        "Hardware Wire-Speed 256-bit MACsec Spine Link Guide",
        "SFP28-25G-SR",
    ),
    ("StormControl_Broadcast", "Access Port Broadcast & Multicast Storm-Control Doc", "DAC-25G-3M"),
    (
        "Syslog_Central_Archive",
        "TLS-Encrypted Syslog Forwarding to Audit SIEM Doc",
        "PSU-500W-ARISTA",
    ),
    (
        "IPv6_DualStack_RackSubnet",
        "IPv6 /64 Per-Rack Subnetting & SLAAC/DHCPv6 Plan",
        "NIC-25G-DUAL",
    ),
    (
        "PTP_BoundaryClock_Profile",
        "IEEE 1588v2 G.8275.1 Telecom Boundary Clock Guide",
        "SFP28-25G-SR",
    ),
    (
        "NetApp_LIF_Failover_Groups",
        "NetApp AFF Storage LIF Broadcast Domain & Failover",
        "IOM-12G-CTRL",
    ),
    (
        "iDRAC_iLO_VLAN_Firewall",
        "BMC Out-of-Band VLAN ACLs & Redfish API Hardening",
        "NIC-25G-DUAL",
    ),
    (
        "PXE_UEFI_HTTPBoot_Server",
        "UEFI HTTP Boot Provisioning Over HTTPS Documentation",
        "NIC-25G-DUAL",
    ),
    (
        "LinkFlap_Dampening_SOP",
        "Carrier-Delay & Interface Error-Disable Recovery Doc",
        "SFP28-25G-SR",
    ),
    (
        "Optical_Attenuator_LC",
        "Fixed 3dB/5dB LC Optical Pad Selection Reference",
        "OPTIC-100G-QSFP28",
    ),
    (
        "BGP_Graceful_Restart",
        "Control-Plane Upgrade BGP Graceful Restart Settings",
        "PSU-500W-ARISTA",
    ),
    (
        "Rack_TOR_PortMap_Standard",
        "Standard 48-Port Top-of-Rack Server Port Allocation",
        "DAC-25G-3M",
    ),
)

_RCA_TOPICS: tuple[tuple[str, str, str, str, str], ...] = (
    ("HYD", "Hyderabad", "Rack 4", "PSU-750W", "DC Bus Under-Voltage During ATS Transfer"),
    ("HYD", "Hyderabad", "Rack 6", "PSU-750W", "Primary PSU Bay 1 Capacitor Degradation"),
    ("HYD", "Hyderabad", "Rack 2", "SFP28-25G-SR", "Port 49 Laser Bias Drift Link Flap"),
    ("HYD", "Hyderabad", "Rack 2", "PWR-C1-715WAC", "Catalyst 9300 Bay B Thermal Latch Wear"),
    ("HYD", "Hyderabad", "Rack 4", "FAN-MOD-R750", "Rotor #3 Bearing Seizure Thermal Alert"),
    ("BLR", "Bengaluru", "Rack 9", "PSU-800W-HPE", "Flex Slot Rail Ripple Under Peak Load"),
    ("BLR", "Bengaluru", "Rack 9", "NVME-1920G-U3", "U.3 Namespace Predictive Wear Alert"),
    ("BLR", "Bengaluru", "Rack 9", "DIMM-64G-DDR5", "Single-Rank ECC Correctable Burst"),
    ("BLR", "Bengaluru", "Rack 9", "PSU-800W-HPE", "PDU-C1 Branch Harmonics Surge"),
    ("MAA", "Chennai", "Rack 12", "PSU-750W", "Coastal Humidity Rectifier Corrosion Event"),
    ("MAA", "Chennai", "Rack 12", "OPTIC-100G-QSFP28", "Leaf Uplink High FEC Uncorrectable Rate"),
    ("MAA", "Chennai", "Rack 12", "BBU-UPS-48V", "Edge POP Battery Cell Imbalance Alert"),
    ("MAA", "Chennai", "Rack 12", "OPTIC-100G-QSFP28", "MPO Patch Connector Dust Attenuation"),
    ("BOM", "Mumbai", "Rack 5", "PSU-500W-ARISTA", "Arista Bay 2 Intake Fan Stalled Event"),
    ("BOM", "Mumbai", "Rack 5", "DAC-25G-3M", "Bent Twinax Assembly PCS Error Storm"),
    ("BOM", "Mumbai", "Rack 5", "OPTIC-100G-QSFP28", "Airoli Core Spine RX Low Optical Power"),
    ("BOM", "Mumbai", "Rack 5", "PSU-500W-ARISTA", "Dual-Feed Phase Imbalance Shutdown"),
    ("DEL", "Delhi NCR", "Rack 8", "IOM-12G-CTRL", "NetApp Shelf Path-B SAS PHY Resets"),
    ("DEL", "Delhi NCR", "Rack 8", "RAID-PERC-H755", "CacheVault Supercap Voltage Drop"),
    ("DEL", "Delhi NCR", "Rack 8", "IOM-12G-CTRL", "Mini-SAS HD Latch Vibration Loosening"),
    ("DEL", "Delhi NCR", "Rack 8", "RAID-PERC-H755", "Write-Back Cache Forced Write-Through"),
    ("PNQ", "Pune", "Rack 14", "DIMM-64G-DDR5", "Channel B2 Scrub Threshold Exceeded"),
    ("PNQ", "Pune", "Rack 14", "FAN-MOD-DL380", "Compute Pod Thermal Fan Ramp to 100%"),
    ("PNQ", "Pune", "Rack 14", "PSU-800W-HPE", "Hinjewadi Grid Brownout Holdover Event"),
    ("PNQ", "Pune", "Rack 14", "DIMM-64G-DDR5", "BIOS POST Memory Training Timeout"),
    ("CCU", "Kolkata", "Rack 16", "PSU-1200W-PLAT", "Salt Lake Hub Monsoon Surge Rail Drop"),
    ("CCU", "Kolkata", "Rack 16", "NIC-25G-DUAL", "OCP 3.0 Port-2 Optical Carrier Loss"),
    ("CCU", "Kolkata", "Rack 16", "PSU-1200W-PLAT", "PDU-A Harmonic Trip During Chillers"),
    ("CCU", "Kolkata", "Rack 16", "NIC-25G-DUAL", "LACP Active Member Link Flap Incident"),
    ("CCU", "Kolkata", "Rack 16", "PSU-750W", "Dual-Bay Thermal Sensor Drift Triage"),
)


def _generate_category_specs() -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    for idx, (slug, title, sku, model) in enumerate(_HARDWARE_TOPICS, start=101):
        doc_id = f"HWM-{idx}"
        specs.append(
            {
                "document_id": doc_id,
                "document_name": f"{doc_id}_{slug}.pdf",
                "title": title,
                "category": "hardware_manual",
                "pages": {
                    1: (
                        "1. Hardware Scope & Safety",
                        [
                            f"Applies to {model} hardware utilizing spare part {sku}.",
                            "Verify ESD grounding wrist strap and dual-feed PDU status.",
                        ],
                    ),
                    2: (
                        "2. FRU Inspection & Replacement",
                        [
                            f"Inspect bay contacts before seating replacement {sku}.",
                            "Check thermal clearances and torque retention latches evenly.",
                        ],
                    ),
                    3: (
                        "3. Hardware POST & Health Check",
                        [
                            f"Confirm BMC telemetry returns OK and spare {sku} reads Healthy.",
                        ],
                    ),
                },
            }
        )
    for idx, (slug, title, sku) in enumerate(_NETWORK_TOPICS, start=201):
        doc_id = f"NET-{idx}"
        specs.append(
            {
                "document_id": doc_id,
                "document_name": f"{doc_id}_{slug}.pdf",
                "title": title,
                "category": "network_doc",
                "pages": {
                    1: (
                        "1. Topology & Interface Standard",
                        [
                            f"Reference network architecture standard for {sku} links.",
                            "Validate transceiver DOM levels, CRC counters, and BGP state.",
                        ],
                    ),
                    2: (
                        "2. Diagnostics & CLI Verification",
                        [
                            "Run interface error counter checks across top-of-rack uplinks.",
                            f"Verify hardware compatibility before deploying spare {sku}.",
                        ],
                    ),
                    3: (
                        "3. Post-Change Traffic Validation",
                        [
                            "Confirm LACP/BGP reconvergence and zero packet loss over 5 mins.",
                        ],
                    ),
                },
            }
        )
    for idx, (hub, city, rack, sku, summary) in enumerate(_RCA_TOPICS, start=301):
        doc_id = f"RCA-{idx}"
        specs.append(
            {
                "document_id": doc_id,
                "document_name": f"{doc_id}_{hub}_{sku.replace('-', '')}_Postmortem.pdf",
                "title": f"RCA {doc_id}: {city} ({hub}) {rack} — {summary}",
                "category": "rca",
                "pages": {
                    1: (
                        f"1. Incident Timeline ({city} {hub} · {rack})",
                        [
                            f"Telemetry alert on {rack} in {city} ({hub}): {summary}.",
                            f"Field engineer diagnosed {sku} fault with grounded citations.",
                        ],
                    ),
                    2: (
                        "2. Root Cause & Remediation",
                        [
                            f"Root Cause: {summary} affecting {sku} on {rack}.",
                            f"Resolution: Reserved and installed {sku} from {city} hub.",
                        ],
                    ),
                    3: (
                        "3. Preventive Actions & Audit",
                        [
                            f"Updated safety-stock thresholds for {sku} in {city} ({hub}).",
                        ],
                    ),
                },
            }
        )
    return specs


ALL_EXTENDED_DOCUMENT_SPECS: list[dict[str, Any]] = [
    *EXTENDED_DOCUMENT_SPECS,
    *_generate_category_specs(),
    *ENTERPRISE_EIGHT_CATEGORY_SPECS,
]


async def seed_extended_knowledge_corpus(repo: FieldPulseRepository, settings: Settings) -> int:
    """Create and index extended SOP, Hardware Manual, Network Doc, and RCA PDFs."""
    sop_dir = settings.resolve_path(settings.sample_data_dir) / "sop_documents"
    sop_dir.mkdir(parents=True, exist_ok=True)
    added = 0
    for spec in ALL_EXTENDED_DOCUMENT_SPECS:
        existing = await repo.get_knowledge_document(spec["document_id"])
        pdf_path = Path(sop_dir) / spec["document_name"]
        if existing and pdf_path.exists():
            continue
        if not pdf_path.exists():
            _build_pdf(pdf_path, spec["document_id"], spec["title"], spec["pages"])
        total_pages, chunks = _extract_pdf_chunks(
            pdf_path, spec["document_id"], spec["document_name"]
        )
        doc_record = {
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
        }
        await repo.upsert_knowledge_document(doc_record, chunks)
        added += 1
    return added
