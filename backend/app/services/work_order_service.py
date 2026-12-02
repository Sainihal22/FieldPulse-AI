"""Work-order management service."""

import uuid
from datetime import UTC, datetime

from app.core.exceptions import NotFoundError
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.work_orders import (
    WorkOrderCreateRequest,
    WorkOrderResponse,
    WorkOrderUpdateRequest,
)


class WorkOrderService:
    """Manages enterprise work-order creation, listing, and status transitions."""

    def __init__(self, repo: FieldPulseRepository) -> None:
        self.repo = repo

    async def list_work_orders(
        self, status: str | None = None, technician_id: str | None = None
    ) -> list[WorkOrderResponse]:
        rows = await self.repo.list_work_orders(status=status, technician_id=technician_id)
        return [WorkOrderResponse(**r) for r in rows]

    async def get_work_order(self, work_order_id: str) -> WorkOrderResponse:
        row = await self.repo.get_work_order(work_order_id)
        if not row:
            raise NotFoundError("WorkOrder", work_order_id)
        return WorkOrderResponse(**row)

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
        return WorkOrderResponse(**created)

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
        return WorkOrderResponse(**updated)
