"""Extended 32-document enterprise PDF corpus for multi-city Knowledge Base seeding."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.repositories.interfaces import FieldPulseRepository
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


async def seed_extended_knowledge_corpus(repo: FieldPulseRepository, settings: Settings) -> int:
    """Create and index 32 additional enterprise SOP/Manual/Network/RCA PDFs."""
    sop_dir = settings.resolve_path(settings.sample_data_dir) / "sop_documents"
    sop_dir.mkdir(parents=True, exist_ok=True)
    added = 0
    for spec in EXTENDED_DOCUMENT_SPECS:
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
