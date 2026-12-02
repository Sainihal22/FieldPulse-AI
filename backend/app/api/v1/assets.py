"""Enterprise rack and hardware asset endpoints."""

from fastapi import APIRouter, Depends, Query

from app.core.exceptions import NotFoundError
from app.dependencies.auth import get_current_technician, get_repository
from app.repositories.interfaces import FieldPulseRepository
from app.schemas.assets import AssetResponse
from app.schemas.auth import TechnicianProfile

router = APIRouter(prefix="/assets", tags=["Assets"])


@router.get("", response_model=list[AssetResponse])
async def list_assets(
    rack_id: str | None = Query(default=None),
    site_hub: str | None = Query(default=None),
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> list[AssetResponse]:
    """List data-center racks and managed server/network assets."""
    rows = await repo.list_assets(rack_id=rack_id, site_hub=site_hub)
    return [AssetResponse(**r) for r in rows]


@router.get("/{asset_id}", response_model=AssetResponse)
async def get_asset(
    asset_id: str,
    _: TechnicianProfile = Depends(get_current_technician),
    repo: FieldPulseRepository = Depends(get_repository),
) -> AssetResponse:
    """Retrieve a single asset by asset_id or rack_id."""
    row = await repo.get_asset(asset_id)
    if not row:
        raise NotFoundError("Asset", asset_id)
    return AssetResponse(**row)
