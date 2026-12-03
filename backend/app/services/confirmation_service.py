"""Mandatory Spoken Read-Back & Server-Side Confirmation Safety Gate."""

import hashlib
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.actions import ActionExecutionResult, PendingActionResponse
from app.schemas.inventory import InventoryCheckRequest
from app.services.audit_service import AuditService
from app.services.inventory_service import InventoryService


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

    async def list_pending_actions(
        self, session_id: str | None = None, status: str | None = None
    ) -> list[PendingActionResponse]:
        rows = await self.repo.list_pending_actions(session_id=session_id, status=status)
        return [PendingActionResponse(**r) for r in rows]

    async def confirm_action(
        self,
        action_id: str,
        technician_id: str,
        session_id: str | None = None,
        source: str = "ui",
        confirmation_utterance: str | None = None,
    ) -> ActionExecutionResult:
        """Verify pending action integrity, TTL, ownership, and execute atomically."""
        started = time.perf_counter()
        raw = await self.repo.get_pending_action(action_id)
        if not raw:
            raise NotFoundError("PendingAction", action_id)

        if raw["technician_id"] != technician_id:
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
        wo_id = payload["work_order_id"]
        now_iso = now.isoformat()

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
        reason: str = "Technician declined",
        source: str = "ui",
        session_id: str | None = None,
    ) -> ActionExecutionResult:
        """Reject a pending action without modifying inventory or creating work orders."""
        raw = await self.repo.get_pending_action(action_id)
        if not raw:
            raise NotFoundError("PendingAction", action_id)
        if raw["technician_id"] != technician_id:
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
