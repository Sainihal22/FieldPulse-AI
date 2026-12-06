"""Authentication REST endpoints."""

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials

from app.dependencies.auth import bearer_scheme, get_current_technician, get_repository
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import DemoLoginRequest, LoginRequest, TechnicianProfile, TokenResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    repo: FieldPulseRepository = Depends(get_repository),
) -> TokenResponse:
    """Authenticate a technician using technician_id/email and password."""
    return await AuthService(repo).login(payload.identifier, payload.password)


@router.post("/demo-login", response_model=TokenResponse)
async def demo_login(
    payload: DemoLoginRequest,
    repo: FieldPulseRepository = Depends(get_repository),
) -> TokenResponse:
    """One-click hackathon demo login for seeded technician profiles."""
    return await AuthService(repo).demo_login(payload.technician_id)


@router.post("/logout")
async def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    repo: FieldPulseRepository = Depends(get_repository),
) -> dict[str, str]:
    """Revoke current bearer JWT token."""
    if credentials and credentials.credentials:
        await AuthService(repo).logout(credentials.credentials)
    return {"status": "logged_out"}


@router.get("/me", response_model=TechnicianProfile)
async def get_me(
    current: TechnicianProfile = Depends(get_current_technician),
) -> TechnicianProfile:
    """Return authenticated technician profile."""
    return current
