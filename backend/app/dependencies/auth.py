"""Authentication, repository, and RBAC dependencies."""

from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import decode_access_token
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import TechnicianProfile
from app.services.auth_service import AuthService

bearer_scheme = HTTPBearer(auto_error=False)


def get_repository(request: Request) -> FieldPulseRepository:
    """Resolve active repository adapter from app state."""
    repo = getattr(request.app.state, "repo", None)
    if repo is None:
        raise RuntimeError("Repository is not initialized on app.state")
    return repo


async def get_current_technician(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    repo: FieldPulseRepository = Depends(get_repository),
) -> TechnicianProfile:
    """Validate Bearer JWT token and return authenticated technician profile."""
    if not credentials or not credentials.credentials:
        raise AuthenticationError("Missing Bearer authentication token")
    payload = decode_access_token(credentials.credentials)
    tech_id = str(payload["sub"])
    return await AuthService(repo).get_profile(tech_id)


def require_roles(*allowed_roles: str) -> Callable[..., TechnicianProfile]:
    """Dependency factory enforcing RBAC role membership."""

    async def _checker(
        current: TechnicianProfile = Depends(get_current_technician),
    ) -> TechnicianProfile:
        if current.role not in allowed_roles:
            raise AuthorizationError(
                f"Role '{current.role}' cannot perform this operation; requires {allowed_roles}"
            )
        return current

    return _checker
