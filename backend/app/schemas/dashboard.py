"""Dashboard summary and activity feed schemas."""

from typing import Any

from pydantic import BaseModel

from app.schemas.knowledge import IncidentTicketResponse


class DashboardSummaryResponse(BaseModel):
    """Aggregated metrics for the enterprise dashboard."""

    total_work_orders: int
    open_work_orders: int
    completed_work_orders: int
    pending_confirmations: int
    available_spare_parts: int
    low_stock_components: int
    active_voice_sessions: int
    avg_ai_response_latency_ms: float
    voice_session_status: str
    work_orders_by_status: list[dict[str, Any]]
    inventory_by_part: list[dict[str, Any]]


class ActivityItem(BaseModel):
    """Recent technician action or audit timeline item."""

    id: str
    technician_id: str
    summary: str
    category: str
    status: str
    latency_ms: float
    timestamp: str


class DashboardActivityResponse(BaseModel):
    """Recent activities, incidents, and latency chart points."""

    recent_activities: list[ActivityItem]
    recent_incidents: list[IncidentTicketResponse]
    latency_series: list[dict[str, Any]]
