from __future__ import annotations

import os
from pathlib import Path

APP_NAME = os.getenv("APP_NAME", "ProjectX AI Studio").strip() or "ProjectX AI Studio"
DEFAULT_APP_ENV = "development"

BACKEND_DIR = Path(__file__).resolve().parents[2]


def app_env() -> str:
    return (os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or DEFAULT_APP_ENV).strip().lower() or DEFAULT_APP_ENV


def api_base_url() -> str:
    return os.getenv("API_BASE_URL", "").strip().rstrip("/")


def _resolve_backend_path(value: str | None, default: str) -> Path:
    raw = (value or default).strip() or default
    path = Path(raw)
    if not path.is_absolute():
        path = BACKEND_DIR / path
    return path


def storage_dir() -> Path:
    return _resolve_backend_path(os.getenv("STORAGE_DIR"), "storage")


def images_dir() -> Path:
    return _resolve_backend_path(os.getenv("IMAGES_DIR"), "images")


def exports_dir() -> Path:
    return _resolve_backend_path(os.getenv("EXPORTS_DIR"), "storage/exports")


def evaluation_store_path() -> Path:
    return _resolve_backend_path(
        os.getenv("EVALUATION_STORE_PATH"),
        "storage/evaluations/evaluations.json",
    )


def cors_origins() -> list[str]:
    default_origins = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
    configured = os.getenv("CORS_ORIGINS") or os.getenv("FRONTEND_ORIGIN") or default_origins
    origins = [origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip()]
    return list(dict.fromkeys(origins))


def auth_enabled() -> bool:
    return os.getenv("AUTH_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}


def dev_auth_bypass_enabled() -> bool:
    return os.getenv("DEV_AUTH_BYPASS", "false").strip().lower() in {"1", "true", "yes", "on"}


def default_dev_user_id() -> str:
    return os.getenv("DEFAULT_DEV_USER_ID", "local-dev-user").strip() or "local-dev-user"


def supabase_jwt_secret() -> str:
    return os.getenv("SUPABASE_JWT_SECRET", "").strip()


def supabase_jwks_url() -> str:
    return os.getenv("SUPABASE_JWKS_URL", "").strip()


def supabase_url() -> str:
    return os.getenv("SUPABASE_URL", "").strip().rstrip("/")


def supabase_audience() -> str:
    return os.getenv("SUPABASE_AUDIENCE", "authenticated").strip()


def _env_choice(name: str, default: str, allowed: set[str]) -> str:
    value = os.getenv(name, default).strip().lower() or default
    return value if value in allowed else default


def projectx_storage_mode() -> str:
    return _env_choice("PROJECTX_STORAGE_MODE", "local", {"local", "hybrid", "supabase"})


def database_backend() -> str:
    return _env_choice("DATABASE_BACKEND", "local", {"local", "supabase"})


def vector_backend() -> str:
    return _env_choice("VECTOR_BACKEND", "faiss", {"faiss", "pgvector"})


def file_storage_backend() -> str:
    return _env_choice("FILE_STORAGE_BACKEND", "local", {"local", "supabase"})


def memory_backend() -> str:
    return _env_choice("MEMORY_BACKEND", "local", {"local", "supabase"})


def is_local_storage_mode() -> bool:
    return (
        projectx_storage_mode() == "local"
        and database_backend() == "local"
        and vector_backend() == "faiss"
        and file_storage_backend() == "local"
        and memory_backend() == "local"
    )


def is_supabase_database_enabled() -> bool:
    return projectx_storage_mode() in {"hybrid", "supabase"} or database_backend() == "supabase"


def is_pgvector_enabled() -> bool:
    return projectx_storage_mode() == "supabase" or vector_backend() == "pgvector"


def is_supabase_file_storage_enabled() -> bool:
    return projectx_storage_mode() == "supabase" or file_storage_backend() == "supabase"


def supabase_service_role_key() -> str:
    return os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()


def supabase_db_url() -> str:
    return os.getenv("SUPABASE_DB_URL", "").strip()


def supabase_storage_url() -> str:
    configured = os.getenv("SUPABASE_STORAGE_URL", "").strip().rstrip("/")
    if configured:
        return configured
    configured_supabase_url = supabase_url()
    return f"{configured_supabase_url}/storage/v1" if configured_supabase_url else ""


def supabase_storage_uploads_bucket() -> str:
    return os.getenv("SUPABASE_STORAGE_UPLOADS_BUCKET", "projectx-uploads").strip() or "projectx-uploads"


def supabase_storage_exports_bucket() -> str:
    return os.getenv("SUPABASE_STORAGE_EXPORTS_BUCKET", "projectx-exports").strip() or "projectx-exports"


def supabase_storage_images_bucket() -> str:
    return os.getenv("SUPABASE_STORAGE_IMAGES_BUCKET", "projectx-images").strip() or "projectx-images"


def openai_model() -> str:
    return os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip() or "gpt-4.1-mini"


def embedding_model() -> str:
    return os.getenv("EMBEDDING_MODEL", "text-embedding-3-small").strip() or "text-embedding-3-small"


def publishing_enabled() -> bool:
    return os.getenv("PUBLISHING_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}


def publishing_require_approval() -> bool:
    return os.getenv("PUBLISHING_REQUIRE_APPROVAL", "true").strip().lower() not in {"0", "false", "no", "off"}


def devto_publishing_enabled() -> bool:
    return os.getenv("DEVTO_PUBLISHING_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}


def devto_api_key() -> str:
    return os.getenv("DEVTO_API_KEY", "").strip()


def devto_default_publish_mode() -> str:
    value = os.getenv("DEVTO_DEFAULT_PUBLISH_MODE", "draft").strip().lower()
    return value if value in {"draft", "published"} else "draft"


def publishing_queue_enabled() -> bool:
    return os.getenv("PUBLISHING_QUEUE_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}


def publishing_queue_manual_only() -> bool:
    return os.getenv("PUBLISHING_QUEUE_MANUAL_ONLY", "true").strip().lower() not in {"0", "false", "no", "off"}
