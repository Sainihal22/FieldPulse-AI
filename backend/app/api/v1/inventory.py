"""Spare-part inventory, compatibility, and reservation endpoints."""

from fastapi import APIRouter, Depends, File, Query, UploadFile

from app.core.config import get_settings
from app.dependencies.auth import get_current_technician, get_repository, require_roles
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.actions import PendingActionResponse
from app.schemas.auth import TechnicianProfile
from app.schemas.inventory import (
    ErpSyncRequest,
    InventoryCheckRequest,
    InventoryCheckResponse,
    InventoryCreateRequest,
    InventoryImportResponse,
    InventoryItemResponse,
    InventoryReportResponse,
    InventoryTransactionResponse,
    PartRequestCreate,
    ReservationCreateRequest,
    ReservationResponse,
    StockAdjustmentRequest,
    VoiceInventoryEntryRequest,
)
from app.services.confirmation_service import ConfirmationService
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/inventory", tags=["Inventory"])

INVENTORY_MANAGER_ROLES = ("inventory_manager", "operations_manager", "lead_engineer", "admin")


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


@router.post("", response_model=InventoryItemResponse, status_code=201)
async def create_inventory_part(
    payload: InventoryCreateRequest,
    current: TechnicianProfile = Depends(require_roles(*INVENTORY_MANAGER_ROLES)),
    repo: FieldPulseRepository = Depends(get_repository),
) -> InventoryItemResponse:
    """Add a new spare part SKU to a regional warehouse (Inventory Manager / Ops / Admin)."""
    return await InventoryService(repo).create_part(payload, technician_id=current.technician_id)


@router.post("/import", response_model=InventoryImportResponse)
async def import_inventory_spreadsheet(
    file: UploadFile = File(...),
    current: TechnicianProfile = Depends(require_roles(*INVENTORY_MANAGER_ROLES)),
    repo: FieldPulseRepository = Depends(get_repository),
) -> InventoryImportResponse:
    """Import or restock inventory items from a CSV or Excel (.xlsx) spreadsheet."""
    content = await file.read()
    return await InventoryService(repo).import_spreadsheet(
        filename=file.filename or "inventory.csv",
        content=content,
        technician_id=current.technician_id,
    )


@router.post("/erp-sync", response_model=InventoryImportResponse)
async def sync_external_erp(
    payload: ErpSyncRequest,
    current: TechnicianProfile = Depends(require_roles(*INVENTORY_MANAGER_ROLES)),
    repo: FieldPulseRepository = Depends(get_repository),
) -> InventoryImportResponse:
    """Synchronize stock levels from an external ERP / WMS integration feed."""
    return await InventoryService(repo).sync_external_erp(
        payload, technician_id=current.technician_id
    )


@router.post("/voice-entry", response_model=PendingActionResponse, status_code=201)
async def create_voice_inventory_entry(
    payload: VoiceInventoryEntryRequest,
    current: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> PendingActionResponse:
    """Queue a voice-entered spare part or restock request requiring higher-designation approval."""
    return await ConfirmationService(repo, get_settings()).prepare_inventory_entry_proposal(
        technician_id=current.technician_id,
        requester_role=current.role,
        req=payload,
        session_id="UI-VOICE-ENTRY",
    )


@router.get("/report", response_model=InventoryReportResponse)
async def get_inventory_report(
    _: TechnicianProfile = Depends(require_roles(*INVENTORY_MANAGER_ROLES)),
    repo: FieldPulseRepository = Depends(get_repository),
) -> InventoryReportResponse:
    """Review cross-warehouse stock rollup & inventory report."""
    return await InventoryService(repo).get_inventory_report()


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


@router.post("/request-part", response_model=PendingActionResponse, status_code=201)
async def request_part_for_work_order(
    payload: PartRequestCreate,
    current: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> PendingActionResponse:
    """Field Technician requests a part for a work order; stock reserves only after approval."""
    return await ConfirmationService(repo, get_settings()).prepare_part_request_proposal(
        technician_id=current.technician_id,
        req=payload,
    )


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
    current: TechnicianProfile = Depends(require_roles(*INVENTORY_MANAGER_ROLES)),
    repo: FieldPulseRepository = Depends(get_repository),
) -> InventoryItemResponse:
    """Adjust inventory stock levels or record deliveries (Inventory Manager / Ops / Admin)."""
    return await InventoryService(repo).adjust_stock(
        part_id, payload, technician_id=current.technician_id
    )


@router.post(
    "/{part_id}/adjustment-requests",
    response_model=PendingActionResponse,
    status_code=201,
)
async def request_stock_adjustment_approval(
    part_id: str,
    payload: StockAdjustmentRequest,
    current: TechnicianProfile = Depends(require_roles(*INVENTORY_MANAGER_ROLES)),
    repo: FieldPulseRepository = Depends(get_repository),
) -> PendingActionResponse:
    """Submit a stock discrepancy / adjustment proposal for Operations Manager or Admin approval."""
    return await ConfirmationService(repo, get_settings()).prepare_stock_adjustment_proposal(
        part_id=part_id,
        technician_id=current.technician_id,
        req=payload,
    )
