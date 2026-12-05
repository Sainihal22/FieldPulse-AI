"""Safety-gated pending action, confirmation, and audit/telemetry schemas."""

from typing import Any, Literal

from pydantic import BaseModel, Field

PendingActionStatus = Literal["PENDING", "CONFIRMED", "REJECTED", "EXPIRED", "SUPERSEDED"]
PendingActionType = Literal[
    "create_work_order_and_reserve",
    "reserve_spare_part",
    "update_work_order",
    "stock_adjustment",
    "inventory_entry",
]


class PendingActionResponse(BaseModel):
    """Pending enterprise write proposal awaiting explicit technician confirmation."""

    action_id: str
    session_id: str
    technician_id: str
    action_type: PendingActionType
    payload: dict[str, Any]
    payload_hash: str
    read_back_summary: str
    status: PendingActionStatus
    idempotency_key: str
    created_at: str
    expires_at: str
    resolved_at: str | None = None
    resolution_source: str | None = None


class ActionConfirmRequest(BaseModel):
    """Explicit confirmation payload tied to a specific pending action."""

    session_id: str | None = None
    source: Literal["voice", "ui"] = "ui"
    confirmation_utterance: str | None = None


class ActionRejectRequest(BaseModel):
    """Explicit rejection or correction cancellation payload."""

    reason: str = Field(default="Technician declined proposed operation", max_length=300)
    source: Literal["voice", "ui"] = "ui"


class ActionExecutionResult(BaseModel):
    """Result returned after confirming or rejecting a pending action."""

    action: PendingActionResponse
    executed: bool
    work_order_id: str | None = None
    reservation_id: str | None = None
    audit_id: str | None = None
    audit_hash: str | None = None
    message: str


class AuditLogResponse(BaseModel):
    """Structured compliance audit log with SHA-256 chain verification."""

    audit_id: str
    session_id: str | None = None
    technician_id: str
    user_query: str | None = None
    detected_language: str | None = None
    retrieved_documents: list[dict[str, Any]]
    citations: list[str]
    tools_invoked: list[str]
    tool_execution_status: str
    proposed_operation: dict[str, Any] | None = None
    confirmation_status: str
    final_db_changes: dict[str, Any] | None = None
    ai_latency_ms: float
    rag_latency_ms: float
    inventory_latency_ms: float
    work_order_latency_ms: float
    total_latency_ms: float
    error_details: str | None = None
    audit_hash: str
    previous_hash: str
    created_at: str


class TelemetrySummaryResponse(BaseModel):
    """Aggregated latency and operational telemetry."""

    total_events: int
    avg_ai_latency_ms: float
    avg_rag_latency_ms: float
    avg_inventory_latency_ms: float
    avg_work_order_latency_ms: float
    avg_total_latency_ms: float
    confirmed_actions: int
    rejected_actions: int
    recent_samples: list[dict[str, Any]]
