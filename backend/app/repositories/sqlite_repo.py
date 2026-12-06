"""Async SQLite repository implementing FieldPulseRepository with exclusive write locks."""

import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import aiosqlite

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.db.sqlite import SQLiteDatabase
from app.repositories.interfaces import compute_next_document_id


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _row_to_technician(row: aiosqlite.Row) -> dict[str, Any]:
    return {
        "technician_id": row["technician_id"],
        "name": row["name"],
        "email": row["email"],
        "password_hash": row["password_hash"],
        "role": row["role"],
        "assigned_hub": row["assigned_hub"],
        "preferred_languages": json.loads(row["preferred_languages_json"]),
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
    }


def _row_to_asset(row: aiosqlite.Row) -> dict[str, Any]:
    return {
        "asset_id": row["asset_id"],
        "rack_id": row["rack_id"],
        "site_hub": row["site_hub"],
        "hardware_model": row["hardware_model"],
        "serial_number": row["serial_number"],
        "status": row["status"],
        "primary_psu_part_id": row["primary_psu_part_id"],
        "metadata": json.loads(row["metadata_json"]),
        "updated_at": row["updated_at"],
    }


def _row_to_inventory(row: aiosqlite.Row) -> dict[str, Any]:
    avail = int(row["available_quantity"])
    min_level = int(row["minimum_stock_level"])
    return {
        "part_id": row["part_id"],
        "part_name": row["part_name"],
        "part_description": row["part_description"],
        "hardware_compatibility": json.loads(row["hardware_compatibility_json"]),
        "warehouse_location": row["warehouse_location"],
        "available_quantity": avail,
        "reserved_quantity": int(row["reserved_quantity"]),
        "minimum_stock_level": min_level,
        "is_low_stock": avail <= min_level,
        "last_updated": row["last_updated"],
    }


def _row_to_reservation(row: aiosqlite.Row) -> dict[str, Any]:
    return dict(row)


def _row_to_audit(row: aiosqlite.Row) -> dict[str, Any]:
    return {
        "audit_id": row["audit_id"],
        "session_id": row["session_id"],
        "technician_id": row["technician_id"],
        "user_query": row["user_query"],
        "detected_language": row["detected_language"],
        "retrieved_documents": json.loads(row["retrieved_documents_json"]),
        "citations": json.loads(row["citations_json"]),
        "tools_invoked": json.loads(row["tools_invoked_json"]),
        "tool_execution_status": row["tool_execution_status"],
        "proposed_operation": (
            json.loads(row["proposed_operation_json"])
            if row["proposed_operation_json"]
            else None
        ),
        "confirmation_status": row["confirmation_status"],
        "final_db_changes": (
            json.loads(row["final_db_changes_json"])
            if row["final_db_changes_json"]
            else None
        ),
        "ai_latency_ms": float(row["ai_latency_ms"] or 0),
        "rag_latency_ms": float(row["rag_latency_ms"] or 0),
        "inventory_latency_ms": float(row["inventory_latency_ms"] or 0),
        "work_order_latency_ms": float(row["work_order_latency_ms"] or 0),
        "total_latency_ms": float(row["total_latency_ms"] or 0),
        "error_details": row["error_details"],
        "audit_hash": row["audit_hash"],
        "previous_hash": row["previous_hash"],
        "created_at": row["created_at"],
    }


def _row_to_pending_action(row: aiosqlite.Row) -> dict[str, Any]:
    return {
        "action_id": row["action_id"],
        "session_id": row["session_id"],
        "technician_id": row["technician_id"],
        "action_type": row["action_type"],
        "payload": json.loads(row["payload_json"]),
        "payload_hash": row["payload_hash"],
        "read_back_summary": row["read_back_summary"],
        "status": row["status"],
        "idempotency_key": row["idempotency_key"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "resolved_at": row["resolved_at"],
        "resolution_source": row["resolution_source"],
    }


class SQLiteRepository:
    """SQLite implementation of FieldPulseRepository."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self.db = db

    # --- Technicians ---
    async def get_technician_by_identifier(self, identifier: str) -> dict[str, Any] | None:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                """
                SELECT * FROM technicians
                WHERE LOWER(technician_id) = LOWER(?) OR LOWER(email) = LOWER(?)
                LIMIT 1
                """,
                (identifier.strip(), identifier.strip()),
            )
            row = await cur.fetchone()
            return _row_to_technician(row) if row else None

    async def get_technician(self, technician_id: str) -> dict[str, Any] | None:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM technicians WHERE technician_id = ?", (technician_id,)
            )
            row = await cur.fetchone()
            return _row_to_technician(row) if row else None

    async def list_technicians(self) -> list[dict[str, Any]]:
        async with self.db.connection() as conn:
            cur = await conn.execute("SELECT * FROM technicians ORDER BY technician_id")
            return [_row_to_technician(r) for r in await cur.fetchall()]

    async def upsert_technician(self, record: dict[str, Any]) -> None:
        async with self.db.write_transaction() as conn:
            await conn.execute(
                """
                INSERT INTO technicians (
                    technician_id, name, email, password_hash, role, assigned_hub,
                    preferred_languages_json, is_active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(technician_id) DO UPDATE SET
                    name = excluded.name,
                    role = excluded.role,
                    assigned_hub = excluded.assigned_hub,
                    preferred_languages_json = excluded.preferred_languages_json,
                    is_active = excluded.is_active
                """,
                (
                    record["technician_id"],
                    record["name"],
                    record["email"],
                    record["password_hash"],
                    record["role"],
                    record["assigned_hub"],
                    json.dumps(record.get("preferred_languages", ["English"])),
                    1 if record.get("is_active", True) else 0,
                    record.get("created_at") or _now_iso(),
                ),
            )

    # --- Assets ---
    async def list_assets(
        self, rack_id: str | None = None, site_hub: str | None = None
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if rack_id:
            clauses.append("LOWER(rack_id) = LOWER(?)")
            params.append(rack_id)
        if site_hub:
            clauses.append("LOWER(site_hub) = LOWER(?)")
            params.append(site_hub)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with self.db.connection() as conn:
            cur = await conn.execute(f"SELECT * FROM assets {where} ORDER BY rack_id", params)
            return [_row_to_asset(r) for r in await cur.fetchall()]

    async def get_asset(self, asset_id_or_rack: str) -> dict[str, Any] | None:
        needle = asset_id_or_rack.strip()
        async with self.db.connection() as conn:
            cur = await conn.execute(
                """
                SELECT * FROM assets
                WHERE LOWER(asset_id) = LOWER(?) OR LOWER(rack_id) = LOWER(?)
                LIMIT 1
                """,
                (needle, needle),
            )
            row = await cur.fetchone()
            return _row_to_asset(row) if row else None

    async def upsert_asset(self, record: dict[str, Any]) -> None:
        async with self.db.write_transaction() as conn:
            await conn.execute(
                """
                INSERT INTO assets (
                    asset_id, rack_id, site_hub, hardware_model, serial_number,
                    status, primary_psu_part_id, metadata_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(asset_id) DO UPDATE SET
                    rack_id = excluded.rack_id,
                    site_hub = excluded.site_hub,
                    hardware_model = excluded.hardware_model,
                    status = excluded.status,
                    primary_psu_part_id = excluded.primary_psu_part_id,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                (
                    record["asset_id"],
                    record["rack_id"],
                    record["site_hub"],
                    record["hardware_model"],
                    record["serial_number"],
                    record.get("status", "operational"),
                    record.get("primary_psu_part_id"),
                    json.dumps(record.get("metadata", {})),
                    record.get("updated_at") or _now_iso(),
                ),
            )

    # --- Inventory ---
    async def list_inventory(
        self, warehouse: str | None = None, low_stock_only: bool = False
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if warehouse:
            clauses.append("LOWER(warehouse_location) = LOWER(?)")
            params.append(warehouse)
        if low_stock_only:
            clauses.append("available_quantity <= minimum_stock_level")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with self.db.connection() as conn:
            cur = await conn.execute(
                f"SELECT * FROM inventory {where} ORDER BY part_id", params
            )
            return [_row_to_inventory(r) for r in await cur.fetchall()]

    async def get_inventory_item(self, part_id: str) -> dict[str, Any] | None:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM inventory WHERE LOWER(part_id) = LOWER(?)", (part_id.strip(),)
            )
            row = await cur.fetchone()
            return _row_to_inventory(row) if row else None

    async def upsert_inventory_item(self, record: dict[str, Any]) -> None:
        async with self.db.write_transaction() as conn:
            await conn.execute(
                """
                INSERT INTO inventory (
                    part_id, part_name, part_description, hardware_compatibility_json,
                    warehouse_location, available_quantity, reserved_quantity,
                    minimum_stock_level, last_updated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(part_id) DO NOTHING
                """,
                (
                    record["part_id"],
                    record["part_name"],
                    record["part_description"],
                    json.dumps(record.get("hardware_compatibility", [])),
                    record["warehouse_location"],
                    int(record["available_quantity"]),
                    int(record.get("reserved_quantity", 0)),
                    int(record.get("minimum_stock_level", 1)),
                    record.get("last_updated") or _now_iso(),
                ),
            )

    async def list_inventory_transactions(
        self, part_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        async with self.db.connection() as conn:
            if part_id:
                cur = await conn.execute(
                    """
                    SELECT * FROM inventory_transactions
                    WHERE LOWER(part_id) = LOWER(?)
                    ORDER BY created_at DESC LIMIT ?
                    """,
                    (part_id, limit),
                )
            else:
                cur = await conn.execute(
                    "SELECT * FROM inventory_transactions ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                )
            return [dict(r) for r in await cur.fetchall()]

    async def adjust_stock_atomic(
        self, part_id: str, delta_available: int, reason: str, performed_by: str
    ) -> dict[str, Any]:
        now = _now_iso()
        async with self.db.write_transaction() as conn:
            cur = await conn.execute(
                "SELECT * FROM inventory WHERE LOWER(part_id) = LOWER(?)", (part_id,)
            )
            row = await cur.fetchone()
            if not row:
                raise NotFoundError("InventoryPart", part_id)
            new_avail = int(row["available_quantity"]) + delta_available
            if new_avail < 0:
                raise ValidationAppError("Available quantity cannot drop below zero")
            await conn.execute(
                "UPDATE inventory SET available_quantity = ?, last_updated = ? WHERE part_id = ?",
                (new_avail, now, row["part_id"]),
            )
            await conn.execute(
                """
                INSERT INTO inventory_transactions (
                    transaction_id, part_id, warehouse_location, delta_available,
                    delta_reserved, reason, reference_id, performed_by, created_at
                ) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?)
                """,
                (
                    f"TX-{uuid.uuid4().hex[:10].upper()}",
                    row["part_id"],
                    row["warehouse_location"],
                    delta_available,
                    reason,
                    f"ADJ-{uuid.uuid4().hex[:6].upper()}",
                    performed_by,
                    now,
                ),
            )
            updated = await conn.execute(
                "SELECT * FROM inventory WHERE part_id = ?", (row["part_id"],)
            )
            return _row_to_inventory(await updated.fetchone())

    async def _reserve_in_tx(
        self,
        conn: aiosqlite.Connection,
        part_id: str,
        warehouse_location: str,
        quantity: int,
        technician_id: str,
        work_order_id: str | None,
        session_id: str | None,
        idempotency_key: str,
    ) -> dict[str, Any]:
        existing = await conn.execute(
            "SELECT * FROM inventory_reservations WHERE idempotency_key = ?",
            (idempotency_key,),
        )
        existing_row = await existing.fetchone()
        if existing_row:
            return _row_to_reservation(existing_row)

        part_cur = await conn.execute(
            "SELECT * FROM inventory WHERE LOWER(part_id) = LOWER(?)", (part_id,)
        )
        part_row = await part_cur.fetchone()
        if not part_row:
            raise NotFoundError("InventoryPart", part_id)
        if part_row["warehouse_location"].lower() != warehouse_location.lower():
            raise ValidationAppError(
                f"Part {part_row['part_id']} is located at {part_row['warehouse_location']}, "
                f"not {warehouse_location}"
            )
        avail = int(part_row["available_quantity"])
        if avail < quantity:
            raise ConflictError(
                f"Insufficient stock for {part_row['part_id']}: "
                f"requested {quantity}, available {avail}"
            )

        now = _now_iso()
        reservation_id = f"RES-{uuid.uuid4().hex[:8].upper()}"
        await conn.execute(
            """
            UPDATE inventory
            SET available_quantity = available_quantity - ?,
                reserved_quantity = reserved_quantity + ?,
                last_updated = ?
            WHERE part_id = ?
            """,
            (quantity, quantity, now, part_row["part_id"]),
        )
        await conn.execute(
            """
            INSERT INTO inventory_reservations (
                reservation_id, part_id, warehouse_location, quantity, technician_id,
                work_order_id, session_id, status, idempotency_key, created_at, released_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, NULL)
            """,
            (
                reservation_id,
                part_row["part_id"],
                part_row["warehouse_location"],
                quantity,
                technician_id,
                work_order_id,
                session_id,
                idempotency_key,
                now,
            ),
        )
        await conn.execute(
            """
            INSERT INTO inventory_transactions (
                transaction_id, part_id, warehouse_location, delta_available,
                delta_reserved, reason, reference_id, performed_by, created_at
            ) VALUES (?, ?, ?, ?, ?, 'reservation', ?, ?, ?)
            """,
            (
                f"TX-{uuid.uuid4().hex[:10].upper()}",
                part_row["part_id"],
                part_row["warehouse_location"],
                -quantity,
                quantity,
                reservation_id,
                technician_id,
                now,
            ),
        )
        res_cur = await conn.execute(
            "SELECT * FROM inventory_reservations WHERE reservation_id = ?", (reservation_id,)
        )
        return _row_to_reservation(await res_cur.fetchone())

    async def reserve_part_atomic(
        self,
        part_id: str,
        warehouse_location: str,
        quantity: int,
        technician_id: str,
        work_order_id: str | None,
        session_id: str | None,
        idempotency_key: str,
    ) -> dict[str, Any]:
        async with self.db.write_transaction() as conn:
            return await self._reserve_in_tx(
                conn,
                part_id,
                warehouse_location,
                quantity,
                technician_id,
                work_order_id,
                session_id,
                idempotency_key,
            )

    async def release_reservation_atomic(
        self, reservation_id: str, performed_by: str
    ) -> dict[str, Any]:
        now = _now_iso()
        async with self.db.write_transaction() as conn:
            cur = await conn.execute(
                "SELECT * FROM inventory_reservations WHERE reservation_id = ?",
                (reservation_id,),
            )
            row = await cur.fetchone()
            if not row:
                raise NotFoundError("Reservation", reservation_id)
            if row["status"] != "active":
                raise ConflictError(f"Reservation {reservation_id} is already {row['status']}")

            qty = int(row["quantity"])
            await conn.execute(
                """
                UPDATE inventory
                SET available_quantity = available_quantity + ?,
                    reserved_quantity = MAX(0, reserved_quantity - ?),
                    last_updated = ?
                WHERE part_id = ?
                """,
                (qty, qty, now, row["part_id"]),
            )
            await conn.execute(
                """
                UPDATE inventory_reservations
                SET status = 'released', released_at = ?
                WHERE reservation_id = ?
                """,
                (now, reservation_id),
            )
            await conn.execute(
                """
                INSERT INTO inventory_transactions (
                    transaction_id, part_id, warehouse_location, delta_available,
                    delta_reserved, reason, reference_id, performed_by, created_at
                ) VALUES (?, ?, ?, ?, ?, 'release', ?, ?, ?)
                """,
                (
                    f"TX-{uuid.uuid4().hex[:10].upper()}",
                    row["part_id"],
                    row["warehouse_location"],
                    qty,
                    -qty,
                    reservation_id,
                    performed_by,
                    now,
                ),
            )
            updated = await conn.execute(
                "SELECT * FROM inventory_reservations WHERE reservation_id = ?",
                (reservation_id,),
            )
            return _row_to_reservation(await updated.fetchone())

    # --- Work Orders ---
    async def list_work_orders(
        self, status: str | None = None, technician_id: str | None = None
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if technician_id:
            clauses.append("technician_id = ?")
            params.append(technician_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with self.db.connection() as conn:
            cur = await conn.execute(
                f"SELECT * FROM work_orders {where} ORDER BY created_at DESC", params
            )
            return [dict(r) for r in await cur.fetchall()]

    async def get_work_order(self, work_order_id: str) -> dict[str, Any] | None:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM work_orders WHERE work_order_id = ?", (work_order_id,)
            )
            row = await cur.fetchone()
            return dict(row) if row else None

    async def create_work_order_atomic(self, record: dict[str, Any]) -> dict[str, Any]:
        async with self.db.write_transaction() as conn:
            existing = await conn.execute(
                "SELECT * FROM work_orders WHERE idempotency_key = ?",
                (record["idempotency_key"],),
            )
            existing_row = await existing.fetchone()
            if existing_row:
                return dict(existing_row)

            await conn.execute(
                """
                INSERT INTO work_orders (
                    work_order_id, technician_id, incident_id, rack_id, asset_id,
                    issue_description, diagnosed_issue, recommended_action,
                    required_spare_part, quantity, warehouse, status,
                    created_at, confirmation_timestamp, audit_reference, idempotency_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["work_order_id"],
                    record["technician_id"],
                    record.get("incident_id"),
                    record["rack_id"],
                    record["asset_id"],
                    record["issue_description"],
                    record["diagnosed_issue"],
                    record["recommended_action"],
                    record["required_spare_part"],
                    int(record["quantity"]),
                    record["warehouse"],
                    record.get("status", "open"),
                    record["created_at"],
                    record.get("confirmation_timestamp"),
                    record["audit_reference"],
                    record["idempotency_key"],
                ),
            )
            cur = await conn.execute(
                "SELECT * FROM work_orders WHERE work_order_id = ?",
                (record["work_order_id"],),
            )
            return dict(await cur.fetchone())

    async def update_work_order(
        self, work_order_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        allowed = {"status", "technician_id", "recommended_action", "audit_reference"}
        filtered = {k: v for k, v in updates.items() if k in allowed and v is not None}
        if not filtered:
            existing = await self.get_work_order(work_order_id)
            if not existing:
                raise NotFoundError("WorkOrder", work_order_id)
            return existing

        assignments = ", ".join(f"{col} = ?" for col in filtered)
        params = [*filtered.values(), work_order_id]
        async with self.db.write_transaction() as conn:
            cur = await conn.execute(
                f"UPDATE work_orders SET {assignments} WHERE work_order_id = ?", params
            )
            if cur.rowcount == 0:
                raise NotFoundError("WorkOrder", work_order_id)
            sel = await conn.execute(
                "SELECT * FROM work_orders WHERE work_order_id = ?", (work_order_id,)
            )
            return dict(await sel.fetchone())

    async def execute_work_order_and_reservation_atomic(
        self,
        work_order: dict[str, Any],
        idempotency_key: str,
        technician_id: str,
        session_id: str | None,
    ) -> dict[str, Any]:
        """Atomically create a work order AND reserve the required spare part."""
        async with self.db.write_transaction() as conn:
            existing_wo = await conn.execute(
                "SELECT * FROM work_orders WHERE idempotency_key = ?", (idempotency_key,)
            )
            existing_wo_row = await existing_wo.fetchone()
            existing_res = await conn.execute(
                "SELECT * FROM inventory_reservations WHERE idempotency_key = ?",
                (f"res:{idempotency_key}",),
            )
            existing_res_row = await existing_res.fetchone()
            if existing_wo_row and existing_res_row:
                return {
                    "work_order": dict(existing_wo_row),
                    "reservation": _row_to_reservation(existing_res_row),
                }

            reservation = await self._reserve_in_tx(
                conn=conn,
                part_id=work_order["required_spare_part"],
                warehouse_location=work_order["warehouse"],
                quantity=int(work_order["quantity"]),
                technician_id=technician_id,
                work_order_id=work_order["work_order_id"],
                session_id=session_id,
                idempotency_key=f"res:{idempotency_key}",
            )

            await conn.execute(
                """
                INSERT INTO work_orders (
                    work_order_id, technician_id, incident_id, rack_id, asset_id,
                    issue_description, diagnosed_issue, recommended_action,
                    required_spare_part, quantity, warehouse, status,
                    created_at, confirmation_timestamp, audit_reference, idempotency_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    work_order["work_order_id"],
                    work_order["technician_id"],
                    work_order.get("incident_id"),
                    work_order["rack_id"],
                    work_order["asset_id"],
                    work_order["issue_description"],
                    work_order["diagnosed_issue"],
                    work_order["recommended_action"],
                    work_order["required_spare_part"],
                    int(work_order["quantity"]),
                    work_order["warehouse"],
                    work_order.get("status", "open"),
                    work_order["created_at"],
                    work_order.get("confirmation_timestamp"),
                    work_order["audit_reference"],
                    idempotency_key,
                ),
            )
            wo_cur = await conn.execute(
                "SELECT * FROM work_orders WHERE work_order_id = ?",
                (work_order["work_order_id"],),
            )
            return {"work_order": dict(await wo_cur.fetchone()), "reservation": reservation}

    # --- Incidents & Knowledge ---
    async def list_incidents(self, limit: int = 50) -> list[dict[str, Any]]:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM incident_tickets ORDER BY created_at DESC LIMIT ?", (limit,)
            )
            return [dict(r) for r in await cur.fetchall()]

    async def upsert_incident(self, record: dict[str, Any]) -> None:
        async with self.db.write_transaction() as conn:
            await conn.execute(
                """
                INSERT INTO incident_tickets (
                    incident_id, rack_id, hardware_model, symptom, root_cause,
                    resolution_steps, replaced_part_id, resolution_time_minutes,
                    source_system, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(incident_id) DO UPDATE SET
                    symptom = excluded.symptom,
                    root_cause = excluded.root_cause,
                    resolution_steps = excluded.resolution_steps
                """,
                (
                    record["incident_id"],
                    record.get("rack_id"),
                    record["hardware_model"],
                    record["symptom"],
                    record["root_cause"],
                    record["resolution_steps"],
                    record.get("replaced_part_id"),
                    record.get("resolution_time_minutes"),
                    record["source_system"],
                    record.get("created_at") or _now_iso(),
                ),
            )

    async def list_knowledge_documents(self) -> list[dict[str, Any]]:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM knowledge_documents ORDER BY created_at DESC"
            )
            rows = []
            for r in await cur.fetchall():
                d = dict(r)
                d["is_demo_seeded"] = bool(d["is_demo_seeded"])
                rows.append(d)
            return rows

    async def get_knowledge_document(self, document_id: str) -> dict[str, Any] | None:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM knowledge_documents WHERE document_id = ?", (document_id,)
            )
            row = await cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["is_demo_seeded"] = bool(d["is_demo_seeded"])
            return d

    async def list_knowledge_chunks(
        self, document_id: str | None = None
    ) -> list[dict[str, Any]]:
        async with self.db.connection() as conn:
            if document_id:
                cur = await conn.execute(
                    "SELECT * FROM knowledge_chunks WHERE document_id = ? ORDER BY page_number",
                    (document_id,),
                )
            else:
                cur = await conn.execute(
                    "SELECT * FROM knowledge_chunks ORDER BY document_id, page_number"
                )
            results = []
            for r in await cur.fetchall():
                item = dict(r)
                item["keywords"] = json.loads(item.pop("keywords_json"))
                results.append(item)
            return results

    async def _insert_knowledge_document_and_chunks(
        self,
        conn: aiosqlite.Connection,
        doc: dict[str, Any],
        chunks: list[dict[str, Any]],
    ) -> None:
        try:
            await conn.execute(
                """
                INSERT INTO knowledge_documents (
                    document_id, document_name, title, category, file_path, mime_type,
                    file_size_bytes, total_pages, storage_uri, is_demo_seeded,
                    uploaded_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc["document_id"],
                    doc["document_name"],
                    doc["title"],
                    doc["category"],
                    doc["file_path"],
                    doc["mime_type"],
                    int(doc["file_size_bytes"]),
                    int(doc["total_pages"]),
                    doc["storage_uri"],
                    1 if doc.get("is_demo_seeded", False) else 0,
                    doc["uploaded_by"],
                    doc.get("created_at") or _now_iso(),
                ),
            )
        except aiosqlite.IntegrityError as exc:
            raise ConflictError(
                f"Knowledge document '{doc['document_id']}' already exists"
            ) from exc

        for chunk in chunks:
            try:
                await conn.execute(
                    """
                    INSERT INTO knowledge_chunks (
                        chunk_id, document_id, document_name, page_number,
                        section_title, content, keywords_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        chunk["chunk_id"],
                        doc["document_id"],
                        doc["document_name"],
                        int(chunk["page_number"]),
                        chunk["section_title"],
                        chunk["content"],
                        json.dumps(chunk.get("keywords", [])),
                    ),
                )
            except aiosqlite.IntegrityError as exc:
                raise ConflictError(
                    f"Knowledge chunk '{chunk['chunk_id']}' already exists"
                ) from exc

    async def create_knowledge_document(
        self, doc: dict[str, Any], chunks: list[dict[str, Any]]
    ) -> None:
        """Insert a new knowledge document and chunks without overwriting existing records."""
        async with self.db.write_transaction() as conn:
            await self._insert_knowledge_document_and_chunks(conn, doc, chunks)

    async def create_knowledge_document_sequential(
        self,
        prefix: str,
        initial_number: int,
        build_bundle: Callable[[str], tuple[dict[str, Any], list[dict[str, Any]]]],
    ) -> dict[str, Any]:
        """Atomically allocate the next prefix-scoped ID and insert the document."""
        async with self.db.write_transaction() as conn:
            cur = await conn.execute(
                "SELECT document_id FROM knowledge_documents WHERE document_id LIKE ?",
                (f"{prefix}-%",),
            )
            existing_ids = [str(r["document_id"]) for r in await cur.fetchall()]
            doc_id = compute_next_document_id(existing_ids, prefix, initial_number)
            doc, chunks = build_bundle(doc_id)
            await self._insert_knowledge_document_and_chunks(conn, doc, chunks)
            return doc

    async def delete_knowledge_document(self, document_id: str) -> None:
        """Delete a knowledge document and cascade-delete its chunks."""
        async with self.db.write_transaction() as conn:
            await conn.execute(
                "DELETE FROM knowledge_documents WHERE document_id = ?",
                (document_id,),
            )

    async def upsert_knowledge_document(
        self, doc: dict[str, Any], chunks: list[dict[str, Any]]
    ) -> None:
        async with self.db.write_transaction() as conn:
            await conn.execute(
                """
                INSERT INTO knowledge_documents (
                    document_id, document_name, title, category, file_path, mime_type,
                    file_size_bytes, total_pages, storage_uri, is_demo_seeded,
                    uploaded_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    total_pages = excluded.total_pages,
                    file_size_bytes = excluded.file_size_bytes
                """,
                (
                    doc["document_id"],
                    doc["document_name"],
                    doc["title"],
                    doc["category"],
                    doc["file_path"],
                    doc["mime_type"],
                    int(doc["file_size_bytes"]),
                    int(doc["total_pages"]),
                    doc["storage_uri"],
                    1 if doc.get("is_demo_seeded", False) else 0,
                    doc["uploaded_by"],
                    doc.get("created_at") or _now_iso(),
                ),
            )
            await conn.execute(
                "DELETE FROM knowledge_chunks WHERE document_id = ?", (doc["document_id"],)
            )
            for chunk in chunks:
                await conn.execute(
                    """
                    INSERT INTO knowledge_chunks (
                        chunk_id, document_id, document_name, page_number,
                        section_title, content, keywords_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        chunk["chunk_id"],
                        doc["document_id"],
                        doc["document_name"],
                        int(chunk["page_number"]),
                        chunk["section_title"],
                        chunk["content"],
                        json.dumps(chunk.get("keywords", [])),
                    ),
                )

    # --- Voice Sessions & Messages ---
    async def upsert_voice_session(self, record: dict[str, Any]) -> None:
        # Update only keys explicitly supplied in `record` so omitted fields are preserved
        # while explicit None values clear nullable columns (matching Firestore merge=True).
        updatable_cols = (
            "status",
            "ui_state",
            "detected_language",
            "active_asset_id",
            "active_rack_id",
            "resumption_handle",
            "started_at",
            "ended_at",
        )
        update_clauses = [f"{col} = excluded.{col}" for col in updatable_cols if col in record]
        conflict_action = (
            f"DO UPDATE SET {', '.join(update_clauses)}" if update_clauses else "DO NOTHING"
        )

        async with self.db.write_transaction() as conn:
            await conn.execute(
                f"""
                INSERT INTO voice_sessions (
                    session_id, technician_id, status, ui_state, detected_language,
                    active_asset_id, active_rack_id, resumption_handle, started_at, ended_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) {conflict_action}
                """,
                (
                    record["session_id"],
                    record["technician_id"],
                    record.get("status", "active"),
                    record.get("ui_state", "listening"),
                    record.get("detected_language", "Hinglish"),
                    record.get("active_asset_id"),
                    record.get("active_rack_id"),
                    record.get("resumption_handle"),
                    record.get("started_at") or _now_iso(),
                    record.get("ended_at"),
                ),
            )

    async def get_voice_session(self, session_id: str) -> dict[str, Any] | None:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM voice_sessions WHERE session_id = ?", (session_id,)
            )
            row = await cur.fetchone()
            return dict(row) if row else None

    async def list_voice_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM voice_sessions ORDER BY started_at DESC LIMIT ?", (limit,)
            )
            return [dict(r) for r in await cur.fetchall()]

    async def append_conversation_message(self, record: dict[str, Any]) -> None:
        async with self.db.write_transaction() as conn:
            await conn.execute(
                """
                INSERT INTO conversation_messages (
                    message_id, session_id, speaker, text, language,
                    was_interrupted, is_read_back, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.get("message_id") or f"MSG-{uuid.uuid4().hex[:10]}",
                    record["session_id"],
                    record["speaker"],
                    record["text"],
                    record.get("language", "Hinglish"),
                    1 if record.get("was_interrupted", False) else 0,
                    1 if record.get("is_read_back", False) else 0,
                    record.get("timestamp") or _now_iso(),
                ),
            )

    async def list_conversation_messages(self, session_id: str) -> list[dict[str, Any]]:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                """
                SELECT * FROM conversation_messages
                WHERE session_id = ?
                ORDER BY timestamp ASC
                """,
                (session_id,),
            )
            rows = []
            for r in await cur.fetchall():
                item = dict(r)
                item["was_interrupted"] = bool(item["was_interrupted"])
                item["is_read_back"] = bool(item["is_read_back"])
                rows.append(item)
            return rows

    # --- Pending Actions (Safety Gate) ---
    async def create_pending_action(self, record: dict[str, Any]) -> dict[str, Any]:
        async with self.db.write_transaction() as conn:
            await conn.execute(
                """
                INSERT INTO pending_actions (
                    action_id, session_id, technician_id, action_type, payload_json,
                    payload_hash, read_back_summary, status, idempotency_key,
                    created_at, expires_at, resolved_at, resolution_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
                """,
                (
                    record["action_id"],
                    record["session_id"],
                    record["technician_id"],
                    record["action_type"],
                    json.dumps(record["payload"], sort_keys=True),
                    record["payload_hash"],
                    record["read_back_summary"],
                    record.get("status", "PENDING"),
                    record["idempotency_key"],
                    record["created_at"],
                    record["expires_at"],
                ),
            )
            cur = await conn.execute(
                "SELECT * FROM pending_actions WHERE action_id = ?", (record["action_id"],)
            )
            return _row_to_pending_action(await cur.fetchone())

    async def get_pending_action(self, action_id: str) -> dict[str, Any] | None:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM pending_actions WHERE action_id = ?", (action_id,)
            )
            row = await cur.fetchone()
            return _row_to_pending_action(row) if row else None

    async def list_pending_actions(
        self, session_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with self.db.connection() as conn:
            cur = await conn.execute(
                f"SELECT * FROM pending_actions {where} ORDER BY created_at DESC", params
            )
            return [_row_to_pending_action(r) for r in await cur.fetchall()]

    async def update_pending_action_status(
        self,
        action_id: str,
        status: str,
        resolved_at: str | None = None,
        resolution_source: str | None = None,
    ) -> dict[str, Any]:
        async with self.db.write_transaction() as conn:
            cur = await conn.execute(
                """
                UPDATE pending_actions
                SET status = ?, resolved_at = ?, resolution_source = ?
                WHERE action_id = ?
                """,
                (status, resolved_at, resolution_source, action_id),
            )
            if cur.rowcount == 0:
                raise NotFoundError("PendingAction", action_id)
            sel = await conn.execute(
                "SELECT * FROM pending_actions WHERE action_id = ?", (action_id,)
            )
            return _row_to_pending_action(await sel.fetchone())

    async def supersede_pending_actions_for_session(self, session_id: str) -> int:
        now = _now_iso()
        async with self.db.write_transaction() as conn:
            cur = await conn.execute(
                """
                UPDATE pending_actions
                SET status = 'SUPERSEDED', resolved_at = ?, resolution_source = 'interruption'
                WHERE session_id = ? AND status = 'PENDING'
                """,
                (now, session_id),
            )
            return int(cur.rowcount)

    # --- Audit Logs ---
    async def get_latest_audit_hash(self) -> str:
        async with self.db.connection() as conn:
            cur = await conn.execute(
                "SELECT audit_hash FROM audit_logs ORDER BY created_at DESC LIMIT 1"
            )
            row = await cur.fetchone()
            return str(row["audit_hash"]) if row else "0" * 64

    async def append_audit_log(self, record: dict[str, Any]) -> dict[str, Any]:
        async with self.db.write_transaction() as conn:
            await conn.execute(
                """
                INSERT INTO audit_logs (
                    audit_id, session_id, technician_id, user_query, detected_language,
                    retrieved_documents_json, citations_json, tools_invoked_json,
                    tool_execution_status, proposed_operation_json, confirmation_status,
                    final_db_changes_json, ai_latency_ms, rag_latency_ms,
                    inventory_latency_ms, work_order_latency_ms, total_latency_ms,
                    error_details, audit_hash, previous_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["audit_id"],
                    record.get("session_id"),
                    record["technician_id"],
                    record.get("user_query"),
                    record.get("detected_language"),
                    json.dumps(record.get("retrieved_documents", [])),
                    json.dumps(record.get("citations", [])),
                    json.dumps(record.get("tools_invoked", [])),
                    record["tool_execution_status"],
                    (
                        json.dumps(record["proposed_operation"])
                        if record.get("proposed_operation") is not None
                        else None
                    ),
                    record["confirmation_status"],
                    (
                        json.dumps(record["final_db_changes"])
                        if record.get("final_db_changes") is not None
                        else None
                    ),
                    float(record.get("ai_latency_ms", 0)),
                    float(record.get("rag_latency_ms", 0)),
                    float(record.get("inventory_latency_ms", 0)),
                    float(record.get("work_order_latency_ms", 0)),
                    float(record.get("total_latency_ms", 0)),
                    record.get("error_details"),
                    record["audit_hash"],
                    record["previous_hash"],
                    record["created_at"],
                ),
            )
            cur = await conn.execute(
                "SELECT * FROM audit_logs WHERE audit_id = ?", (record["audit_id"],)
            )
            return _row_to_audit(await cur.fetchone())

    async def list_audit_logs(
        self, session_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        async with self.db.connection() as conn:
            if session_id:
                cur = await conn.execute(
                    """
                    SELECT * FROM audit_logs
                    WHERE session_id = ?
                    ORDER BY created_at DESC LIMIT ?
                    """,
                    (session_id, limit),
                )
            else:
                cur = await conn.execute(
                    "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ?", (limit,)
                )
            return [_row_to_audit(r) for r in await cur.fetchall()]
