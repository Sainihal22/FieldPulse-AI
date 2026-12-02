"""Dashboard KPI and activity feed endpoints."""

from fastapi import APIRouter, Depends

from app.dependencies.auth import get_current_technician, get_repository
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import TechnicianProfile
from app.schemas.dashboard import ActivityItem, DashboardActivityResponse, DashboardSummaryResponse
from app.schemas.knowledge import IncidentTicketResponse
from app.services.audit_service import AuditService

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
        work_orders_by_status=[
            {"status": k, "count": v} for k, v in status_counts.items()
        ],
        inventory_by_part=[
            {
                "part_id": item["part_id"],
                "available": item["available_quantity"],
                "reserved": item["reserved_quantity"],
                "minimum": item["minimum_stock_level"],
            }
            for item in inventory
        ],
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
