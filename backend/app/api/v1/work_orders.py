"""Work-order management endpoints."""

from fastapi import APIRouter, Depends, Query

from app.dependencies.auth import get_current_technician, get_repository
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import TechnicianProfile
from app.schemas.work_orders import (
    WorkOrderCreateRequest,
    WorkOrderResponse,
    WorkOrderUpdateRequest,
)
from app.services.work_order_service import WorkOrderService

router = APIRouter(prefix="/work-orders", tags=["Work Orders"])


@router.get("", response_model=list[WorkOrderResponse])
async def list_work_orders(
    status: str | None = Query(default=None),
    technician_id: str | None = Query(default=None),
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[WorkOrderResponse]:
    """List enterprise work orders."""
    return await WorkOrderService(repo).list_work_orders(status=status, technician_id=technician_id)


@router.get("/{work_order_id}", response_model=WorkOrderResponse)
async def get_work_order(
    work_order_id: str,
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> WorkOrderResponse:
    """Fetch work-order details by ID."""
    return await WorkOrderService(repo).get_work_order(work_order_id)


@router.post("", response_model=WorkOrderResponse, status_code=201)
async def create_work_order(
    payload: WorkOrderCreateRequest,
    current: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> WorkOrderResponse:
    """Create a work order directly from authenticated API clients."""
    return await WorkOrderService(repo).create_work_order(
        payload, technician_id=current.technician_id
    )


@router.patch("/{work_order_id}", response_model=WorkOrderResponse)
async def update_work_order(
    work_order_id: str,
    payload: WorkOrderUpdateRequest,
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> WorkOrderResponse:
    """Update permitted work-order fields (status, assignee, action)."""
    return await WorkOrderService(repo).update_work_order(work_order_id, payload)


@router.post("/{work_order_id}/escalate", response_model=WorkOrderResponse)
async def escalate_work_order(
    work_order_id: str,
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> WorkOrderResponse:
    """Flag a stalled work order as an immediate Admin / Operations Manager escalation."""
    return await WorkOrderService(repo).escalate_work_order(work_order_id)
