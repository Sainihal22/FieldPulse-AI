"""Dashboard KPI and activity feed endpoints."""

from typing import Any

from fastapi import APIRouter, Depends

from app.dependencies.auth import get_current_technician, get_repository
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import TechnicianProfile
from app.schemas.dashboard import ActivityItem, DashboardActivityResponse, DashboardSummaryResponse
from app.schemas.knowledge import IncidentTicketResponse
from app.services.agent_service import get_warehouse_city
from app.services.audit_service import AuditService
from app.services.work_order_service import evaluate_work_order_sla

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> DashboardSummaryResponse:
    """Aggregate live metrics from work orders, inventory, pending actions, and telemetry."""
    work_orders = await repo.list_work_orders()
    inventory = await repo.list_inventory()
    pending = await repo.list_pending_actions(status="PENDING")
    sessions = await repo.list_voice_sessions(limit=25)
    telemetry = await AuditService(repo).get_telemetry_summary()

    open_statuses = {"open", "assigned", "in_progress"}
    open_count = sum(1 for w in work_orders if w["status"] in open_statuses)
    completed_count = sum(1 for w in work_orders if w["status"] == "completed")
    avail_parts = sum(int(i["available_quantity"]) for i in inventory)
    low_stock_count = sum(1 for i in inventory if i["is_low_stock"])
    active_sessions = [s for s in sessions if s["status"] == "active"]

    status_counts: dict[str, int] = {}
    for w in work_orders:
        status_counts[w["status"]] = status_counts.get(w["status"], 0) + 1

    inv_by_id = {item["part_id"]: item for item in inventory}
    usage_map: dict[str, dict[str, Any]] = {}
    city_map: dict[str, dict[str, Any]] = {}

    def _ensure_city(hub_code: str) -> dict[str, Any]:
        code = hub_code.strip().upper() or "HYD"
        if code not in city_map:
            city_map[code] = {
                "hub": code,
                "city": get_warehouse_city(code) or code,
                "work_orders": 0,
                "units_consumed": 0,
                "inventory_parts": 0,
                "available_units": 0,
                "low_stock_parts": 0,
            }
        return city_map[code]

    for item in inventory:
        city_entry = _ensure_city(str(item["warehouse_location"]))
        city_entry["inventory_parts"] += 1
        city_entry["available_units"] += int(item["available_quantity"])
        if item["is_low_stock"]:
            city_entry["low_stock_parts"] += 1

    for w in work_orders:
        city_entry = _ensure_city(str(w["warehouse"]))
        city_entry["work_orders"] += 1
        if w["status"] == "cancelled":
            continue
        qty = int(w.get("quantity", 1))
        city_entry["units_consumed"] += qty
        part_id = str(w["required_spare_part"])
        inv_meta = inv_by_id.get(part_id, {})
        bucket = usage_map.setdefault(
            part_id,
            {
                "part_id": part_id,
                "part_name": inv_meta.get("part_name", part_id),
                "units_used": 0,
                "work_order_count": 0,
                "completed_units": 0,
                "active_units": 0,
                "primary_hub": inv_meta.get("warehouse_location", w["warehouse"]),
            },
        )
        bucket["units_used"] += qty
        bucket["work_order_count"] += 1
        if w["status"] == "completed":
            bucket["completed_units"] += qty
        elif w["status"] in open_statuses:
            bucket["active_units"] += qty

    top_consumed_products = sorted(
        usage_map.values(),
        key=lambda p: (-p["units_used"], -p["work_order_count"], p["part_id"]),
    )
    demand_by_city = sorted(
        city_map.values(),
        key=lambda c: (-c["units_consumed"], -c["work_orders"], -c["available_units"], c["hub"]),
    )
    total_units_consumed = sum(p["units_used"] for p in top_consumed_products)
    top_part = top_consumed_products[0] if top_consumed_products else None

    escalations: list[dict[str, Any]] = []
    for w in work_orders:
        sla = evaluate_work_order_sla(w)
        if sla["escalation_level"] != "none":
            escalations.append(
                {
                    "work_order_id": w["work_order_id"],
                    "rack_id": w["rack_id"],
                    "warehouse": w["warehouse"],
                    "city": get_warehouse_city(w["warehouse"]) or w["warehouse"],
                    "technician_id": w["technician_id"],
                    "status": w["status"],
                    "age_hours": sla["age_hours"],
                    "escalation_level": sla["escalation_level"],
                    "escalation_message": sla["escalation_message"],
                    "notify_admin": sla["notify_admin"],
                }
            )
    escalations.sort(
        key=lambda e: (0 if e["escalation_level"] == "critical" else 1, -float(e["age_hours"]))
    )
    critical_escalations_count = sum(1 for e in escalations if e["escalation_level"] == "critical")

    return DashboardSummaryResponse(
        total_work_orders=len(work_orders),
        open_work_orders=open_count,
        completed_work_orders=completed_count,
        pending_confirmations=len(pending),
        available_spare_parts=avail_parts,
        low_stock_components=low_stock_count,
        active_voice_sessions=len(active_sessions),
        avg_ai_response_latency_ms=telemetry.avg_ai_latency_ms,
        voice_session_status="Active" if active_sessions else "Standby",
        work_orders_by_status=[{"status": k, "count": v} for k, v in status_counts.items()],
        inventory_by_part=[
            {
                "part_id": item["part_id"],
                "available": item["available_quantity"],
                "reserved": item["reserved_quantity"],
                "minimum": item["minimum_stock_level"],
                "warehouse": item["warehouse_location"],
            }
            for item in inventory
        ],
        active_hubs_count=len(demand_by_city),
        total_units_consumed=total_units_consumed,
        top_used_part=top_part["part_id"] if top_part else None,
        top_used_part_units=top_part["units_used"] if top_part else 0,
        top_consumed_products=top_consumed_products,
        demand_by_city=demand_by_city,
        escalated_work_orders_count=len(escalations),
        critical_escalations_count=critical_escalations_count,
        escalations=escalations,
    )


@router.get("/activity", response_model=DashboardActivityResponse)
async def get_dashboard_activity(
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> DashboardActivityResponse:
    """Return recent technician activities, recent RCA incidents, and latency chart points."""
    audits = await repo.list_audit_logs(limit=15)
    incidents = await repo.list_incidents(limit=10)
    telemetry = await AuditService(repo).get_telemetry_summary()

    activities = [
        ActivityItem(
            id=a["audit_id"],
            technician_id=a["technician_id"],
            summary=a["user_query"] or f"Tools: {', '.join(a['tools_invoked']) or 'System event'}",
            category=", ".join(a["tools_invoked"][:2]) or "session",
            status=a["confirmation_status"],
            latency_ms=a["total_latency_ms"],
            timestamp=a["created_at"],
        )
        for a in audits
    ]

    return DashboardActivityResponse(
        recent_activities=activities,
        recent_incidents=[IncidentTicketResponse(**inc) for inc in incidents],
        latency_series=telemetry.recent_samples,
    )
