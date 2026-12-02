"""Spare-part inventory and reservation schemas."""

from typing import Literal

from pydantic import BaseModel, Field

ReservationStatus = Literal["active", "released", "fulfilled"]


class InventoryItemResponse(BaseModel):
    """Spare-part catalog item with live stock counts."""

    part_id: str
    part_name: str
    part_description: str
    hardware_compatibility: list[str]
    warehouse_location: str
    available_quantity: int
    reserved_quantity: int
    minimum_stock_level: int
    is_low_stock: bool
    last_updated: str


class InventoryCheckRequest(BaseModel):
    """Read-only inventory and compatibility query."""

    part_id: str | None = None
    query: str | None = None
    warehouse_location: str | None = None
    hardware_model: str | None = None
    required_quantity: int = Field(default=1, ge=1, le=100)


class InventoryCheckResponse(BaseModel):
    """Result of a read-only inventory availability check."""

    found: bool
    sufficient_stock: bool
    compatible: bool
    items: list[InventoryItemResponse]
    message: str


class ReservationCreateRequest(BaseModel):
    """Request to reserve spare parts (gated in voice, idempotent in API)."""

    part_id: str = Field(..., min_length=2)
    warehouse_location: str = Field(..., min_length=2)
    quantity: int = Field(default=1, ge=1, le=50)
    work_order_id: str | None = None
    session_id: str | None = None
    idempotency_key: str = Field(..., min_length=6)


class ReservationResponse(BaseModel):
    """Persisted spare-part reservation."""

    reservation_id: str
    part_id: str
    warehouse_location: str
    quantity: int
    technician_id: str
    work_order_id: str | None = None
    session_id: str | None = None
    status: ReservationStatus
    idempotency_key: str
    created_at: str
    released_at: str | None = None


class StockAdjustmentRequest(BaseModel):
    """Authorized stock adjustment by lead engineer or admin."""

    delta_available: int = Field(..., ge=-500, le=500)
    reason: str = Field(..., min_length=3, max_length=200)


class InventoryTransactionResponse(BaseModel):
    """Immutable stock movement history entry."""

    transaction_id: str
    part_id: str
    warehouse_location: str
    delta_available: int
    delta_reserved: int
    reason: str
    reference_id: str
    performed_by: str
    created_at: str
