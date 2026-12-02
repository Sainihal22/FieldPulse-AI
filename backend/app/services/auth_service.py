"""Technician authentication and role-based profile service."""

from typing import Any

from app.core.exceptions import AuthenticationError, NotFoundError
from app.core.security import create_access_token, revoke_token, verify_password
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import TechnicianProfile, TokenResponse


def _to_profile(record: dict[str, Any]) -> TechnicianProfile:
    return TechnicianProfile(
        technician_id=record["technician_id"],
        name=record["name"],
        email=record["email"],
        role=record["role"],
        assigned_hub=record["assigned_hub"],
        preferred_languages=record["preferred_languages"],
        is_active=record["is_active"],
        created_at=record["created_at"],
    )


class AuthService:
    """Handles technician login, demo login, and session validation."""

    def __init__(self, repo: FieldPulseRepository) -> None:
        self.repo = repo

    async def login(self, identifier: str, password: str) -> TokenResponse:
        """Authenticate technician using ID/email and password."""
        tech = await self.repo.get_technician_by_identifier(identifier)
        if not tech or not verify_password(password, tech["password_hash"]):
            raise AuthenticationError("Invalid technician ID/email or password")
        if not tech["is_active"]:
            raise AuthenticationError("Technician account is deactivated")

        token, expires_at = create_access_token(
            technician_id=tech["technician_id"],
            role=tech["role"],
            assigned_hub=tech["assigned_hub"],
            name=tech["name"],
        )
        return TokenResponse(
            access_token=token,
            expires_at=expires_at.isoformat(),
            technician=_to_profile(tech),
        )

    async def demo_login(self, technician_id: str = "TECH-101") -> TokenResponse:
        """Issue a JWT token for a seeded hackathon demo technician account."""
        tech = await self.repo.get_technician(technician_id)
        if not tech or not tech["is_active"]:
            raise NotFoundError("DemoTechnician", technician_id)

        token, expires_at = create_access_token(
            technician_id=tech["technician_id"],
            role=tech["role"],
            assigned_hub=tech["assigned_hub"],
            name=tech["name"],
        )
        return TokenResponse(
            access_token=token,
            expires_at=expires_at.isoformat(),
            technician=_to_profile(tech),
        )

    async def logout(self, token: str) -> None:
        """Revoke current access token."""
        revoke_token(token)

    async def get_profile(self, technician_id: str) -> TechnicianProfile:
        """Fetch technician profile by ID."""
        tech = await self.repo.get_technician(technician_id)
        if not tech:
            raise NotFoundError("Technician", technician_id)
        return _to_profile(tech)

    async def list_profiles(self) -> list[TechnicianProfile]:
        """List all technician profiles without credentials."""
        return [_to_profile(r) for r in await self.repo.list_technicians()]
