"""Dashboard summary and activity feed schemas."""

from typing import Any

from pydantic import BaseModel, Field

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
    active_hubs_count: int = 0
    total_units_consumed: int = 0
    top_used_part: str | None = None
    top_used_part_units: int = 0
    top_consumed_products: list[dict[str, Any]] = Field(default_factory=list)
    demand_by_city: list[dict[str, Any]] = Field(default_factory=list)
    escalated_work_orders_count: int = 0
    critical_escalations_count: int = 0
    escalations: list[dict[str, Any]] = Field(default_factory=list)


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
