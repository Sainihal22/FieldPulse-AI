"""Technician authentication and role-based profile service."""

from datetime import UTC, datetime
from typing import Any

from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError
from app.core.security import create_access_token, hash_password, revoke_token, verify_password
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.auth import (
    TechnicianCreateRequest,
    TechnicianProfile,
    TechnicianUpdateRequest,
    TokenResponse,
)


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

    async def create_profile(self, req: TechnicianCreateRequest) -> TechnicianProfile:
        """Create a new technician or inventory manager account."""
        tech_id = req.technician_id.strip().upper()
        if await self.repo.get_technician(tech_id):
            raise ConflictError(f"Profile '{tech_id}' already exists")
        if await self.repo.get_technician_by_identifier(req.email.strip()):
            raise ConflictError(f"Email '{req.email}' is already registered")
        now = datetime.now(UTC).isoformat()
        record = {
            "technician_id": tech_id,
            "name": req.name.strip(),
            "email": req.email.strip().lower(),
            "password_hash": hash_password(req.password),
            "role": req.role,
            "assigned_hub": req.assigned_hub.strip().upper(),
            "preferred_languages": req.preferred_languages,
            "is_active": True,
            "created_at": now,
        }
        await self.repo.upsert_technician(record)
        created = await self.repo.get_technician(tech_id)
        if not created:
            raise NotFoundError("Technician", tech_id)
        return _to_profile(created)

    async def update_profile(
        self, technician_id: str, req: TechnicianUpdateRequest
    ) -> TechnicianProfile:
        """Update role, assigned hub, or active status for an existing profile."""
        existing = await self.repo.get_technician(technician_id)
        if not existing:
            raise NotFoundError("Technician", technician_id)
        updated = {
            **existing,
            "name": req.name.strip() if req.name is not None else existing["name"],
            "role": req.role if req.role is not None else existing["role"],
            "assigned_hub": (
                req.assigned_hub.strip().upper()
                if req.assigned_hub is not None
                else existing["assigned_hub"]
            ),
            "is_active": req.is_active if req.is_active is not None else existing["is_active"],
        }
        await self.repo.upsert_technician(updated)
        refreshed = await self.repo.get_technician(technician_id)
        if not refreshed:
            raise NotFoundError("Technician", technician_id)
        return _to_profile(refreshed)
