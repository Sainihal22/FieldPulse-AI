"""Authentication and technician profile schemas."""

from typing import Literal

from pydantic import BaseModel, Field

TechnicianRole = Literal[
    "technician",
    "inventory_manager",
    "operations_manager",
    "lead_engineer",
    "admin",
]


class TechnicianCreateRequest(BaseModel):
    """Admin/Operations Manager payload to add an inventory manager or field staff profile."""

    technician_id: str = Field(..., min_length=3, max_length=32)
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(default="fieldpulse-demo", min_length=4, max_length=128)
    role: TechnicianRole = "inventory_manager"
    assigned_hub: str = Field(default="HYD", min_length=2, max_length=16)
    preferred_languages: list[str] = Field(default_factory=lambda: ["English", "Hinglish"])


class TechnicianUpdateRequest(BaseModel):
    """Operations Manager/Admin update payload for staff role, hub, or active state."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: TechnicianRole | None = None
    assigned_hub: str | None = Field(default=None, min_length=2, max_length=16)
    is_active: bool | None = None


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
