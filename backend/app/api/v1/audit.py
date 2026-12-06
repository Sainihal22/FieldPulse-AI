"""Audit log and latency telemetry endpoints."""

from fastapi import APIRouter, Depends, Query

from app.dependencies.auth import get_current_technician, get_repository
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.actions import AuditLogResponse, TelemetrySummaryResponse
from app.schemas.auth import TechnicianProfile
from app.services.audit_service import AuditService

router = APIRouter(tags=["Audit & Telemetry"])


@router.get("/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    session_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[AuditLogResponse]:
    """Retrieve structured compliance audit logs with SHA-256 chain hashes."""
    return await AuditService(repo).list_logs(session_id=session_id, limit=limit)


@router.get("/telemetry", response_model=TelemetrySummaryResponse)
async def get_telemetry(
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> TelemetrySummaryResponse:
    """Retrieve average stage latencies and confirmation telemetry."""
    return await AuditService(repo).get_telemetry_summary()
