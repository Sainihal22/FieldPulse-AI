"""Rack and server asset schemas."""

from typing import Any, Literal

from pydantic import BaseModel

AssetStatus = Literal["operational", "fault_reported", "maintenance", "decommissioned"]


class AssetResponse(BaseModel):
    """Enterprise rack or network hardware asset."""

    asset_id: str
    rack_id: str
    site_hub: str
    hardware_model: str
    serial_number: str
    status: AssetStatus
    primary_psu_part_id: str | None = None
    metadata: dict[str, Any] = {}
    updated_at: str
