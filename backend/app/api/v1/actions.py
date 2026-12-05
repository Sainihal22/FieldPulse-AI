"""Safety-gated pending action confirmation and rejection endpoints."""

from fastapi import APIRouter, Depends, Query

from app.core.config import get_settings
from app.dependencies.auth import get_current_technician, get_repository
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.actions import (
    ActionConfirmRequest,
    ActionExecutionResult,
    ActionRejectRequest,
    PendingActionResponse,
)
from app.schemas.auth import TechnicianProfile
from app.services.confirmation_service import ConfirmationService

router = APIRouter(prefix="/actions", tags=["Safety-Gated Actions"])


@router.get("", response_model=list[PendingActionResponse])
async def list_actions(
    session_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[PendingActionResponse]:
    """List pending and resolved gated action proposals."""
    return await ConfirmationService(repo, get_settings()).list_pending_actions(
        session_id=session_id, status=status
    )


@router.post("/{action_id}/confirm", response_model=ActionExecutionResult)
async def confirm_action(
    action_id: str,
    payload: ActionConfirmRequest,
    current: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> ActionExecutionResult:
    """Confirm a pending proposal and execute atomic DB mutations."""
    return await ConfirmationService(repo, get_settings()).confirm_action(
        action_id=action_id,
        technician_id=current.technician_id,
        actor_role=current.role,
        session_id=payload.session_id,
        source=payload.source,
        confirmation_utterance=payload.confirmation_utterance,
    )


@router.post("/{action_id}/reject", response_model=ActionExecutionResult)
async def reject_action(
    action_id: str,
    payload: ActionRejectRequest,
    current: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> ActionExecutionResult:
    """Reject a pending proposal with zero database mutations."""
    return await ConfirmationService(repo, get_settings()).reject_action(
        action_id=action_id,
        technician_id=current.technician_id,
        actor_role=current.role,
        reason=payload.reason,
        source=payload.source,
    )
