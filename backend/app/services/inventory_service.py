"""Spare-part inventory management and compatibility service."""

from app.core.exceptions import NotFoundError
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.inventory import (
    InventoryCheckRequest,
    InventoryCheckResponse,
    InventoryItemResponse,
    InventoryTransactionResponse,
    ReservationCreateRequest,
    ReservationResponse,
    StockAdjustmentRequest,
)


class InventoryService:
    """Provides read-only checks and atomic spare-part reservations."""

    def __init__(self, repo: FieldPulseRepository) -> None:
        self.repo = repo

    async def list_parts(
        self, warehouse: str | None = None, low_stock_only: bool = False
    ) -> list[InventoryItemResponse]:
        items = await self.repo.list_inventory(warehouse=warehouse, low_stock_only=low_stock_only)
        return [InventoryItemResponse(**item) for item in items]

    async def get_part(self, part_id: str) -> InventoryItemResponse:
        item = await self.repo.get_inventory_item(part_id)
        if not item:
            raise NotFoundError("InventoryPart", part_id)
        return InventoryItemResponse(**item)

    async def check_inventory(self, req: InventoryCheckRequest) -> InventoryCheckResponse:
        """Read-only inventory availability and hardware compatibility check."""
        matched: list[dict] = []
        if req.part_id:
            exact = await self.repo.get_inventory_item(req.part_id)
            if exact:
                matched = [exact]
        if not matched:
            all_items = await self.repo.list_inventory(warehouse=req.warehouse_location)
            needle = (req.query or req.part_id or "").lower().strip()
            for item in all_items:
                haystack = (
                    f"{item['part_id']} {item['part_name']} {item['part_description']} "
                    f"{' '.join(item['hardware_compatibility'])}"
                ).lower()
                if not needle or needle in haystack:
                    matched.append(item)

        if req.warehouse_location and matched:
            wh_filtered = [
                m
                for m in matched
                if m["warehouse_location"].lower() == req.warehouse_location.lower()
            ]
            if wh_filtered:
                matched = wh_filtered

        if not matched:
            return InventoryCheckResponse(
                found=False,
                sufficient_stock=False,
                compatible=False,
                items=[],
                message="No matching spare part found in regional inventory.",
            )

        primary = matched[0]
        sufficient = primary["available_quantity"] >= req.required_quantity
        compatible = True
        if req.hardware_model:
            model_l = req.hardware_model.lower()
            compatible = any(
                model_l in compat.lower() or compat.lower() in model_l
                for compat in primary["hardware_compatibility"]
            )

        items = [InventoryItemResponse(**m) for m in matched]
        msg = (
            f"{primary['part_id']} ({primary['part_name']}): "
            f"{primary['available_quantity']} units available in {primary['warehouse_location']} "
            f"warehouse (reserved: {primary['reserved_quantity']})."
        )
        return InventoryCheckResponse(
            found=True,
            sufficient_stock=sufficient,
            compatible=compatible,
            items=items,
            message=msg,
        )

    async def reserve_part(
        self, req: ReservationCreateRequest, technician_id: str
    ) -> ReservationResponse:
        """Atomically reserve inventory with idempotency protection."""
        row = await self.repo.reserve_part_atomic(
            part_id=req.part_id,
            warehouse_location=req.warehouse_location,
            quantity=req.quantity,
            technician_id=technician_id,
            work_order_id=req.work_order_id,
            session_id=req.session_id,
            idempotency_key=req.idempotency_key,
        )
        return ReservationResponse(**row)

    async def release_reservation(
        self, reservation_id: str, technician_id: str
    ) -> ReservationResponse:
        """Atomically release an active reservation back into available stock."""
        row = await self.repo.release_reservation_atomic(
            reservation_id=reservation_id, performed_by=technician_id
        )
        return ReservationResponse(**row)

    async def adjust_stock(
        self, part_id: str, req: StockAdjustmentRequest, technician_id: str
    ) -> InventoryItemResponse:
        """Adjust available inventory stock (lead engineer or admin)."""
        updated = await self.repo.adjust_stock_atomic(
            part_id=part_id,
            delta_available=req.delta_available,
            reason=req.reason,
            performed_by=technician_id,
        )
        return InventoryItemResponse(**updated)

    async def list_transactions(
        self, part_id: str | None = None, limit: int = 50
    ) -> list[InventoryTransactionResponse]:
        rows = await self.repo.list_inventory_transactions(part_id=part_id, limit=limit)
        return [InventoryTransactionResponse(**r) for r in rows]
