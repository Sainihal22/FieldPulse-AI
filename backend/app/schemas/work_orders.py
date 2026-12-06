"""Work-order management schemas."""

from typing import Literal

from pydantic import BaseModel, Field

WorkOrderStatus = Literal["open", "assigned", "in_progress", "completed", "cancelled"]
EscalationLevel = Literal["none", "warning", "critical"]


class WorkOrderCreateRequest(BaseModel):
    """Create a work order (enforces idempotency)."""

    work_order_id: str | None = None
    incident_id: str | None = None
    rack_id: str = Field(..., min_length=1)
    asset_id: str = Field(..., min_length=1)
    issue_description: str = Field(..., min_length=3)
    diagnosed_issue: str = Field(..., min_length=3)
    recommended_action: str = Field(..., min_length=3)
    required_spare_part: str = Field(..., min_length=1)
    quantity: int = Field(default=1, ge=1, le=50)
    warehouse: str = Field(..., min_length=2)
    audit_reference: str = Field(default="pending")
    idempotency_key: str = Field(..., min_length=6)
    confirmation_timestamp: str | None = None


class WorkOrderUpdateRequest(BaseModel):
    """Permitted work-order update fields."""

    status: WorkOrderStatus | None = None
    technician_id: str | None = None
    recommended_action: str | None = None


class WorkOrderResponse(BaseModel):
    """Persisted enterprise work order."""

    work_order_id: str
    technician_id: str
    incident_id: str | None = None
    rack_id: str
    asset_id: str
    issue_description: str
    diagnosed_issue: str
    recommended_action: str
    required_spare_part: str
    quantity: int
    warehouse: str
    status: WorkOrderStatus
    created_at: str
    confirmation_timestamp: str | None = None
    audit_reference: str
    idempotency_key: str
    age_hours: float = 0.0
    escalation_level: EscalationLevel = "none"
    escalation_message: str | None = None
    notify_admin: bool = False
