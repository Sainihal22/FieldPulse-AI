"""Hash-chained compliance audit logging and latency telemetry service."""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from app.repositories.interfaces import FieldPulseRepository
from app.schemas.actions import AuditLogResponse, TelemetrySummaryResponse


class AuditService:
    """Persists SHA-256 chained audit records and computes latency telemetry."""

    def __init__(self, repo: FieldPulseRepository) -> None:
        self.repo = repo

    async def record_event(
        self,
        technician_id: str,
        tool_execution_status: str,
        confirmation_status: str,
        session_id: str | None = None,
        user_query: str | None = None,
        detected_language: str | None = None,
        retrieved_documents: list[dict[str, Any]] | None = None,
        citations: list[str] | None = None,
        tools_invoked: list[str] | None = None,
        proposed_operation: dict[str, Any] | None = None,
        final_db_changes: dict[str, Any] | None = None,
        ai_latency_ms: float = 0.0,
        rag_latency_ms: float = 0.0,
        inventory_latency_ms: float = 0.0,
        work_order_latency_ms: float = 0.0,
        total_latency_ms: float = 0.0,
        error_details: str | None = None,
    ) -> AuditLogResponse:
        """Append a tamper-evident SHA-256 chained audit event."""
        created_at = datetime.now(UTC).isoformat()
        audit_id = f"AUD-{uuid.uuid4().hex[:10].upper()}"
        previous_hash = await self.repo.get_latest_audit_hash()

        canonical = {
            "audit_id": audit_id,
            "session_id": session_id,
            "technician_id": technician_id,
            "user_query": user_query,
            "detected_language": detected_language,
            "citations": citations or [],
            "tools_invoked": tools_invoked or [],
            "tool_execution_status": tool_execution_status,
            "proposed_operation": proposed_operation,
            "confirmation_status": confirmation_status,
            "final_db_changes": final_db_changes,
            "previous_hash": previous_hash,
            "created_at": created_at,
        }
        digest = hashlib.sha256(
            json.dumps(canonical, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        audit_hash = f"sha256:{digest}"

        stored = await self.repo.append_audit_log(
            {
                "audit_id": audit_id,
                "session_id": session_id,
                "technician_id": technician_id,
                "user_query": user_query,
                "detected_language": detected_language,
                "retrieved_documents": retrieved_documents or [],
                "citations": citations or [],
                "tools_invoked": tools_invoked or [],
                "tool_execution_status": tool_execution_status,
                "proposed_operation": proposed_operation,
                "confirmation_status": confirmation_status,
                "final_db_changes": final_db_changes,
                "ai_latency_ms": round(ai_latency_ms, 2),
                "rag_latency_ms": round(rag_latency_ms, 2),
                "inventory_latency_ms": round(inventory_latency_ms, 2),
                "work_order_latency_ms": round(work_order_latency_ms, 2),
                "total_latency_ms": round(total_latency_ms, 2),
                "error_details": error_details,
                "audit_hash": audit_hash,
                "previous_hash": previous_hash,
                "created_at": created_at,
            }
        )
        return AuditLogResponse(**stored)

    async def list_logs(
        self, session_id: str | None = None, limit: int = 100
    ) -> list[AuditLogResponse]:
        """Return recent audit records."""
        rows = await self.repo.list_audit_logs(session_id=session_id, limit=limit)
        return [AuditLogResponse(**r) for r in rows]

    async def get_telemetry_summary(self) -> TelemetrySummaryResponse:
        """Compute average stage latencies and confirmation counts."""
        rows = await self.repo.list_audit_logs(limit=200)
        total = len(rows)
        if total == 0:
            return TelemetrySummaryResponse(
                total_events=0,
                avg_ai_latency_ms=0.0,
                avg_rag_latency_ms=0.0,
                avg_inventory_latency_ms=0.0,
                avg_work_order_latency_ms=0.0,
                avg_total_latency_ms=0.0,
                confirmed_actions=0,
                rejected_actions=0,
                recent_samples=[],
            )

        def _avg(key: str) -> float:
            vals = [float(r[key]) for r in rows if float(r.get(key) or 0) > 0]
            return round(sum(vals) / len(vals), 1) if vals else 0.0

        confirmed = sum(1 for r in rows if r["confirmation_status"] == "CONFIRMED")
        rejected = sum(1 for r in rows if r["confirmation_status"] in {"REJECTED", "CANCELLED"})
        samples = [
            {
                "audit_id": r["audit_id"],
                "timestamp": r["created_at"],
                "ai_latency_ms": r["ai_latency_ms"],
                "rag_latency_ms": r["rag_latency_ms"],
                "inventory_latency_ms": r["inventory_latency_ms"],
                "work_order_latency_ms": r["work_order_latency_ms"],
                "total_latency_ms": r["total_latency_ms"],
                "confirmation_status": r["confirmation_status"],
            }
            for r in reversed(rows[:20])
        ]
        return TelemetrySummaryResponse(
            total_events=total,
            avg_ai_latency_ms=_avg("ai_latency_ms"),
            avg_rag_latency_ms=_avg("rag_latency_ms"),
            avg_inventory_latency_ms=_avg("inventory_latency_ms"),
            avg_work_order_latency_ms=_avg("work_order_latency_ms"),
            avg_total_latency_ms=_avg("total_latency_ms"),
            confirmed_actions=confirmed,
            rejected_actions=rejected,
            recent_samples=samples,
        )
