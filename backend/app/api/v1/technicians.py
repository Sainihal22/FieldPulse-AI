"""Technician directory endpoints."""

from fastapi import APIRouter, Depends

from app.dependencies.auth import get_current_technician, get_repository, require_roles
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import (
    TechnicianCreateRequest,
    TechnicianProfile,
    TechnicianUpdateRequest,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/technicians", tags=["Technicians"])


@router.get("", response_model=list[TechnicianProfile])
async def list_technicians(
    _: TechnicianProfile = Depends(require_roles("operations_manager", "lead_engineer", "admin")),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[TechnicianProfile]:
    """List technician & manager profiles (operations_manager, lead_engineer, and admin)."""
    return await AuthService(repo).list_profiles()


@router.post("", response_model=TechnicianProfile, status_code=201)
async def create_technician(
    payload: TechnicianCreateRequest,
    _: TechnicianProfile = Depends(require_roles("operations_manager", "admin")),
    repo: FieldPulseRepository = Depends(get_repository),
) -> TechnicianProfile:
    """Create a new Inventory Manager or field staff account (operations_manager or admin only)."""
    return await AuthService(repo).create_profile(payload)


@router.patch("/{technician_id}", response_model=TechnicianProfile)
async def update_technician(
    technician_id: str,
    payload: TechnicianUpdateRequest,
    _: TechnicianProfile = Depends(require_roles("operations_manager", "admin")),
    repo: FieldPulseRepository = Depends(get_repository),
) -> TechnicianProfile:
    """Update an inventory manager or staff role, assigned hub, or active status."""
    return await AuthService(repo).update_profile(technician_id, payload)


@router.get("/{technician_id}", response_model=TechnicianProfile)
async def get_technician(
    technician_id: str,
    current: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> TechnicianProfile:
    """Return a technician profile (self or operations_manager/lead_engineer/admin)."""
    if current.technician_id != technician_id and current.role not in {
        "operations_manager",
        "lead_engineer",
        "admin",
    }:
        # Enforce least privilege when reading another technician's profile
        from app.core.exceptions import AuthorizationError

        raise AuthorizationError("Technicians can only inspect their own profile")
    return await AuthService(repo).get_profile(technician_id)
