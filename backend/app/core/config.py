"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Typed runtime settings for FieldPulse AI backend."""

    model_config = SettingsConfigDict(
        env_file=(_BACKEND_ENV_FILE, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "FieldPulse AI"
    app_env: Literal["development", "staging", "production"] = "development"
    app_debug: bool = True
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security
    jwt_secret_key: str = Field(
        default="fieldpulse-dev-secret-change-in-production-min-32-chars",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 480

    # Database adapter
    db_backend: Literal["sqlite", "firestore"] = "sqlite"
    sqlite_db_path: str = "backend/data/fieldpulse.db"

    # RAG & Storage adapters
    rag_backend: Literal["local", "vertex_search"] = "local"
    storage_backend: Literal["local", "gcs"] = "local"
    local_upload_dir: str = "backend/data/uploads"
    sample_data_dir: str = "sample_data"

    # Gemini Live API (official google-genai SDK)
    gemini_api_key: str = ""
    gemini_live_model: str = "gemini-3.8-live"
    gemini_text_model: str = "gemini-4-hydrogen"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_live_voice: str = "Aoede"

    # Safety Gate & File Upload Policies
    action_confirmation_ttl_seconds: int = 180
    max_upload_file_size_mb: int = 25

    # Stage 2 Google Cloud Production Settings
    gcp_project_id: str = ""
    gcp_location: str = "asia-south1"
    firestore_database: str = "(default)"
    gcs_sop_bucket: str = ""
    vertex_search_data_store_id: str = ""
    vertex_search_location: str = "global"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def repo_root(self) -> Path:
        """Return workspace root directory."""
        return Path(__file__).resolve().parents[3]

    def resolve_path(self, configured_path: str) -> Path:
        """Resolve a path relative to workspace root if not already absolute."""
        candidate = Path(configured_path)
        return candidate if candidate.is_absolute() else self.repo_root / candidate


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
