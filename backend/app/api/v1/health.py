"""Health and readiness endpoints."""

from datetime import UTC, datetime

from fastapi import APIRouter, Request

from app.core.config import get_settings

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check(request: Request) -> dict[str, object]:
    """Return service liveness, adapter configuration, and database readiness."""
    settings = get_settings()
    db_ok = getattr(request.app.state, "db", None) is not None
    return {
        "status": "healthy" if db_ok else "degraded",
        "service": settings.app_name,
        "environment": settings.app_env,
        "adapters": {
            "database": settings.db_backend,
            "rag": settings.rag_backend,
            "storage": settings.storage_backend,
            "gemini_configured": bool(settings.gemini_api_key),
            "gemini_live_model": settings.gemini_live_model,
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }
