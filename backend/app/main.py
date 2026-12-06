"""FastAPI application entrypoint for FieldPulse AI."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.actions import router as actions_router
from app.api.v1.assets import router as assets_router
from app.api.v1.audit import router as audit_router
from app.api.v1.auth import router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.health import router as health_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.technicians import router as technicians_router
from app.api.v1.voice import router as voice_router
from app.api.v1.work_orders import router as work_orders_router
from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.logging import configure_logging, request_id_ctx
from app.db.sqlite import SQLiteDatabase
from app.middleware.request_id import RequestIDMiddleware
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.mockup_seed_service import populate_mockup_data
from app.services.seed_service import seed_demo_data

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize configured database, repository, and demo seed data on startup."""
    settings = get_settings()
    configure_logging(debug=settings.app_debug)

    if settings.db_backend == "sqlite":
        db_override = getattr(app.state, "sqlite_db_override", None)
        db = db_override or SQLiteDatabase(settings.resolve_path(settings.sqlite_db_path))
        await db.initialize()
        repo = SQLiteRepository(db)
        app.state.db = db
        app.state.repo = repo
        logger.info("Initialized SQLite database at %s", db.db_path)
    else:
        from app.integrations.firestore.firestore_repo import FirestoreRepository

        repo = FirestoreRepository(
            project_id=settings.gcp_project_id,
            database=settings.firestore_database,
        )
        app.state.db = repo
        app.state.repo = repo
        logger.info("Configured Firestore database backend")

    settings.resolve_path(settings.local_upload_dir).mkdir(parents=True, exist_ok=True)
    await seed_demo_data(app.state.repo, settings)
    if not os.getenv("PYTEST_CURRENT_TEST") and not getattr(
        app.state, "sqlite_db_override", None
    ):
        await populate_mockup_data(app.state.repo, settings)
    yield
    logger.info("Shutting down FieldPulse AI backend")


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="FieldPulse AI API",
        version="1.0.0",
        description="Voice-Powered Enterprise Knowledge & Decision Agent Backend",
        lifespan=lifespan,
    )

    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppException)
    async def app_exception_handler(_: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "message": exc.message,
                "details": exc.details,
                "request_id": request_id_ctx.get(),
            },
        )

    app.include_router(health_router)

    v1 = settings.api_v1_prefix
    app.include_router(health_router, prefix=v1)
    app.include_router(auth_router, prefix=v1)
    app.include_router(dashboard_router, prefix=v1)
    app.include_router(technicians_router, prefix=v1)
    app.include_router(assets_router, prefix=v1)
    app.include_router(inventory_router, prefix=v1)
    app.include_router(knowledge_router, prefix=v1)
    app.include_router(work_orders_router, prefix=v1)
    app.include_router(actions_router, prefix=v1)
    app.include_router(voice_router, prefix=v1)
    app.include_router(audit_router, prefix=v1)
    return app


app = create_app()
