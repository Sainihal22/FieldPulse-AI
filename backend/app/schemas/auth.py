"""Authentication and technician profile schemas."""

from typing import Literal

from pydantic import BaseModel, Field

TechnicianRole = Literal["technician", "lead_engineer", "admin"]


class TechnicianProfile(BaseModel):
    """Public technician representation without password hashes."""

    technician_id: str
    name: str
    email: str
    role: TechnicianRole
    assigned_hub: str
    preferred_languages: list[str]
    is_active: bool = True
    created_at: str


class LoginRequest(BaseModel):
    """Username/ID + password login payload."""

    identifier: str = Field(..., min_length=2, description="Technician ID or email")
    password: str = Field(..., min_length=4)


class DemoLoginRequest(BaseModel):
    """One-click hackathon demo login selector."""

    technician_id: str = Field(default="TECH-101")


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str = "bearer"
    expires_at: str
    technician: TechnicianProfile
