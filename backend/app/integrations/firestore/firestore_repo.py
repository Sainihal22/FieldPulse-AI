"""Google Cloud Firestore repository adapter (Stage 2 production database)."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.repositories.interfaces import compute_next_document_id


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class FirestoreRepository:
    """Async Firestore implementation matching FieldPulseRepository."""

    def __init__(self, project_id: str, database: str = "(default)") -> None:
        if not project_id:
            raise ValueError("GCP_PROJECT_ID must be configured when DB_BACKEND=firestore")
        self.client = firestore.AsyncClient(project=project_id, database=database)

    async def get_technician_by_identifier(self, identifier: str) -> dict[str, Any] | None:
        doc = await self.client.collection("technicians").document(identifier).get()
        if doc.exists:
            return doc.to_dict()
        query = self.client.collection("technicians").where("email", "==", identifier).limit(1)
        async for item in query.stream():
            return item.to_dict()
        return None

    async def get_technician(self, technician_id: str) -> dict[str, Any] | None:
        doc = await self.client.collection("technicians").document(technician_id).get()
        return doc.to_dict() if doc.exists else None

    async def list_technicians(self) -> list[dict[str, Any]]:
        return [d.to_dict() async for d in self.client.collection("technicians").stream()]

    async def upsert_technician(self, record: dict[str, Any]) -> None:
        await self.client.collection("technicians").document(record["technician_id"]).set(
            record, merge=True
        )

    async def list_assets(
        self, rack_id: str | None = None, site_hub: str | None = None
    ) -> list[dict[str, Any]]:
        ref: Any = self.client.collection("assets")
        if rack_id:
            ref = ref.where("rack_id", "==", rack_id)
        if site_hub:
            ref = ref.where("site_hub", "==", site_hub)
        return [d.to_dict() async for d in ref.stream()]

    async def get_asset(self, asset_id_or_rack: str) -> dict[str, Any] | None:
        doc = await self.client.collection("assets").document(asset_id_or_rack).get()
        if doc.exists:
            return doc.to_dict()
        query = self.client.collection("assets").where("rack_id", "==", asset_id_or_rack).limit(1)
        async for item in query.stream():
            return item.to_dict()
        return None

    async def upsert_asset(self, record: dict[str, Any]) -> None:
        await self.client.collection("assets").document(record["asset_id"]).set(
            record, merge=True
        )

    async def list_inventory(
        self, warehouse: str | None = None, low_stock_only: bool = False
    ) -> list[dict[str, Any]]:
        ref: Any = self.client.collection("inventory")
        if warehouse:
            ref = ref.where("warehouse_location", "==", warehouse)
        items = []
        async for doc in ref.stream():
            data = doc.to_dict()
            data["is_low_stock"] = data["available_quantity"] <= data["minimum_stock_level"]
            if not low_stock_only or data["is_low_stock"]:
                items.append(data)
        return items

    async def get_inventory_item(self, part_id: str) -> dict[str, Any] | None:
        doc = await self.client.collection("inventory").document(part_id).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        data["is_low_stock"] = data["available_quantity"] <= data["minimum_stock_level"]
        return data

    async def upsert_inventory_item(self, record: dict[str, Any]) -> None:
        ref = self.client.collection("inventory").document(record["part_id"])
        snap = await ref.get()
        if not snap.exists:
            await ref.set(record)

    async def list_inventory_transactions(
        self, part_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        ref: Any = self.client.collection("inventory_transactions")
        if part_id:
            ref = ref.where("part_id", "==", part_id)
        ref = ref.order_by("created_at", direction=firestore.Query.DESCENDING).limit(limit)
        return [d.to_dict() async for d in ref.stream()]

    async def adjust_stock_atomic(
        self, part_id: str, delta_available: int, reason: str, performed_by: str
    ) -> dict[str, Any]:
        part_ref = self.client.collection("inventory").document(part_id)
        tx_ref = self.client.collection("inventory_transactions").document(
            f"TX-{uuid.uuid4().hex[:10].upper()}"
        )
        transaction = self.client.transaction()

        @firestore.async_transactional
        async def _run(tx: firestore.AsyncTransaction) -> dict[str, Any]:
            snap = await part_ref.get(transaction=tx)
            if not snap.exists:
                raise NotFoundError("InventoryPart", part_id)
            data = snap.to_dict()
            new_avail = int(data["available_quantity"]) + delta_available
            if new_avail < 0:
                raise ValidationAppError("Available quantity cannot drop below zero")
            now = _now_iso()
            tx.update(part_ref, {"available_quantity": new_avail, "last_updated": now})
            tx.set(
                tx_ref,
                {
                    "transaction_id": tx_ref.id,
                    "part_id": part_id,
                    "warehouse_location": data["warehouse_location"],
                    "delta_available": delta_available,
                    "delta_reserved": 0,
                    "reason": reason,
                    "reference_id": f"ADJ-{uuid.uuid4().hex[:6].upper()}",
                    "performed_by": performed_by,
                    "created_at": now,
                },
            )
            data["available_quantity"] = new_avail
            data["last_updated"] = now
            data["is_low_stock"] = new_avail <= int(data["minimum_stock_level"])
            return data

        return await _run(transaction)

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
        existing = (
            self.client.collection("inventory_reservations")
            .where("idempotency_key", "==", idempotency_key)
            .limit(1)
        )
        async for doc in existing.stream():
            return doc.to_dict()

        part_ref = self.client.collection("inventory").document(part_id)
        res_id = f"RES-{uuid.uuid4().hex[:8].upper()}"
        res_ref = self.client.collection("inventory_reservations").document(res_id)
        tx_ref = self.client.collection("inventory_transactions").document(
            f"TX-{uuid.uuid4().hex[:10].upper()}"
        )
        transaction = self.client.transaction()

        @firestore.async_transactional
        async def _run(tx: firestore.AsyncTransaction) -> dict[str, Any]:
            snap = await part_ref.get(transaction=tx)
            if not snap.exists:
                raise NotFoundError("InventoryPart", part_id)
            data = snap.to_dict()
            if data["warehouse_location"].lower() != warehouse_location.lower():
                raise ValidationAppError("Warehouse mismatch for spare part")
            if int(data["available_quantity"]) < quantity:
                raise ConflictError(f"Insufficient stock for {part_id}")
            now = _now_iso()
            tx.update(
                part_ref,
                {
                    "available_quantity": int(data["available_quantity"]) - quantity,
                    "reserved_quantity": int(data["reserved_quantity"]) + quantity,
                    "last_updated": now,
                },
            )
            res_doc = {
                "reservation_id": res_id,
                "part_id": part_id,
                "warehouse_location": data["warehouse_location"],
                "quantity": quantity,
                "technician_id": technician_id,
                "work_order_id": work_order_id,
                "session_id": session_id,
                "status": "active",
                "idempotency_key": idempotency_key,
                "created_at": now,
                "released_at": None,
            }
            tx.set(res_ref, res_doc)
            tx.set(
                tx_ref,
                {
                    "transaction_id": tx_ref.id,
                    "part_id": part_id,
                    "warehouse_location": data["warehouse_location"],
                    "delta_available": -quantity,
                    "delta_reserved": quantity,
                    "reason": "reservation",
                    "reference_id": res_id,
                    "performed_by": technician_id,
                    "created_at": now,
                },
            )
            return res_doc

        return await _run(transaction)

    async def release_reservation_atomic(
        self, reservation_id: str, performed_by: str
    ) -> dict[str, Any]:
        res_ref = self.client.collection("inventory_reservations").document(reservation_id)
        transaction = self.client.transaction()

        @firestore.async_transactional
        async def _run(tx: firestore.AsyncTransaction) -> dict[str, Any]:
            snap = await res_ref.get(transaction=tx)
            if not snap.exists:
                raise NotFoundError("Reservation", reservation_id)
            res_data = snap.to_dict()
            if res_data["status"] != "active":
                raise ConflictError(f"Reservation {reservation_id} is not active")
            part_ref = self.client.collection("inventory").document(res_data["part_id"])
            part_snap = await part_ref.get(transaction=tx)
            part_data = part_snap.to_dict()
            qty = int(res_data["quantity"])
            now = _now_iso()
            tx.update(
                part_ref,
                {
                    "available_quantity": int(part_data["available_quantity"]) + qty,
                    "reserved_quantity": max(0, int(part_data["reserved_quantity"]) - qty),
                    "last_updated": now,
                },
            )
            tx.update(res_ref, {"status": "released", "released_at": now})
            res_data["status"] = "released"
            res_data["released_at"] = now
            return res_data

        return await _run(transaction)

    async def list_work_orders(
        self, status: str | None = None, technician_id: str | None = None
    ) -> list[dict[str, Any]]:
        ref: Any = self.client.collection("work_orders")
        if status:
            ref = ref.where("status", "==", status)
        if technician_id:
            ref = ref.where("technician_id", "==", technician_id)
        return [d.to_dict() async for d in ref.stream()]

    async def get_work_order(self, work_order_id: str) -> dict[str, Any] | None:
        doc = await self.client.collection("work_orders").document(work_order_id).get()
        return doc.to_dict() if doc.exists else None

    async def create_work_order_atomic(self, record: dict[str, Any]) -> dict[str, Any]:
        await self.client.collection("work_orders").document(record["work_order_id"]).set(record)
        return record

    async def update_work_order(
        self, work_order_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        ref = self.client.collection("work_orders").document(work_order_id)
        snap = await ref.get()
        if not snap.exists:
            raise NotFoundError("WorkOrder", work_order_id)
        await ref.update(updates)
        return (await ref.get()).to_dict()

    async def execute_work_order_and_reservation_atomic(
        self,
        work_order: dict[str, Any],
        idempotency_key: str,
        technician_id: str,
        session_id: str | None,
    ) -> dict[str, Any]:
        reservation = await self.reserve_part_atomic(
            part_id=work_order["required_spare_part"],
            warehouse_location=work_order["warehouse"],
            quantity=int(work_order["quantity"]),
            technician_id=technician_id,
            work_order_id=work_order["work_order_id"],
            session_id=session_id,
            idempotency_key=f"res:{idempotency_key}",
        )
        wo = await self.create_work_order_atomic(work_order)
        return {"work_order": wo, "reservation": reservation}

    async def list_incidents(self, limit: int = 50) -> list[dict[str, Any]]:
        stream = self.client.collection("incident_tickets").limit(limit).stream()
        return [d.to_dict() async for d in stream]

    async def upsert_incident(self, record: dict[str, Any]) -> None:
        await self.client.collection("incident_tickets").document(record["incident_id"]).set(
            record, merge=True
        )

    async def list_knowledge_documents(self) -> list[dict[str, Any]]:
        return [d.to_dict() async for d in self.client.collection("knowledge_documents").stream()]

    async def get_knowledge_document(self, document_id: str) -> dict[str, Any] | None:
        doc = await self.client.collection("knowledge_documents").document(document_id).get()
        return doc.to_dict() if doc.exists else None

    async def list_knowledge_chunks(self, document_id: str | None = None) -> list[dict[str, Any]]:
        ref: Any = self.client.collection("knowledge_chunks")
        if document_id:
            ref = ref.where("document_id", "==", document_id)
        return [d.to_dict() async for d in ref.stream()]

    async def create_knowledge_document(
        self, doc: dict[str, Any], chunks: list[dict[str, Any]]
    ) -> None:
        """Create a new knowledge document atomically without overwriting existing documents."""
        doc_ref = self.client.collection("knowledge_documents").document(doc["document_id"])
        try:
            await doc_ref.create(doc)
        except AlreadyExists as exc:
            raise ConflictError(
                f"Knowledge document '{doc['document_id']}' already exists"
            ) from exc

        for chunk in chunks:
            try:
                await self.client.collection("knowledge_chunks").document(chunk["chunk_id"]).create(
                    chunk
                )
            except AlreadyExists as exc:
                await self.delete_knowledge_document(doc["document_id"])
                raise ConflictError(
                    f"Knowledge chunk '{chunk['chunk_id']}' already exists"
                ) from exc

    async def create_knowledge_document_sequential(
        self,
        prefix: str,
        initial_number: int,
        build_bundle: Callable[[str], tuple[dict[str, Any], list[dict[str, Any]]]],
    ) -> dict[str, Any]:
        """Allocate the next prefix-scoped ID and insert atomically with AlreadyExists retries."""
        for _ in range(5):
            docs = await self.list_knowledge_documents()
            existing_ids = [str(d["document_id"]) for d in docs]
            doc_id = compute_next_document_id(existing_ids, prefix, initial_number)
            doc, chunks = build_bundle(doc_id)
            try:
                await self.create_knowledge_document(doc, chunks)
                return doc
            except ConflictError:
                continue
        raise ConflictError(
            f"Unable to allocate unique sequential document ID for prefix '{prefix}' after retries"
        )

    async def delete_knowledge_document(self, document_id: str) -> None:
        """Delete a knowledge document and its chunks from Firestore."""
        chunks = await self.list_knowledge_chunks(document_id=document_id)
        for chunk in chunks:
            await self.client.collection("knowledge_chunks").document(chunk["chunk_id"]).delete()
        await self.client.collection("knowledge_documents").document(document_id).delete()

    async def upsert_knowledge_document(
        self, doc: dict[str, Any], chunks: list[dict[str, Any]]
    ) -> None:
        await self.client.collection("knowledge_documents").document(doc["document_id"]).set(
            doc, merge=True
        )
        for chunk in chunks:
            await self.client.collection("knowledge_chunks").document(chunk["chunk_id"]).set(
                chunk, merge=True
            )

    async def upsert_voice_session(self, record: dict[str, Any]) -> None:
        await self.client.collection("voice_sessions").document(record["session_id"]).set(
            record, merge=True
        )

    async def get_voice_session(self, session_id: str) -> dict[str, Any] | None:
        doc = await self.client.collection("voice_sessions").document(session_id).get()
        return doc.to_dict() if doc.exists else None

    async def list_voice_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        ref = (
            self.client.collection("voice_sessions")
            .order_by("started_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
        )
        return [d.to_dict() async for d in ref.stream()]

    async def append_conversation_message(self, record: dict[str, Any]) -> None:
        msg_id = record.get("message_id") or f"MSG-{uuid.uuid4().hex[:10]}"
        await self.client.collection("conversation_messages").document(msg_id).set(record)

    async def list_conversation_messages(self, session_id: str) -> list[dict[str, Any]]:
        ref = (
            self.client.collection("conversation_messages")
            .where("session_id", "==", session_id)
            .order_by("timestamp")
        )
        return [d.to_dict() async for d in ref.stream()]

    async def create_pending_action(self, record: dict[str, Any]) -> dict[str, Any]:
        await self.client.collection("pending_actions").document(record["action_id"]).set(record)
        return record

    async def get_pending_action(self, action_id: str) -> dict[str, Any] | None:
        doc = await self.client.collection("pending_actions").document(action_id).get()
        return doc.to_dict() if doc.exists else None

    async def list_pending_actions(
        self, session_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        ref: Any = self.client.collection("pending_actions")
        if session_id:
            ref = ref.where("session_id", "==", session_id)
        if status:
            ref = ref.where("status", "==", status)
        return [d.to_dict() async for d in ref.stream()]

    async def update_pending_action_status(
        self,
        action_id: str,
        status: str,
        resolved_at: str | None = None,
        resolution_source: str | None = None,
    ) -> dict[str, Any]:
        ref = self.client.collection("pending_actions").document(action_id)
        await ref.update(
            {
                "status": status,
                "resolved_at": resolved_at,
                "resolution_source": resolution_source,
            }
        )
        return (await ref.get()).to_dict()

    async def supersede_pending_actions_for_session(self, session_id: str) -> int:
        pending = await self.list_pending_actions(session_id=session_id, status="PENDING")
        now = _now_iso()
        for item in pending:
            await self.update_pending_action_status(
                item["action_id"], "SUPERSEDED", resolved_at=now, resolution_source="interruption"
            )
        return len(pending)

    async def get_latest_audit_hash(self) -> str:
        ref = (
            self.client.collection("audit_logs")
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(1)
        )
        async for doc in ref.stream():
            return str(doc.to_dict().get("audit_hash") or ("0" * 64))
        return "0" * 64

    async def append_audit_log(self, record: dict[str, Any]) -> dict[str, Any]:
        await self.client.collection("audit_logs").document(record["audit_id"]).set(record)
        return record

    async def list_audit_logs(
        self, session_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        ref: Any = self.client.collection("audit_logs")
        if session_id:
            ref = ref.where("session_id", "==", session_id)
        ref = ref.order_by("created_at", direction=firestore.Query.DESCENDING).limit(limit)
        return [d.to_dict() async for d in ref.stream()]
