"""Spare-part inventory management and compatibility service."""

import csv
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import UTC, datetime

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.inventory import (
    ErpSyncRequest,
    InventoryCheckRequest,
    InventoryCheckResponse,
    InventoryCreateRequest,
    InventoryImportResponse,
    InventoryItemResponse,
    InventoryReportResponse,
    InventoryTransactionResponse,
    ReservationCreateRequest,
    ReservationResponse,
    StockAdjustmentRequest,
    WarehouseSummaryItem,
)

_COL_REF_RE = re.compile(r"^([A-Za-z]+)")


def _col_letters_to_index(cell_ref: str) -> int:
    match = _COL_REF_RE.match(cell_ref or "")
    if not match:
        return 0
    idx = 0
    for ch in match.group(1).upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _parse_xlsx_rows(content: bytes) -> list[dict[str, str]]:
    """Parse the first worksheet of an OpenXML (.xlsx) workbook using stdlib zipfile + XML."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise ValidationAppError("Invalid .xlsx workbook archive") from exc

    shared_strings: list[str] = []
    if "xl/sharedStrings.xml" in zf.namelist():
        ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
        for si in ss_root.iter():
            if si.tag.endswith("}si") or si.tag == "si":
                text_parts = [
                    t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"
                ]
                shared_strings.append("".join(text_parts))

    sheet_names = sorted(
        n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
    )
    if not sheet_names:
        raise ValidationAppError("No worksheet found in .xlsx file")

    ws_root = ET.fromstring(zf.read(sheet_names[0]))
    raw_rows: list[list[str]] = []
    for row_el in ws_root.iter():
        if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
            continue
        cells: dict[int, str] = {}
        next_idx = 0
        for c_el in row_el:
            if not (c_el.tag.endswith("}c") or c_el.tag == "c"):
                continue
            ref = c_el.attrib.get("r", "")
            col_idx = _col_letters_to_index(ref) if ref else next_idx
            next_idx = col_idx + 1
            ctype = c_el.attrib.get("t", "")
            val = ""
            if ctype == "inlineStr":
                val = "".join(
                    t.text or "" for t in c_el.iter() if t.tag.endswith("}t") or t.tag == "t"
                )
            else:
                v_el = next((ch for ch in c_el if ch.tag.endswith("}v") or ch.tag == "v"), None)
                if v_el is not None and v_el.text is not None:
                    raw_val = v_el.text.strip()
                    if ctype == "s" and raw_val.isdigit():
                        ss_i = int(raw_val)
                        val = shared_strings[ss_i] if ss_i < len(shared_strings) else raw_val
                    else:
                        val = raw_val
            cells[col_idx] = val.strip()
        if cells:
            max_i = max(cells.keys())
            raw_rows.append([cells.get(i, "") for i in range(max_i + 1)])

    if len(raw_rows) < 2:
        return []
    headers = [h.strip().lower() for h in raw_rows[0]]
    records: list[dict[str, str]] = []
    for row_vals in raw_rows[1:]:
        if not any(v.strip() for v in row_vals):
            continue
        records.append(
            {
                headers[i]: row_vals[i].strip() if i < len(row_vals) else ""
                for i in range(len(headers))
                if headers[i]
            }
        )
    return records


def _parse_spreadsheet_rows(filename: str, content: bytes) -> list[dict[str, str]]:
    """Parse CSV or XLSX spreadsheet bytes into normalized row dicts."""
    lower = filename.lower()
    if lower.endswith(".xlsx"):
        return _parse_xlsx_rows(content)
    if lower.endswith(".csv") or lower.endswith(".tsv"):
        text = content.decode("utf-8-sig", errors="replace")
        delim = "\t" if lower.endswith(".tsv") else ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        rows: list[dict[str, str]] = []
        for r in reader:
            cleaned = {
                str(k).strip().lower(): (str(v).strip() if v is not None else "")
                for k, v in r.items()
                if k is not None
            }
            if any(cleaned.values()):
                rows.append(cleaned)
        return rows
    raise ValidationAppError("Unsupported spreadsheet format. Upload a .csv or .xlsx file.")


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

    async def create_part(
        self, req: InventoryCreateRequest, technician_id: str
    ) -> InventoryItemResponse:
        """Onboard a new spare part SKU and record initial stock delivery history."""
        part_id = req.part_id.strip().upper()
        if await self.repo.get_inventory_item(part_id):
            raise ConflictError(f"Spare part '{part_id}' already exists in inventory")

        warehouse = req.warehouse_location.strip().upper()
        now = datetime.now(UTC).isoformat()
        await self.repo.upsert_inventory_item(
            {
                "part_id": part_id,
                "part_name": req.part_name.strip(),
                "part_description": req.part_description.strip() or req.part_name.strip(),
                "hardware_compatibility": req.hardware_compatibility,
                "warehouse_location": warehouse,
                "available_quantity": 0,
                "reserved_quantity": 0,
                "minimum_stock_level": req.minimum_stock_level,
                "last_updated": now,
            }
        )
        if req.available_quantity > 0:
            updated = await self.repo.adjust_stock_atomic(
                part_id=part_id,
                delta_available=req.available_quantity,
                reason=f"[NEW PART DELIVERY] Initial stock received in {warehouse}",
                performed_by=technician_id,
            )
            return InventoryItemResponse(**updated)
        created = await self.repo.get_inventory_item(part_id)
        if not created:
            raise NotFoundError("InventoryPart", part_id)
        return InventoryItemResponse(**created)

    async def adjust_stock(
        self, part_id: str, req: StockAdjustmentRequest, technician_id: str
    ) -> InventoryItemResponse:
        """Adjust available inventory stock (inventory manager, ops manager, or admin)."""
        tag_map = {
            "delivery": "[DELIVERY]",
            "discrepancy": "[DISCREPANCY]",
            "quantity_update": "[UPDATE]",
        }
        prefix = tag_map.get(req.adjustment_type, "[UPDATE]")
        reason = req.reason.strip()
        if not reason.startswith("["):
            reason = f"{prefix} {reason}"
        updated = await self.repo.adjust_stock_atomic(
            part_id=part_id,
            delta_available=req.delta_available,
            reason=reason,
            performed_by=technician_id,
        )
        return InventoryItemResponse(**updated)

    async def get_inventory_report(self) -> InventoryReportResponse:
        """Aggregate cross-warehouse inventory metrics and movement volume for managers/admins."""
        from app.services.agent_service import get_warehouse_city

        items = await self.repo.list_inventory()
        transactions = await self.repo.list_inventory_transactions(limit=200)
        by_wh: dict[str, dict[str, int | str]] = {}
        for item in items:
            wh = str(item["warehouse_location"]).strip().upper()
            bucket = by_wh.setdefault(
                wh,
                {
                    "warehouse": wh,
                    "city": get_warehouse_city(wh) or wh,
                    "total_skus": 0,
                    "available_units": 0,
                    "reserved_units": 0,
                    "low_stock_count": 0,
                },
            )
            bucket["total_skus"] = int(bucket["total_skus"]) + 1
            bucket["available_units"] = int(bucket["available_units"]) + int(
                item["available_quantity"]
            )
            bucket["reserved_units"] = int(bucket["reserved_units"]) + int(
                item["reserved_quantity"]
            )
            if item["is_low_stock"]:
                bucket["low_stock_count"] = int(bucket["low_stock_count"]) + 1

        warehouses = sorted(
            (WarehouseSummaryItem(**row) for row in by_wh.values()),
            key=lambda w: w.warehouse,
        )
        return InventoryReportResponse(
            total_skus=len(items),
            total_available_units=sum(int(i["available_quantity"]) for i in items),
            total_reserved_units=sum(int(i["reserved_quantity"]) for i in items),
            total_low_stock=sum(1 for i in items if i["is_low_stock"]),
            recent_movements_count=len(transactions),
            warehouses=warehouses,
        )

    async def _upsert_or_restock_record(
        self,
        *,
        part_id: str,
        part_name: str,
        part_description: str,
        hardware_compatibility: list[str],
        warehouse_location: str,
        quantity_delta: int,
        minimum_stock_level: int,
        reason: str,
        performed_by: str,
    ) -> tuple[InventoryItemResponse, bool]:
        """Insert a new SKU or apply incoming delivery stock, logging history atomically."""
        clean_id = part_id.strip().upper()
        warehouse = warehouse_location.strip().upper() or "HYD"
        existing = await self.repo.get_inventory_item(clean_id)
        if existing:
            if quantity_delta > 0:
                updated = await self.repo.adjust_stock_atomic(
                    part_id=clean_id,
                    delta_available=quantity_delta,
                    reason=reason,
                    performed_by=performed_by,
                )
                return InventoryItemResponse(**updated), False
            return InventoryItemResponse(**existing), False

        now = datetime.now(UTC).isoformat()
        await self.repo.upsert_inventory_item(
            {
                "part_id": clean_id,
                "part_name": part_name.strip() or clean_id,
                "part_description": part_description.strip() or part_name.strip() or clean_id,
                "hardware_compatibility": hardware_compatibility,
                "warehouse_location": warehouse,
                "available_quantity": 0,
                "reserved_quantity": 0,
                "minimum_stock_level": max(0, int(minimum_stock_level)),
                "last_updated": now,
            }
        )
        if quantity_delta > 0:
            updated = await self.repo.adjust_stock_atomic(
                part_id=clean_id,
                delta_available=quantity_delta,
                reason=reason,
                performed_by=performed_by,
            )
            return InventoryItemResponse(**updated), True
        created = await self.repo.get_inventory_item(clean_id)
        if not created:
            raise NotFoundError("InventoryPart", clean_id)
        return InventoryItemResponse(**created), True

    async def import_spreadsheet(
        self, filename: str, content: bytes, technician_id: str
    ) -> InventoryImportResponse:
        """Bulk import or restock spare parts from a CSV or Excel (.xlsx) spreadsheet."""
        rows = _parse_spreadsheet_rows(filename, content)
        if not rows:
            raise ValidationAppError("Spreadsheet contains no data rows")

        items: list[InventoryItemResponse] = []
        errors: list[str] = []
        created_count = 0
        updated_count = 0

        for idx, row in enumerate(rows, start=2):
            raw_part = row.get("part_id") or row.get("sku") or ""
            if not raw_part:
                errors.append(f"Row {idx}: missing part_id / sku")
                continue
            part_name = row.get("part_name") or row.get("name") or raw_part
            warehouse = (
                row.get("warehouse_location") or row.get("warehouse") or row.get("hub") or "HYD"
            )
            qty_str = row.get("available_quantity") or row.get("quantity") or row.get("qty") or "0"
            min_str = row.get("minimum_stock_level") or row.get("min_stock") or "2"
            try:
                qty = max(0, int(float(qty_str)))
                min_lvl = max(0, int(float(min_str)))
            except ValueError:
                errors.append(f"Row {idx} ({raw_part}): invalid numeric quantity")
                continue
            compat_raw = row.get("hardware_compatibility") or row.get("compatibility") or ""
            compat = [c.strip() for c in compat_raw.replace("|", ",").split(",") if c.strip()]
            desc = row.get("part_description") or row.get("description") or part_name

            item, is_created = await self._upsert_or_restock_record(
                part_id=raw_part,
                part_name=part_name,
                part_description=desc,
                hardware_compatibility=compat,
                warehouse_location=warehouse,
                quantity_delta=qty,
                minimum_stock_level=min_lvl,
                reason=f"[CSV/EXCEL IMPORT] {filename}",
                performed_by=technician_id,
            )
            items.append(item)
            if is_created:
                created_count += 1
            else:
                updated_count += 1

        return InventoryImportResponse(
            source=f"spreadsheet:{filename}",
            imported_count=len(items),
            created_count=created_count,
            updated_count=updated_count,
            errors=errors,
            items=items,
        )

    async def sync_external_erp(
        self, req: ErpSyncRequest, technician_id: str
    ) -> InventoryImportResponse:
        """Synchronize inventory stock from an external ERP / WMS integration feed."""
        batch_label = req.reference_batch_id or req.source_system
        items: list[InventoryItemResponse] = []
        created_count = 0
        updated_count = 0
        for rec in req.records:
            item, is_created = await self._upsert_or_restock_record(
                part_id=rec.part_id,
                part_name=rec.part_name,
                part_description=rec.part_description,
                hardware_compatibility=rec.hardware_compatibility,
                warehouse_location=rec.warehouse_location,
                quantity_delta=rec.quantity_delta,
                minimum_stock_level=rec.minimum_stock_level,
                reason=f"[ERP SYNC: {req.source_system}] Batch {batch_label}",
                performed_by=technician_id,
            )
            items.append(item)
            if is_created:
                created_count += 1
            else:
                updated_count += 1
        return InventoryImportResponse(
            source=f"erp:{req.source_system}",
            imported_count=len(items),
            created_count=created_count,
            updated_count=updated_count,
            errors=[],
            items=items,
        )

    async def list_transactions(
        self, part_id: str | None = None, limit: int = 50
    ) -> list[InventoryTransactionResponse]:
        rows = await self.repo.list_inventory_transactions(part_id=part_id, limit=limit)
        return [InventoryTransactionResponse(**r) for r in rows]
