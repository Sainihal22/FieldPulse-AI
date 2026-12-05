"""Mandatory Spoken Read-Back & Server-Side Confirmation Safety Gate."""

import hashlib
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError, ValidationAppError
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.actions import ActionExecutionResult, PendingActionResponse
from app.schemas.inventory import (
    InventoryCheckRequest,
    PartRequestCreate,
    StockAdjustmentRequest,
    VoiceInventoryEntryRequest,
)
from app.services.audit_service import AuditService
from app.services.inventory_service import InventoryService

DESIGNATION_RANK: dict[str, int] = {
    "technician": 1,
    "lead_engineer": 2,
    "inventory_manager": 3,
    "operations_manager": 4,
    "admin": 5,
}


def get_required_approver_roles(requester_role: str) -> list[str]:
    """Return roles strictly above the requester's designation for approving entries."""
    if requester_role in {"technician", "lead_engineer"}:
        return ["inventory_manager", "operations_manager", "admin"]
    if requester_role == "inventory_manager":
        return ["operations_manager", "admin"]
    if requester_role == "operations_manager":
        return ["admin"]
    return ["admin"]


def compute_payload_hash(payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash tying confirmation to exact action parameters."""
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"


class ConfirmationService:
    """Enforces server-side confirmation before any mutating enterprise action executes."""

    def __init__(self, repo: FieldPulseRepository, settings: Settings) -> None:
        self.repo = repo
        self.settings = settings
        self.audit = AuditService(repo)
        self.inventory = InventoryService(repo)

    async def _next_work_order_id(self) -> str:
        """Assign WO-9842 for the primary uncreated demo slot, else unique WO-<ID>."""
        if not await self.repo.get_work_order("WO-9842"):
            return "WO-9842"
        return f"WO-{uuid.uuid4().hex[:6].upper()}"

    async def prepare_work_order_proposal(
        self,
        session_id: str,
        technician_id: str,
        rack_id: str,
        part_id: str,
        quantity: int,
        warehouse: str,
        issue_description: str,
        diagnosed_issue: str,
        recommended_action: str,
        incident_id: str | None = None,
        citations: list[str] | None = None,
    ) -> PendingActionResponse:
        """Validate asset & stock, supersede old proposals, and create a PENDING action."""
        asset = await self.repo.get_asset(rack_id)
        resolved_rack = asset["rack_id"] if asset else rack_id
        fallback_asset = f"AST-{rack_id.replace(' ', '-').upper()}"
        resolved_asset_id = asset["asset_id"] if asset else fallback_asset
        resolved_wh = warehouse or (asset["site_hub"] if asset else "HYD")

        stock_check = await self.inventory.check_inventory(
            InventoryCheckRequest(
                part_id=part_id,
                warehouse_location=resolved_wh,
                hardware_model=asset["hardware_model"] if asset else None,
                required_quantity=quantity,
            )
        )
        if not stock_check.found:
            raise NotFoundError("InventoryPart", part_id)
        if not stock_check.sufficient_stock:
            avail = stock_check.items[0].available_quantity
            raise ConflictError(
                f"Cannot propose reservation: only {avail} unit(s) of {part_id} available"
            )

        # Cancel any older pending proposals in this session so stale context can't execute
        await self.repo.supersede_pending_actions_for_session(session_id)

        wo_id = await self._next_work_order_id()
        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=self.settings.action_confirmation_ttl_seconds)
        payload = {
            "work_order_id": wo_id,
            "technician_id": technician_id,
            "incident_id": incident_id,
            "rack_id": resolved_rack,
            "asset_id": resolved_asset_id,
            "issue_description": issue_description,
            "diagnosed_issue": diagnosed_issue,
            "recommended_action": recommended_action,
            "required_spare_part": stock_check.items[0].part_id,
            "quantity": quantity,
            "warehouse": stock_check.items[0].warehouse_location,
            "available_at_proposal": stock_check.items[0].available_quantity,
            "citations": citations or [],
        }
        payload_hash = compute_payload_hash(payload)
        action_id = f"ACT-{uuid.uuid4().hex[:8].upper()}"
        read_back_summary = (
            f"I identified {resolved_rack}. The recommended replacement is "
            f"{payload['required_spare_part']}. "
            f"{stock_check.items[0].available_quantity} units are available in the "
            f"{payload['warehouse']} warehouse. I am ready to create work order {wo_id} "
            f"and reserve {quantity} unit(s). Should I proceed?"
        )

        record = await self.repo.create_pending_action(
            {
                "action_id": action_id,
                "session_id": session_id,
                "technician_id": technician_id,
                "action_type": "create_work_order_and_reserve",
                "payload": payload,
                "payload_hash": payload_hash,
                "read_back_summary": read_back_summary,
                "status": "PENDING",
                "idempotency_key": f"prop-{action_id}-{uuid.uuid4().hex[:6]}",
                "created_at": now.isoformat(),
                "expires_at": expires_at.isoformat(),
            }
        )
        return PendingActionResponse(**record)

    async def prepare_part_request_proposal(
        self,
        technician_id: str,
        req: PartRequestCreate,
        session_id: str = "UI-PART-REQUEST",
    ) -> PendingActionResponse:
        """Create a gated spare-part reservation request for a technician's work order."""
        stock_check = await self.inventory.check_inventory(
            InventoryCheckRequest(
                part_id=req.part_id,
                warehouse_location=req.warehouse_location,
                required_quantity=req.quantity,
            )
        )
        if not stock_check.found:
            raise NotFoundError("InventoryPart", req.part_id)
        item = stock_check.items[0]
        if not stock_check.sufficient_stock:
            raise ConflictError(
                f"Cannot request reservation: only {item.available_quantity} unit(s) of "
                f"{item.part_id} available"
            )

        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=self.settings.action_confirmation_ttl_seconds)
        wo_label = req.work_order_id or req.rack_id or "field work order"
        payload = {
            "part_id": item.part_id,
            "warehouse": item.warehouse_location,
            "quantity": int(req.quantity),
            "work_order_id": req.work_order_id,
            "rack_id": req.rack_id,
            "reason": req.reason,
            "requested_by": technician_id,
            "available_at_proposal": item.available_quantity,
        }
        payload_hash = compute_payload_hash(payload)
        action_id = f"ACT-{uuid.uuid4().hex[:8].upper()}"
        read_back_summary = (
            f"Requested {req.quantity}x {item.part_id} from {item.warehouse_location} "
            f"warehouse for {wo_label} ({req.reason}). Review and approve to reserve stock."
        )
        record = await self.repo.create_pending_action(
            {
                "action_id": action_id,
                "session_id": session_id,
                "technician_id": technician_id,
                "action_type": "reserve_spare_part",
                "payload": payload,
                "payload_hash": payload_hash,
                "read_back_summary": read_back_summary,
                "status": "PENDING",
                "idempotency_key": f"req-{action_id}-{uuid.uuid4().hex[:6]}",
                "created_at": now.isoformat(),
                "expires_at": expires_at.isoformat(),
            }
        )
        return PendingActionResponse(**record)

    async def prepare_stock_adjustment_proposal(
        self,
        part_id: str,
        technician_id: str,
        req: StockAdjustmentRequest,
        session_id: str = "UI-STOCK-APPROVAL",
    ) -> PendingActionResponse:
        """Queue stock adjustment/discrepancy requiring Operations Manager or Admin sign-off."""
        item = await self.repo.get_inventory_item(part_id)
        if not item:
            raise NotFoundError("InventoryPart", part_id)
        if int(item["available_quantity"]) + int(req.delta_available) < 0:
            raise ValidationAppError(
                "Proposed stock adjustment cannot reduce available stock below 0"
            )

        now = datetime.now(UTC)
        # Longer approval TTL (24h) for async Operations Manager sign-off
        expires_at = now + timedelta(hours=24)
        payload = {
            "part_id": item["part_id"],
            "warehouse": item["warehouse_location"],
            "delta_available": int(req.delta_available),
            "adjustment_type": req.adjustment_type,
            "reason": req.reason.strip(),
            "requested_by": technician_id,
            "available_before": int(item["available_quantity"]),
        }
        payload_hash = compute_payload_hash(payload)
        action_id = f"ACT-{uuid.uuid4().hex[:8].upper()}"
        sign_delta = f"{req.delta_available:+d}"
        new_qty = int(item["available_quantity"]) + int(req.delta_available)
        read_back_summary = (
            f"Stock {req.adjustment_type} proposal for {item['part_id']} "
            f"({item['warehouse_location']}): adjust available stock by {sign_delta} "
            f"({item['available_quantity']} -> {new_qty}). "
            f"Reason: {req.reason.strip()}"
        )
        record = await self.repo.create_pending_action(
            {
                "action_id": action_id,
                "session_id": session_id,
                "technician_id": technician_id,
                "action_type": "stock_adjustment",
                "payload": payload,
                "payload_hash": payload_hash,
                "read_back_summary": read_back_summary,
                "status": "PENDING",
                "idempotency_key": f"adj-{action_id}-{uuid.uuid4().hex[:6]}",
                "created_at": now.isoformat(),
                "expires_at": expires_at.isoformat(),
            }
        )
        return PendingActionResponse(**record)

    async def prepare_inventory_entry_proposal(
        self,
        technician_id: str,
        requester_role: str,
        req: VoiceInventoryEntryRequest,
        session_id: str = "VOICE-INV-ENTRY",
    ) -> PendingActionResponse:
        """Queue voice/UI product entry requiring above-designation approval."""
        clean_id = req.part_id.strip().upper()
        warehouse = req.warehouse_location.strip().upper() or "HYD"
        existing = await self.repo.get_inventory_item(clean_id)
        entry_mode = "restock" if existing else "new_part"
        required_approvers = get_required_approver_roles(requester_role)

        now = datetime.now(UTC)
        expires_at = now + timedelta(hours=24)
        payload = {
            "part_id": clean_id,
            "part_name": req.part_name.strip() or (existing["part_name"] if existing else clean_id),
            "part_description": req.part_description.strip() or req.spoken_summary.strip(),
            "hardware_compatibility": req.hardware_compatibility
            or (existing["hardware_compatibility"] if existing else []),
            "warehouse": existing["warehouse_location"] if existing else warehouse,
            "quantity": int(req.quantity),
            "minimum_stock_level": int(req.minimum_stock_level),
            "entry_mode": entry_mode,
            "requested_by": technician_id,
            "requested_role": requester_role,
            "required_approver_roles": required_approvers,
            "spoken_summary": req.spoken_summary.strip(),
        }
        payload_hash = compute_payload_hash(payload)
        action_id = f"ACT-{uuid.uuid4().hex[:8].upper()}"
        approver_label = ", ".join(r.replace("_", " ").title() for r in required_approvers)
        read_back_summary = (
            f"Voice Inventory Entry ({entry_mode.replace('_', ' ')}): "
            f"+{req.quantity}x {clean_id} ({payload['part_name']}) in {payload['warehouse']}. "
            f"Submitted by {technician_id} ({requester_role}) — requires above-designation "
            f"approval ({approver_label})."
        )
        record = await self.repo.create_pending_action(
            {
                "action_id": action_id,
                "session_id": session_id,
                "technician_id": technician_id,
                "action_type": "inventory_entry",
                "payload": payload,
                "payload_hash": payload_hash,
                "read_back_summary": read_back_summary,
                "status": "PENDING",
                "idempotency_key": f"ventry-{action_id}-{uuid.uuid4().hex[:6]}",
                "created_at": now.isoformat(),
                "expires_at": expires_at.isoformat(),
            }
        )
        return PendingActionResponse(**record)

    async def list_pending_actions(
        self, session_id: str | None = None, status: str | None = None
    ) -> list[PendingActionResponse]:
        rows = await self.repo.list_pending_actions(session_id=session_id, status=status)
        return [PendingActionResponse(**r) for r in rows]

    async def confirm_action(
        self,
        action_id: str,
        technician_id: str,
        actor_role: str = "technician",
        session_id: str | None = None,
        source: str = "ui",
        confirmation_utterance: str | None = None,
    ) -> ActionExecutionResult:
        """Verify pending action integrity, RBAC, TTL, ownership, and execute atomically."""
        started = time.perf_counter()
        raw = await self.repo.get_pending_action(action_id)
        if not raw:
            raise NotFoundError("PendingAction", action_id)

        action_type = raw["action_type"]
        if action_type == "stock_adjustment":
            if actor_role not in {"operations_manager", "admin"}:
                raise AuthorizationError(
                    "Only Operations Manager or Admin can approve stock adjustments"
                )
        elif action_type == "inventory_entry":
            req_role = str(raw["payload"].get("requested_role", "technician"))
            allowed_roles = list(
                raw["payload"].get("required_approver_roles")
                or get_required_approver_roles(req_role)
            )
            if actor_role not in allowed_roles:
                approvers_str = ", ".join(allowed_roles)
                raise AuthorizationError(
                    f"Designation '{actor_role}' cannot approve inventory entries raised by "
                    f"'{req_role}'; requires above-designation approval ({approvers_str})"
                )
        elif raw["technician_id"] != technician_id and actor_role not in {
            "operations_manager",
            "admin",
        }:
            raise AuthorizationError("Cannot confirm another technician's pending action")

        if session_id and raw["session_id"] != session_id:
            raise ConflictError("Pending action does not belong to the active voice session")
        if raw["status"] != "PENDING":
            raise ConflictError(
                f"Pending action {action_id} cannot be confirmed (status={raw['status']})"
            )

        now = datetime.now(UTC)
        if now > datetime.fromisoformat(raw["expires_at"]):
            await self.repo.update_pending_action_status(
                action_id, "EXPIRED", resolved_at=now.isoformat(), resolution_source="ttl"
            )
            raise ConflictError(f"Pending action {action_id} has expired; re-verify and confirm")

        expected_hash = compute_payload_hash(raw["payload"])
        if expected_hash != raw["payload_hash"]:
            raise ConflictError("Pending action payload integrity check failed")

        payload = raw["payload"]
        now_iso = now.isoformat()

        if action_type == "stock_adjustment":
            adj_tag = str(payload.get("adjustment_type", "discrepancy")).upper()
            reason_text = f"[APPROVED {adj_tag}] {payload['reason']} (by {technician_id})"
            updated_part = await self.repo.adjust_stock_atomic(
                part_id=payload["part_id"],
                delta_available=int(payload["delta_available"]),
                reason=reason_text,
                performed_by=technician_id,
            )
            updated_action = await self.repo.update_pending_action_status(
                action_id,
                "CONFIRMED",
                resolved_at=now_iso,
                resolution_source=source,
            )
            adj_latency = round((time.perf_counter() - started) * 1000.0, 2)
            audit_entry = await self.audit.record_event(
                technician_id=technician_id,
                session_id=raw["session_id"],
                user_query=confirmation_utterance or f"Approved stock adjustment {action_id}",
                tools_invoked=["approve_stock_adjustment"],
                tool_execution_status="SUCCESS",
                proposed_operation=payload,
                confirmation_status="CONFIRMED",
                final_db_changes={
                    "part_id": payload["part_id"],
                    "delta_available": int(payload["delta_available"]),
                    "available_after": updated_part["available_quantity"],
                    "warehouse": payload["warehouse"],
                    "approved_by": technician_id,
                },
                inventory_latency_ms=adj_latency,
                total_latency_ms=adj_latency,
            )
            return ActionExecutionResult(
                action=PendingActionResponse(**updated_action),
                executed=True,
                audit_id=audit_entry.audit_id,
                audit_hash=audit_entry.audit_hash,
                message=(
                    f"Approved adjustment for {payload['part_id']} "
                    f"({int(payload['delta_available']):+d} units; new available: "
                    f"{updated_part['available_quantity']})."
                ),
            )

        if action_type == "inventory_entry":
            reason_note = (
                f"[VOICE ENTRY APPROVED by {technician_id} ({actor_role})] "
                f"{payload.get('spoken_summary', 'Voice product entry')}"
            )
            inv_service = InventoryService(self.repo)
            updated_part, is_created = await inv_service._upsert_or_restock_record(
                part_id=payload["part_id"],
                part_name=payload["part_name"],
                part_description=payload.get("part_description", ""),
                hardware_compatibility=list(payload.get("hardware_compatibility") or []),
                warehouse_location=payload["warehouse"],
                quantity_delta=int(payload["quantity"]),
                minimum_stock_level=int(payload.get("minimum_stock_level", 2)),
                reason=reason_note,
                performed_by=technician_id,
            )
            updated_action = await self.repo.update_pending_action_status(
                action_id,
                "CONFIRMED",
                resolved_at=now_iso,
                resolution_source=source,
            )
            entry_latency = round((time.perf_counter() - started) * 1000.0, 2)
            audit_entry = await self.audit.record_event(
                technician_id=technician_id,
                session_id=raw["session_id"],
                user_query=confirmation_utterance or f"Approved voice inventory entry {action_id}",
                tools_invoked=["approve_inventory_entry"],
                tool_execution_status="SUCCESS",
                proposed_operation=payload,
                confirmation_status="CONFIRMED",
                final_db_changes={
                    "part_id": updated_part.part_id,
                    "created_new_sku": is_created,
                    "quantity_added": int(payload["quantity"]),
                    "available_after": updated_part.available_quantity,
                    "warehouse": updated_part.warehouse_location,
                    "approved_by": technician_id,
                    "approver_role": actor_role,
                },
                inventory_latency_ms=entry_latency,
                total_latency_ms=entry_latency,
            )
            return ActionExecutionResult(
                action=PendingActionResponse(**updated_action),
                executed=True,
                audit_id=audit_entry.audit_id,
                audit_hash=audit_entry.audit_hash,
                message=(
                    f"Approved voice entry for {updated_part.part_id} "
                    f"(+{payload['quantity']} units in {updated_part.warehouse_location}; "
                    f"available: {updated_part.available_quantity})."
                ),
            )

        if action_type == "reserve_spare_part":
            reservation = await self.repo.reserve_part_atomic(
                part_id=payload["part_id"],
                warehouse_location=payload["warehouse"],
                quantity=int(payload["quantity"]),
                technician_id=raw["technician_id"],
                work_order_id=payload.get("work_order_id"),
                session_id=raw["session_id"],
                idempotency_key=raw["idempotency_key"],
            )
            updated_action = await self.repo.update_pending_action_status(
                action_id,
                "CONFIRMED",
                resolved_at=now_iso,
                resolution_source=source,
            )
            res_latency = round((time.perf_counter() - started) * 1000.0, 2)
            audit_entry = await self.audit.record_event(
                technician_id=technician_id,
                session_id=raw["session_id"],
                user_query=confirmation_utterance or f"Approved spare-part reservation {action_id}",
                tools_invoked=["reserve_spare_part"],
                tool_execution_status="SUCCESS",
                proposed_operation=payload,
                confirmation_status="CONFIRMED",
                final_db_changes={
                    "reservation_id": reservation["reservation_id"],
                    "part_id": payload["part_id"],
                    "quantity_reserved": int(payload["quantity"]),
                    "warehouse": payload["warehouse"],
                    "work_order_id": payload.get("work_order_id"),
                },
                inventory_latency_ms=res_latency,
                total_latency_ms=res_latency,
            )
            return ActionExecutionResult(
                action=PendingActionResponse(**updated_action),
                executed=True,
                work_order_id=payload.get("work_order_id"),
                reservation_id=reservation["reservation_id"],
                audit_id=audit_entry.audit_id,
                audit_hash=audit_entry.audit_hash,
                message=(
                    f"Reserved {payload['quantity']}x {payload['part_id']} in "
                    f"{payload['warehouse']} ({reservation['reservation_id']})."
                ),
            )

        wo_id = payload["work_order_id"]

        # Pre-generate audit ID reference then execute transactional DB mutation
        result = await self.repo.execute_work_order_and_reservation_atomic(
            work_order={
                "work_order_id": wo_id,
                "technician_id": technician_id,
                "incident_id": payload.get("incident_id"),
                "rack_id": payload["rack_id"],
                "asset_id": payload["asset_id"],
                "issue_description": payload["issue_description"],
                "diagnosed_issue": payload["diagnosed_issue"],
                "recommended_action": payload["recommended_action"],
                "required_spare_part": payload["required_spare_part"],
                "quantity": int(payload["quantity"]),
                "warehouse": payload["warehouse"],
                "status": "open",
                "created_at": now_iso,
                "confirmation_timestamp": now_iso,
                "audit_reference": "pending",
            },
            idempotency_key=raw["idempotency_key"],
            technician_id=technician_id,
            session_id=raw["session_id"],
        )

        updated_action = await self.repo.update_pending_action_status(
            action_id,
            "CONFIRMED",
            resolved_at=now_iso,
            resolution_source=source,
        )
        wo_latency = round((time.perf_counter() - started) * 1000.0, 2)

        audit_entry = await self.audit.record_event(
            technician_id=technician_id,
            session_id=raw["session_id"],
            user_query=confirmation_utterance or f"Confirmed action {action_id}",
            tools_invoked=["create_work_order", "reserve_spare_part"],
            tool_execution_status="SUCCESS",
            citations=payload.get("citations", []),
            proposed_operation=payload,
            confirmation_status="CONFIRMED",
            final_db_changes={
                "work_order_id": wo_id,
                "reservation_id": result["reservation"]["reservation_id"],
                "part_id": payload["required_spare_part"],
                "quantity_reserved": payload["quantity"],
                "warehouse": payload["warehouse"],
            },
            work_order_latency_ms=wo_latency,
            total_latency_ms=wo_latency,
        )
        await self.repo.update_work_order(wo_id, {"audit_reference": audit_entry.audit_id})

        return ActionExecutionResult(
            action=PendingActionResponse(**updated_action),
            executed=True,
            work_order_id=wo_id,
            reservation_id=result["reservation"]["reservation_id"],
            audit_id=audit_entry.audit_id,
            audit_hash=audit_entry.audit_hash,
            message=(
                f"Work order {wo_id} created and {payload['quantity']}x "
                f"{payload['required_spare_part']} reserved in {payload['warehouse']}."
            ),
        )

    async def reject_action(
        self,
        action_id: str,
        technician_id: str,
        actor_role: str = "technician",
        reason: str = "Technician declined",
        source: str = "ui",
        session_id: str | None = None,
    ) -> ActionExecutionResult:
        """Reject a pending action without modifying inventory or creating work orders."""
        raw = await self.repo.get_pending_action(action_id)
        if not raw:
            raise NotFoundError("PendingAction", action_id)
        if raw["action_type"] == "stock_adjustment":
            if (
                actor_role not in {"operations_manager", "admin"}
                and raw["technician_id"] != technician_id
            ):
                raise AuthorizationError(
                    "Only Operations Manager, Admin, or requester can cancel a stock adjustment"
                )
        elif raw["action_type"] == "inventory_entry":
            req_role = str(raw["payload"].get("requested_role", "technician"))
            allowed_roles = list(
                raw["payload"].get("required_approver_roles")
                or get_required_approver_roles(req_role)
            )
            if actor_role not in allowed_roles and raw["technician_id"] != technician_id:
                raise AuthorizationError(
                    "Only an above-designation approver or requester can reject this entry"
                )
        elif raw["technician_id"] != technician_id and actor_role not in {
            "operations_manager",
            "admin",
        }:
            raise AuthorizationError("Cannot reject another technician's pending action")
        if session_id and raw["session_id"] != session_id:
            raise ConflictError("Pending action does not belong to the active voice session")
        if raw["status"] != "PENDING":
            raise ConflictError(
                f"Pending action {action_id} cannot be rejected (status={raw['status']})"
            )

        now_iso = datetime.now(UTC).isoformat()
        updated_action = await self.repo.update_pending_action_status(
            action_id,
            "REJECTED",
            resolved_at=now_iso,
            resolution_source=source,
        )
        audit_entry = await self.audit.record_event(
            technician_id=technician_id,
            session_id=raw["session_id"],
            user_query=reason,
            tools_invoked=["reject_pending_action"],
            tool_execution_status="CANCELLED_BY_USER",
            citations=raw["payload"].get("citations", []),
            proposed_operation=raw["payload"],
            confirmation_status="REJECTED",
            final_db_changes=None,
        )
        return ActionExecutionResult(
            action=PendingActionResponse(**updated_action),
            executed=False,
            audit_id=audit_entry.audit_id,
            audit_hash=audit_entry.audit_hash,
            message=(
                f"Pending action {action_id} rejected. No inventory or work order changes made."
            ),
        )

    async def supersede_session_actions(self, session_id: str) -> int:
        """Cancel stale pending proposals after barge-in or parameter correction."""
        return await self.repo.supersede_pending_actions_for_session(session_id)
