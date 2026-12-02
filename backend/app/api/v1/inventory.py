"""Spare-part inventory, compatibility, and reservation endpoints."""

from fastapi import APIRouter, Depends, Query

from app.dependencies.auth import get_current_technician, get_repository, require_roles
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import TechnicianProfile
from app.schemas.inventory import (
    InventoryCheckRequest,
    InventoryCheckResponse,
    InventoryItemResponse,
    InventoryTransactionResponse,
    ReservationCreateRequest,
    ReservationResponse,
    StockAdjustmentRequest,
)
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/inventory", tags=["Inventory"])


@router.get("", response_model=list[InventoryItemResponse])
async def list_inventory(
    warehouse: str | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[InventoryItemResponse]:
    """List spare parts across regional warehouses."""
    return await InventoryService(repo).list_parts(
        warehouse=warehouse, low_stock_only=low_stock_only
    )


@router.get("/transactions", response_model=list[InventoryTransactionResponse])
async def list_transactions(
    part_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[InventoryTransactionResponse]:
    """Return stock movement history."""
    return await InventoryService(repo).list_transactions(part_id=part_id, limit=limit)


@router.get("/{part_id}", response_model=InventoryItemResponse)
async def get_part(
    part_id: str,
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> InventoryItemResponse:
    """Get a single spare part by part_id."""
    return await InventoryService(repo).get_part(part_id)


@router.post("/check", response_model=InventoryCheckResponse)
async def check_inventory(
    payload: InventoryCheckRequest,
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> InventoryCheckResponse:
    """Read-only inventory availability and hardware compatibility check."""
    return await InventoryService(repo).check_inventory(payload)


@router.post("/reservations", response_model=ReservationResponse, status_code=201)
async def create_reservation(
    payload: ReservationCreateRequest,
    current: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> ReservationResponse:
    """Atomically reserve spare parts with idempotency protection."""
    return await InventoryService(repo).reserve_part(payload, technician_id=current.technician_id)


@router.delete("/reservations/{reservation_id}", response_model=ReservationResponse)
async def release_reservation(
    reservation_id: str,
    current: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> ReservationResponse:
    """Release an active reservation back to available inventory."""
    return await InventoryService(repo).release_reservation(
        reservation_id, technician_id=current.technician_id
    )


@router.patch("/{part_id}/stock", response_model=InventoryItemResponse)
async def adjust_stock(
    part_id: str,
    payload: StockAdjustmentRequest,
    current: TechnicianProfile = Depends(require_roles("lead_engineer", "admin")),
    repo: FieldPulseRepository = Depends(get_repository),
) -> InventoryItemResponse:
    """Adjust inventory stock levels (lead engineer or admin only)."""
    return await InventoryService(repo).adjust_stock(
        part_id, payload, technician_id=current.technician_id
    )
