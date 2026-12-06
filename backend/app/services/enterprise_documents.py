"""Enterprise 8-category document corpus covering manuals, incidents, checklists, safety,
catalogues, warranties, network diagrams, and troubleshooting FAQs."""

from typing import Any

ENTERPRISE_EIGHT_CATEGORY_SPECS: list[dict[str, Any]] = [
    # 1. Technical Manuals
    {
        "document_id": "TECHM-401",
        "document_name": "TECHM-401_Dell_PowerEdge_R740_Technical_Manual.pdf",
        "title": "Dell PowerEdge R740 Server Technical Manual & FRU Specifications",
        "category": "technical_manual",
        "pages": {
            1: (
                "1. System Architecture & Power Subsystem",
                [
                    "Chassis supports dual redundant hot-plug 750W/1100W Platinum AC PSUs.",
                    "Reference parts: PSU-750W, FAN-MOD-R750, DIMM-64G-DDR5, PERC H755.",
                    "Amber PSU LED blinking at 1 Hz indicates input voltage drop or rail fault.",
                ],
            ),
            2: (
                "2. Thermal Zones, Storage & PCIe Expansion",
                [
                    "Six hot-swap cooling fan rotors maintain 18C to 27C inlet airflow envelope.",
                    "Front NVMe U.3 bays support hot-plug NVME-1920G-U3 enterprise drives.",
                ],
            ),
        },
    },
    {
        "document_id": "TECHM-402",
        "document_name": "TECHM-402_HPE_DL380_Gen11_Technical_Manual.pdf",
        "title": "HPE ProLiant DL380 Gen11 Hardware Reference & Flex Slot Manual",
        "category": "technical_manual",
        "pages": {
            1: (
                "1. Flex Slot Power & iLO 6 Management",
                [
                    "Supports dual PSU-800W-HPE Platinum hot-plug Flex Slot power modules.",
                    "iLO 6 telemetry exposes PSU wattage, fan tachometer RPM, and amber alerts.",
                ],
            ),
            2: (
                "2. Compute, Memory & OCP NIC Slots",
                [
                    "Dual PCIe Gen5 risers and OCP 3.0 NIC mezzanine bay for 25G/100G uplinks.",
                    "Compatible spares: PSU-800W-HPE, FAN-MOD-DL380, SFP28-25G-SR.",
                ],
            ),
        },
    },
    {
        "document_id": "TECHM-403",
        "document_name": "TECHM-403_NetApp_A400_Storage_Technical_Manual.pdf",
        "title": "NetApp AFF A400 Dual-Controller Storage Technical Manual",
        "category": "technical_manual",
        "pages": {
            1: (
                "1. HA Controller Pair & NVRAM Caching",
                [
                    "Dual active-active storage controllers interconnected via HA cluster LIFs.",
                    "Compatible shelf IO modules: IOM-12G-CTRL and NVME-3840G-U3 SSDs.",
                ],
            ),
            2: (
                "2. Failover & Non-Disruptive Serviceability",
                [
                    "Verify storage failover status Connected before pulling IOM or NVMe FRU.",
                ],
            ),
        },
    },
    {
        "document_id": "TECHM-404",
        "document_name": "TECHM-404_Arista_7050X3_Switch_Technical_Manual.pdf",
        "title": "Arista 7050X3-48YC12 Spine/Leaf Switch Technical Manual",
        "category": "technical_manual",
        "pages": {
            1: (
                "1. Switching Silicon & Port Density",
                [
                    "48x 25G SFP28 host ports and 12x 100G QSFP28 spine uplink ports.",
                    "Supports hot-swap PSU-500W-ARISTA modules and four N+1 fan trays.",
                ],
            ),
            2: (
                "2. Optical Transceiver & DOM Thresholds",
                [
                    "SFP28-25G-SR nominal Rx optical power: -10 dBm to +2.4 dBm.",
                ],
            ),
        },
    },
    # 2. Incident Reports
    {
        "document_id": "INCR-401",
        "document_name": "INCR-401_INC7712_Rack6_PSU_Failure_Report.pdf",
        "title": "INC-7712 — Rack 6 Power Supply Failure and Resolution",
        "category": "incident_report",
        "pages": {
            1: (
                "1. Executive Incident Summary (INC-7712 · HYD Rack 6)",
                [
                    "Severity P1 event on Dell PowerEdge R750 (AST-RACK-06) in Hyderabad (HYD).",
                    "Symptom: Amber light blinking 1 Hz on PSU Bay 1, redundancy lost alert.",
                    "Root Cause: Internal DC-DC rectifier capacitor degradation inside PSU-750W.",
                ],
            ),
            2: (
                "2. Resolution & Corrective Actions",
                [
                    "Verified dual-feed PDU-A/PDU-B load margin, reserved 1x PSU-750W (WO-9842).",
                    "Hot-swapped failed unit per SOP-402 Page 14; redundancy restored in 14 mins.",
                ],
            ),
        },
    },
    {
        "document_id": "INCR-402",
        "document_name": "INCR-402_INC7640_Rack4_Fan_Thermal_Incident.pdf",
        "title": "INC-7640 — Rack 4 Chassis Fan Tachometer & Thermal Incident",
        "category": "incident_report",
        "pages": {
            1: (
                "1. Thermal Excursion Summary (HYD Rack 4)",
                [
                    (
                        "Chassis inlet temp spiked to 31C; Fan Bay 3 tachometer dropped < 1500 RPM."
                    ),
                    "Resolved by replacing seized FAN-MOD-R750 assembly per SOP-318 Page 6.",
                ],
            ),
            2: (
                "2. Preventive Controls",
                ["Added automated tachometer drift threshold alert and buffer stock in HYD."],
            ),
        },
    },
    {
        "document_id": "INCR-403",
        "document_name": "INCR-403_MAA_Rack12_Optical_CRC_Incident.pdf",
        "title": "INC-7804 — Chennai (MAA) Rack 12 Uplink CRC & Link Flap Report",
        "category": "incident_report",
        "pages": {
            1: (
                "1. Optical Interface Flap Postmortem",
                [
                    "25G uplink flapped 19 times/min with RX optical power dropping to -16.8 dBm.",
                    "Cleaned LC/UPC ferrule and swapped contaminated SFP28-25G-SR transceiver.",
                ],
            ),
            2: (
                "2. Verification Outcome",
                ["Zero CRC errors over 60 minutes; BGP EVPN peer converged sub-second."],
            ),
        },
    },
    {
        "document_id": "INCR-404",
        "document_name": "INCR-404_CCU_Rack16_Brownout_PSU_Recovery.pdf",
        "title": "INC-7850 — Kolkata (CCU) Rack 16 PSU-1200W Input Surge Recovery",
        "category": "incident_report",
        "pages": {
            1: (
                "1. Kolkata Hub Power Surge Analysis",
                [
                    (
                        "Utility sag tripped surge stage in PSU-1200W-PLAT Bay 1 (AST-RACK-16)."
                    ),
                    "STS static transfer maintained feed B while PSU-1200W-PLAT was replaced.",
                ],
            ),
            2: (
                "2. Audit & Follow-up",
                ["Verified PDU feed B headroom and restocked CCU spare PSU buffer to 4 units."],
            ),
        },
    },
    # 3. Maintenance Checklists
    {
        "document_id": "MCHK-401",
        "document_name": "MCHK-401_Monthly_Server_Rack_Inspection_Checklist.pdf",
        "title": "Monthly Server Rack Inspection Checklist (compute, power & cooling)",
        "category": "maintenance_checklist",
        "pages": {
            1: (
                "1. Physical, LED & Power Redundancy Checks",
                [
                    "Inspect front bezels and rear PSU LEDs: confirm solid green, no amber blink.",
                    "Verify dual A+B PDU feeds report balanced amperage below 70% breaker rating.",
                    "Confirm rack seals, cold-aisle blanking panels, and ground torque.",
                ],
            ),
            2: (
                "2. Firmware, Logs & Spare Buffer Audit",
                [
                    "Review iDRAC/iLO System Event Log for ECC memory or fan RPM warnings.",
                    "Sign off shift audit checklist and verify local hub spare minimum thresholds.",
                ],
            ),
        },
    },
    {
        "document_id": "MCHK-402",
        "document_name": "MCHK-402_UPS_48V_BBU_Quarterly_Checklist.pdf",
        "title": "Quarterly Inline 48V BBU & Rack UPS Preventive Maintenance Checklist",
        "category": "maintenance_checklist",
        "pages": {
            1: (
                "1. Battery Health & Thermal Capacitance",
                [
                    "Measure individual battery bank float voltage and internal impedance.",
                    "Inspect ATS transfer relay contacts and UPS fan intake dust filters.",
                ],
            ),
            2: (
                "2. Bypass & Load Bank Verification",
                ["Verify static bypass alarm signaling cleanly to DCIM telemetry."],
            ),
        },
    },
    {
        "document_id": "MCHK-403",
        "document_name": "MCHK-403_Fiber_Optic_Cleanliness_Inspection.pdf",
        "title": "Fiber Optic Patch & Top-of-Rack DOM Audit Checklist",
        "category": "maintenance_checklist",
        "pages": {
            1: (
                "1. Connector & Transceiver Inspection",
                [
                    "Audit Rx/Tx optical power across SFP28-25G-SR and QSFP28-100G-LR4 ports.",
                    "Clean contaminated LC end-faces with one-click cleaner prior to reseating.",
                ],
            ),
            2: (
                "2. Cable Bend-Radius & Labeling",
                ["Verify minimum 30mm bend radius and color-coded A/B trunk labels."],
            ),
        },
    },
    {
        "document_id": "MCHK-404",
        "document_name": "MCHK-404_Storage_NVMe_Health_Checklist.pdf",
        "title": "NVMe Storage Shelf & RAID Supercap Quarterly Checklist",
        "category": "maintenance_checklist",
        "pages": {
            1: (
                "1. Drive Wear-Level & Cache Vault Audit",
                [
                    "Verify all NVME-1920G-U3 and NVME-3840G-U3 drives report < 80% wear used.",
                    "Confirm PERC H755 supercapacitor learns cycle completed with Green status.",
                ],
            ),
            2: (
                "2. Spare Drive Staging",
                ["Validate hot-spare drive readiness across HYD, BOM, DEL, and CCU hubs."],
            ),
        },
    },
    # 4. Safety Guidelines
    {
        "document_id": "SAFE-401",
        "document_name": "SAFE-401_Electrical_Isolation_Lockout_Tagout_LOTO.pdf",
        "title": "Electrical Isolation and Lockout/Tagout (LOTO) Procedure",
        "category": "safety_guideline",
        "pages": {
            1: (
                "1. Zero-Energy Verification & PPE Requirements",
                [
                    "MANDATORY: De-energize upstream rack whip breaker before PDU swap.",
                    "Apply numbered red LOTO padlock and signed danger tag on panel door.",
                    "Verify zero AC/DC potential (< 5V) using CAT-III calibrated multimeter.",
                ],
            ),
            2: (
                "2. Dual-Feed Server Hot-Swap Safety",
                [
                    "For live PSU hot-swap (PSU-750W / PSU-800W-HPE), confirm Feed B carries load.",
                    "Wear insulated Class-00 gloves when working inside 48V BBU compartments.",
                ],
            ),
        },
    },
    {
        "document_id": "SAFE-402",
        "document_name": "SAFE-402_ESD_Grounding_FRU_Handling_Protocol.pdf",
        "title": "Electrostatic Discharge (ESD) & Live FRU Handling Safety Protocol",
        "category": "safety_guideline",
        "pages": {
            1: (
                "1. Grounded Wrist-Strap & Mat Compliance",
                [
                    (
                        "Test ESD wrist strap (1 MOhm resistor) at rack ground jack before opening."
                    ),
                    "Keep DDR5 RDIMMs, OCP NICs, and NVMe SSDs inside static-shielding bags.",
                ],
            ),
            2: (
                "2. Air-Blanking & Backplane Safety",
                ["Replace removed chassis covers within 3 minutes to prevent CPU over-temp."],
            ),
        },
    },
    {
        "document_id": "SAFE-403",
        "document_name": "SAFE-403_Laser_Class1_Optical_Eye_Safety.pdf",
        "title": "Fiber Optic Class-1/1M Laser Eye Safety & Contamination Guide",
        "category": "safety_guideline",
        "pages": {
            1: (
                "1. Optical Radiation Hazards",
                [
                    "NEVER look directly into unconnected LC fiber ports or active QSFP28 optics.",
                    (
                        "Always verify port shutdown (admin-down) before microscopic inspection."
                    ),
                ],
            ),
            2: (
                "2. Glass Shard Disposal",
                ["Dispose cleaved fiber scraps inside locked sharps container immediately."],
            ),
        },
    },
    {
        "document_id": "SAFE-404",
        "document_name": "SAFE-404_Rack_TwoPerson_Lift_Thermal_Safety.pdf",
        "title": "Heavy Chassis Two-Person Lift & High-Temperature Exhaust Safety",
        "category": "safety_guideline",
        "pages": {
            1: (
                "1. Mechanical Lift Thresholds",
                [
                    "Servers > 18 kg require hydraulic server lift or certified two-person team.",
                    "Verify anti-tip stabilizer legs extended before sliding 2U/4U rails out.",
                ],
            ),
            2: (
                "2. Hot-Aisle Heat Exposure",
                ["Allow failed PSU exhaust grids 5 minutes cool-down or wear thermal gloves."],
            ),
        },
    },
    # 5. Inventory Catalogues
    {
        "document_id": "INVC-401",
        "document_name": "INVC-401_PSU750W_Compatibility_Spare_Catalogue.pdf",
        "title": "PSU-750W Compatibility and Replacement Parts Catalogue",
        "category": "inventory_catalogue",
        "pages": {
            1: (
                "1. Power Supply SKU Cross-Reference",
                [
                    "PSU-750W: 750W Platinum Hot-Plug PSU — fits Dell PowerEdge R750, R740, R650.",
                    "PSU-800W-HPE: 800W Flex Slot PSU — fits HPE ProLiant DL380 Gen11 / DL360.",
                    "PSU-1200W-PLAT: 1200W High-Output PSU — fits GPU-enabled R750xa nodes.",
                ],
            ),
            2: (
                "2. Regional Hub Stocking Policy",
                [
                    "Minimum safety threshold: HYD (2 units), MAA (2 units), CCU (2 units).",
                    (
                        "Field technicians must raise reservation request via FieldPulse."
                    ),
                ],
            ),
        },
    },
    {
        "document_id": "INVC-402",
        "document_name": "INVC-402_Optics_And_DAC_Transceiver_Catalogue.pdf",
        "title": "Enterprise Optical Transceivers & Twinax DAC Parts Catalogue",
        "category": "inventory_catalogue",
        "pages": {
            1: (
                "1. 25G & 100G Optical SKU Matrix",
                [
                    "SFP28-25G-SR: 850nm MMF 100m, Arista 7050X3 & Cisco C9300 uplink compatible.",
                    "QSFP28-100G-LR4: 1310nm SMF 10km spine-leaf metro interconnect optic.",
                    "DAC-25G-3M: Passive twinax 3m server-to-TOR copper direct attach.",
                ],
            ),
            2: (
                "2. Warehouse Bin Allocation",
                ["Stocked in HYD, BOM, MAA, DEL, BLR regional cage bins."],
            ),
        },
    },
    {
        "document_id": "INVC-403",
        "document_name": "INVC-403_Cooling_Fans_And_Thermal_Spares_Catalogue.pdf",
        "title": "Data Center Thermal Cooling Fans & Baffle Catalogue",
        "category": "inventory_catalogue",
        "pages": {
            1: (
                "1. Hot-Swap Fan Assembly Part Numbers",
                [
                    "FAN-MOD-R750: Dual-rotor high-static-pressure fan module (Dell R750/R740).",
                    "FAN-MOD-DL380: HPE Gen11 Performance Fan Kit (40mm dual-stage).",
                ],
            ),
            2: (
                "2. Lifecycle & Failure Signs",
                ["Replace when tachometer telemetry drops > 15% below peer chassis fans."],
            ),
        },
    },
    {
        "document_id": "INVC-404",
        "document_name": "INVC-404_Memory_NVMe_And_RAID_Spares_Catalogue.pdf",
        "title": "DDR5 ECC Memory, NVMe U.3 & RAID Controller Spares Catalogue",
        "category": "inventory_catalogue",
        "pages": {
            1: (
                "1. Compute & Storage Component SKUs",
                [
                    "DIMM-64G-DDR5: 64GB PC5-4800B ECC RDIMM (Bengaluru BLR & Pune PNQ).",
                    "NVME-1920G-U3 / NVME-3840G-U3: U.3 enterprise mixed-use NVMe drives.",
                    "IOM-12G-CTRL: NetApp AFF A400 shelf IO controller FRU.",
                ],
            ),
            2: (
                "2. Anti-Counterfeit Verification",
                ["Verify holographic vendor FRU barcode during Inventory Manager intake."],
            ),
        },
    },
    # 6. Warranty and Service Agreements
    {
        "document_id": "WARR-401",
        "document_name": "WARR-401_Server_Warranty_And_Replacement_Agreement.pdf",
        "title": "Server Warranty and Replacement Eligibility Agreement",
        "category": "warranty_agreement",
        "pages": {
            1: (
                "1. Coverage Scope & RMA Eligibility",
                [
                    "5-year ProSupport Plus 4-Hour Onsite Parts Delivery across all 7 India hubs.",
                    "Covers PSUs (PSU-750W, PSU-800W-HPE), system boards, fans, and ECC DIMMs.",
                    (
                        "Damaged serial-tracked FRUs go into RMA locker within 48 hours."
                    ),
                ],
            ),
            2: (
                "2. Exclusions & Escalation Contacts",
                [
                    (
                        "Non-keep-your-drive NVMe assets require NIST sanitization before pickup."
                    ),
                    "Contact Operations Manager for cross-region warranty expedite override.",
                ],
            ),
        },
    },
    {
        "document_id": "WARR-402",
        "document_name": "WARR-402_Network_Fabric_SLA_And_Advance_RMA.pdf",
        "title": "Top-of-Rack Switch & Spine Fabric Vendor SLA Agreement",
        "category": "warranty_agreement",
        "pages": {
            1: (
                "1. Advance Hardware Replacement SLA",
                [
                    "Next-Business-Day NBD advance replacement for Arista 7050X3 & Cisco C9300.",
                    "4-hour dispatch triggered automatically for P1 core spine outage.",
                ],
            ),
            2: (
                "2. Certified Optics Policy",
                ["Vendor-coded SFP28/QSFP28 optics required to preserve DOM telemetry SLA."],
            ),
        },
    },
    {
        "document_id": "WARR-403",
        "document_name": "WARR-403_Storage_Array_KeepYourDrive_SLA.pdf",
        "title": "Enterprise Storage Array & Keep-Your-Drive Compliance Addendum",
        "category": "warranty_agreement",
        "pages": {
            1: (
                "1. Data Confidentiality & Drive Retention",
                [
                    "Failed NVMe U.3 SSDs remain onsite under Keep-Your-Drive clause.",
                    "Degauss/shred certificate logged alongside Work Order ID in Audit Trail.",
                ],
            ),
            2: (
                "2. Replenishment Credit",
                ["Vendor ships pre-cleared replacement SKU directly to hub Inventory Manager."],
            ),
        },
    },
    {
        "document_id": "WARR-404",
        "document_name": "WARR-404_Power_UPS_Preventive_Service_Contract.pdf",
        "title": "Data Center UPS, ATS & 3-Phase PDU Vendor Maintenance Contract",
        "category": "warranty_agreement",
        "pages": {
            1: (
                "1. Bi-Annual Thermal & Load Test Obligations",
                [
                    "Vendor performs IR thermography and breaker calibration twice annually.",
                    "Zero unscheduled downtime SLA for dual-feed Pod A/B power trains.",
                ],
            ),
            2: (
                "2. Emergency Dispatch",
                ["2-hour emergency field response in HYD, BLR, BOM, DEL, MAA, PNQ, and CCU."],
            ),
        },
    },
    # 7. Network and Infrastructure Diagrams
    {
        "document_id": "NDIAG-401",
        "document_name": "NDIAG-401_Hyderabad_DataCentre_Network_Topology.pdf",
        "title": "Hyderabad Data-Centre Network Topology Diagram & Rack Elevation",
        "category": "network_diagram",
        "pages": {
            1: (
                "1. Hyderabad (HYD) Pod A/B Spine-Leaf Topology",
                [
                    "Spine Layer: Dual Arista 7050X3 cores via 100G QSFP28-100G-LR4 trunks.",
                    "Leaf Layer: Rack 4 (AST-RACK-04) & Rack 6 (AST-RACK-06) dual-homed 25G LACP.",
                    "OOB Management: Separate 1G management VRF tied to iDRAC9 & serial console.",
                ],
            ),
            2: (
                "2. Port Mapping & Power Feed Layout",
                [
                    "Feed A (Left vertical PDU) -> PSU Bay 1; Feed B (Right PDU) -> PSU Bay 2.",
                    "Uplink Eth49/1 -> Spine-01 Et1/4; Eth50/1 -> Spine-02 Et1/4.",
                ],
            ),
        },
    },
    {
        "document_id": "NDIAG-402",
        "document_name": "NDIAG-402_Mumbai_Chennai_Metro_EVPN_Diagram.pdf",
        "title": "Mumbai (BOM) & Chennai (MAA) EVPN-VXLAN Fabric Topology Diagram",
        "category": "network_diagram",
        "pages": {
            1: (
                "1. Multi-Hub Spine-Leaf & BGP Underlay Map",
                [
                    "eBGP underlay with BFD 100ms timers across BOM Rack 5 & MAA Rack 12.",
                    "QSFP28 100G inter-row trunks terminate on Leaf Patch Panel Row-A/D.",
                ],
            ),
            2: (
                "2. Redundant Link Failover Paths",
                ["Active-active MLAG/ESI bond ensures sub-50ms server NIC convergence."],
            ),
        },
    },
    {
        "document_id": "NDIAG-403",
        "document_name": "NDIAG-403_Bengaluru_Pune_AICluster_Fabric_Diagram.pdf",
        "title": "Bengaluru (BLR) & Pune (PNQ) AI/Compute Rack Infrastructure Map",
        "category": "network_diagram",
        "pages": {
            1: (
                "1. RoCEv2 East-West Leaf Connectivity",
                [
                    "BLR Rack 9 and PNQ Rack 14 HPE DL380 Gen11 nodes on 25G/100G lossless RoCE.",
                    "Separate storage VLAN isolates NetApp NVMe-oF traffic on ports Eth17-32.",
                ],
            ),
            2: (
                "2. Rack Thermal & Containment Elevation",
                ["42U cold-aisle enclosed cabinets with overhead fiber waterfall tray."],
            ),
        },
    },
    {
        "document_id": "NDIAG-404",
        "document_name": "NDIAG-404_Kolkata_Delhi_OOB_Console_Topology.pdf",
        "title": "Kolkata (CCU) & Delhi (DEL) Out-of-Band & Storage Fabric Diagram",
        "category": "network_diagram",
        "pages": {
            1: (
                "1. Out-of-Band & Storage Shelf Pathing",
                [
                    "DEL Rack 8 NetApp AFF A400 connected via dual 12G SAS IOM-12G-CTRL paths.",
                    "CCU Rack 16 AST-RACK-16 protected by dual STS feeds and OOB VPN gateway.",
                ],
            ),
            2: (
                "2. Console Pinout & VLAN Isolation",
                ["VLAN 990 dedicated to iDRAC/iLO with zero production routing leakage."],
            ),
        },
    },
    # 8. Troubleshooting Guides and FAQs
    {
        "document_id": "TFAQ-401",
        "document_name": "TFAQ-401_Amber_Power_LED_Troubleshooting_FAQ.pdf",
        "title": "FAQ: Why Is the Server Showing an Amber Power LED?",
        "category": "troubleshooting_faq",
        "pages": {
            1: (
                "1. Amber Power LED Diagnostic Decision Tree",
                [
                    "Blinking Amber (1 Hz) = Input AC loss, blown fuse, or PSU DC rail failure.",
                    "Solid Amber = Over-temperature shutdown or fatal PSU fan lock.",
                    "Quick Check: 1) Reseat AC cord on PDU; 2) Read iDRAC/iLO event code;",
                    "3) Check stock of PSU-750W (Dell R750) or PSU-800W-HPE (HPE DL380).",
                ],
            ),
            2: (
                "2. Related Escalations & Safety Gate",
                [
                    "Always verify Feed B carries full wattage before sliding out failed PSU.",
                    "Request work order and reserve spare via FieldPulse approval gate.",
                ],
            ),
        },
    },
    {
        "document_id": "TFAQ-402",
        "document_name": "TFAQ-402_Thermal_HighTemp_Fan_Noise_FAQ.pdf",
        "title": "Troubleshooting Guide: High Fan Noise & Inlet Over-Temperature Alerts",
        "category": "troubleshooting_faq",
        "pages": {
            1: (
                "1. Step-by-Step Thermal Triage",
                [
                    "Symptom: Acoustic roar > 75 dBA or fan bay amber light on Rack 4.",
                    "Cause 1: Single fan module rotor stall forcing peers to 100% PWM duty.",
                    "Fix: Replace failed rotor with FAN-MOD-R750 / FAN-MOD-DL380 immediately.",
                ],
            ),
            2: (
                "2. Airflow Containment Check",
                ["Verify missing 1U/2U blanking panels are not recirculating hot exhaust air."],
            ),
        },
    },
    {
        "document_id": "TFAQ-403",
        "document_name": "TFAQ-403_Optical_LinkFlap_CRC_Errors_FAQ.pdf",
        "title": "Troubleshooting Guide: Why Is My 25G/100G Switch Uplink Flapping?",
        "category": "troubleshooting_faq",
        "pages": {
            1: (
                "1. Top Causes of Link Flapping & CRC Drops",
                [
                    "Cause 1: Dirty LC connector (< -14 dBm RX power) -> clean fiber tip.",
                    "Cause 2: Degraded laser transmitter -> swap SFP28-25G-SR / QSFP28-100G-LR4.",
                    "Cause 3: Bent DAC Twinax exceeding 3m reach limits.",
                ],
            ),
            2: (
                "2. CLI Quick Commands",
                ["Run `show interfaces transceiver detail` and `clear counters` after swap."],
            ),
        },
    },
    {
        "document_id": "TFAQ-404",
        "document_name": "TFAQ-404_DDR5_ECC_And_NVMe_Wear_FAQ.pdf",
        "title": "FAQ: Resolving DDR5 ECC Memory Alerts & NVMe Drive Degradation",
        "category": "troubleshooting_faq",
        "pages": {
            1: (
                "1. Memory ECC Correctable vs Uncorrectable FAQ",
                [
                    (
                        "Correctable ECC burst > 24 events/24h -> schedule proactive DIMM swap."
                    ),
                    "Uncorrectable MCE halt -> inspect DIMM slot pins and replace failed module.",
                ],
            ),
            2: (
                "2. NVMe Smart Critical Warning",
                ["Back up ZFS/RAID group before swapping degraded NVME-1920G-U3 bay."],
            ),
        },
    },
]
