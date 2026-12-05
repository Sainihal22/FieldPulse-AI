"""Work-order management service and stage SLA escalation evaluator."""

import uuid
from datetime import UTC, datetime
from typing import Any

from app.core.exceptions import NotFoundError
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.work_orders import (
    WorkOrderCreateRequest,
    WorkOrderResponse,
    WorkOrderUpdateRequest,
)

# (warning_hours, critical_admin_hours, stage_note)
STAGE_SLA_THRESHOLDS: dict[str, tuple[float, float, str]] = {
    "open": (2.0, 6.0, "Open work order awaiting dispatch"),
    "assigned": (4.0, 12.0, "Assigned work order not yet started"),
    "in_progress": (8.0, 24.0, "In-progress repair exceeding target MTTR"),
}


def evaluate_work_order_sla(row: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """Compute stage age and escalation level/admin alert metadata for a work order."""
    current = now or datetime.now(UTC)
    status = str(row.get("status", "open"))
    age_hours = 0.0
    raw_ts = row.get("created_at")
    if raw_ts:
        try:
            parsed = datetime.fromisoformat(str(raw_ts))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            age_hours = max(0.0, round((current - parsed).total_seconds() / 3600.0, 1))
        except ValueError:
            age_hours = 0.0

    manual_escalated = "[ADMIN ESCALATED]" in str(row.get("recommended_action") or "")
    thresholds = STAGE_SLA_THRESHOLDS.get(status)
    if status in {"completed", "cancelled"} or (thresholds is None and not manual_escalated):
        return {
            "age_hours": age_hours,
            "escalation_level": "none",
            "escalation_message": None,
            "notify_admin": False,
        }

    warn_h, crit_h, note = thresholds or (2.0, 6.0, "Active work order stalled")
    if manual_escalated or age_hours >= crit_h:
        return {
            "age_hours": age_hours,
            "escalation_level": "critical",
            "escalation_message": (
                f"Admin Alert: {note} ({age_hours}h in '{status}') — Immediate Admin / Ops review"
            ),
            "notify_admin": True,
        }
    if age_hours >= warn_h:
        return {
            "age_hours": age_hours,
            "escalation_level": "warning",
            "escalation_message": (
                f"Stage SLA Warning: {note} ({age_hours}h in '{status}') — Escalating to Lead/Admin"
            ),
            "notify_admin": True,
        }
    return {
        "age_hours": age_hours,
        "escalation_level": "none",
        "escalation_message": None,
        "notify_admin": False,
    }


def _to_work_order_response(row: dict[str, Any]) -> WorkOrderResponse:
    return WorkOrderResponse(**row, **evaluate_work_order_sla(row))


class WorkOrderService:
    """Manages enterprise work-order creation, listing, and status transitions."""

    def __init__(self, repo: FieldPulseRepository) -> None:
        self.repo = repo

    async def list_work_orders(
        self, status: str | None = None, technician_id: str | None = None
    ) -> list[WorkOrderResponse]:
        rows = await self.repo.list_work_orders(status=status, technician_id=technician_id)
        return [_to_work_order_response(r) for r in rows]

    async def get_work_order(self, work_order_id: str) -> WorkOrderResponse:
        row = await self.repo.get_work_order(work_order_id)
        if not row:
            raise NotFoundError("WorkOrder", work_order_id)
        return _to_work_order_response(row)

    async def create_work_order(
        self, req: WorkOrderCreateRequest, technician_id: str
    ) -> WorkOrderResponse:
        """Create a work order atomically with idempotency protection."""
        now = datetime.now(UTC).isoformat()
        wo_id = req.work_order_id or f"WO-{uuid.uuid4().hex[:6].upper()}"
        record = {
            "work_order_id": wo_id,
            "technician_id": technician_id,
            "incident_id": req.incident_id,
            "rack_id": req.rack_id,
            "asset_id": req.asset_id,
            "issue_description": req.issue_description,
            "diagnosed_issue": req.diagnosed_issue,
            "recommended_action": req.recommended_action,
            "required_spare_part": req.required_spare_part,
            "quantity": req.quantity,
            "warehouse": req.warehouse,
            "status": "open",
            "created_at": now,
            "confirmation_timestamp": req.confirmation_timestamp or now,
            "audit_reference": req.audit_reference,
            "idempotency_key": req.idempotency_key,
        }
        created = await self.repo.create_work_order_atomic(record)
        return _to_work_order_response(created)

    async def update_work_order(
        self, work_order_id: str, req: WorkOrderUpdateRequest
    ) -> WorkOrderResponse:
        """Update permitted work-order fields."""
        if req.technician_id:
            tech = await self.repo.get_technician(req.technician_id)
            if not tech:
                raise NotFoundError("Technician", req.technician_id)
        updated = await self.repo.update_work_order(
            work_order_id,
            req.model_dump(exclude_none=True),
        )
        return _to_work_order_response(updated)

    async def escalate_work_order(self, work_order_id: str) -> WorkOrderResponse:
        """Manually escalate a stalled work order to Admin / Operations Manager."""
        row = await self.repo.get_work_order(work_order_id)
        if not row:
            raise NotFoundError("WorkOrder", work_order_id)
        rec = str(row.get("recommended_action") or "").strip()
        if "[ADMIN ESCALATED]" not in rec:
            rec = f"[ADMIN ESCALATED] {rec}".strip()
        updated = await self.repo.update_work_order(work_order_id, {"recommended_action": rec})
        return _to_work_order_response(updated)
