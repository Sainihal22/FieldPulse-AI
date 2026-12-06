"""Spare-part inventory and reservation schemas."""

from typing import Literal

from pydantic import BaseModel, Field

ReservationStatus = Literal["active", "released", "fulfilled"]
StockAdjustmentType = Literal["quantity_update", "delivery", "discrepancy"]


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


class InventoryCreateRequest(BaseModel):
    """Inventory Manager / Admin payload to onboard a new spare part SKU."""

    part_id: str = Field(..., min_length=2, max_length=64)
    part_name: str = Field(..., min_length=2, max_length=160)
    part_description: str = Field(default="", max_length=500)
    hardware_compatibility: list[str] = Field(default_factory=list)
    warehouse_location: str = Field(..., min_length=2, max_length=16)
    available_quantity: int = Field(default=0, ge=0, le=10000)
    minimum_stock_level: int = Field(default=2, ge=0, le=1000)


class StockAdjustmentRequest(BaseModel):
    """Authorized stock adjustment by inventory manager, ops manager, or admin."""

    delta_available: int = Field(..., ge=-500, le=500)
    reason: str = Field(..., min_length=3, max_length=200)
    adjustment_type: StockAdjustmentType = "quantity_update"


class PartRequestCreate(BaseModel):
    """Field Technician request for a spare part linked to a work order (requires approval)."""

    part_id: str = Field(..., min_length=2, max_length=64)
    warehouse_location: str = Field(..., min_length=2, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)
    work_order_id: str | None = None
    rack_id: str | None = None
    reason: str = Field(default="Work order part replacement", min_length=3, max_length=250)


class WarehouseSummaryItem(BaseModel):
    """Per-warehouse inventory rollup for Operations Manager / Admin reporting."""

    warehouse: str
    city: str
    total_skus: int
    available_units: int
    reserved_units: int
    low_stock_count: int


class InventoryReportResponse(BaseModel):
    """Cross-warehouse inventory health and stock movement summary."""

    total_skus: int
    total_available_units: int
    total_reserved_units: int
    total_low_stock: int
    recent_movements_count: int
    warehouses: list[WarehouseSummaryItem]


class InventoryImportResponse(BaseModel):
    """Summary returned after importing CSV/Excel or ERP inventory feeds."""

    source: str
    imported_count: int
    created_count: int
    updated_count: int
    errors: list[str]
    items: list[InventoryItemResponse]


class ErpSyncItem(BaseModel):
    """Single SKU record coming from an external ERP / WMS integration."""

    part_id: str = Field(..., min_length=2, max_length=64)
    part_name: str = Field(..., min_length=2, max_length=160)
    part_description: str = Field(default="", max_length=500)
    hardware_compatibility: list[str] = Field(default_factory=list)
    warehouse_location: str = Field(..., min_length=2, max_length=16)
    quantity_delta: int = Field(..., ge=0, le=10000)
    minimum_stock_level: int = Field(default=2, ge=0, le=1000)


class ErpSyncRequest(BaseModel):
    """External ERP / WMS synchronization batch payload."""

    source_system: str = Field(default="SAP_S4HANA", min_length=2, max_length=64)
    reference_batch_id: str | None = Field(default=None, max_length=64)
    records: list[ErpSyncItem] = Field(..., min_length=1, max_length=200)


class VoiceInventoryEntryRequest(BaseModel):
    """Product/stock addition entered via voice message awaiting above-designation approval."""

    part_id: str = Field(..., min_length=2, max_length=64)
    part_name: str = Field(default="", max_length=160)
    part_description: str = Field(default="", max_length=500)
    hardware_compatibility: list[str] = Field(default_factory=list)
    warehouse_location: str = Field(default="HYD", min_length=2, max_length=16)
    quantity: int = Field(..., ge=1, le=500)
    minimum_stock_level: int = Field(default=2, ge=0, le=1000)
    spoken_summary: str = Field(
        default="Voice inventory entry request", min_length=3, max_length=300
    )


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
