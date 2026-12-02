"""WebSocket voice gateway and session transcript endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, Query, WebSocket, status

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import decode_access_token
from app.dependencies.auth import get_current_technician, get_repository
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import TechnicianProfile
from app.services.gemini_live_service import GeminiLiveGateway

router = APIRouter(prefix="/voice", tags=["Live Voice Assistant"])


@router.get("/sessions")
async def list_voice_sessions(
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    """List recent voice sessions."""
    return await repo.list_voice_sessions(limit=25)


@router.get("/sessions/{session_id}/messages")
async def get_session_messages(
    session_id: str,
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    """Fetch conversation transcript messages for a session."""
    return await repo.list_conversation_messages(session_id)


@router.websocket("/session/{session_id}")
async def voice_session_websocket(
    websocket: WebSocket,
    session_id: str,
    token: str | None = Query(default=None),
) -> None:
    """Authenticated WebSocket proxy bridging React Web Audio and Gemini Live API."""
    auth_token = token
    if not auth_token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            auth_token = auth_header.split(" ", 1)[1].strip()

    if not auth_token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing auth token")
        return

    try:
        claims = decode_access_token(auth_token)
    except AuthenticationError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid auth token")
        return

    repo: FieldPulseRepository = websocket.app.state.repo
    tech_id = str(claims["sub"])
    tech_name = str(claims.get("name") or tech_id)

    gateway_factory = getattr(websocket.app.state, "live_gateway_factory", None)
    gateway: GeminiLiveGateway = (
        gateway_factory(repo, get_settings())
        if gateway_factory
        else GeminiLiveGateway(repo, get_settings())
    )
    await gateway.handle_session(
        websocket=websocket,
        session_id=session_id,
        technician_id=tech_id,
        technician_name=tech_name,
    )
