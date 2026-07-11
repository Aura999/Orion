from __future__ import annotations

import logging
from typing import Any

from app.config.settings import (
    APP_NAME,
    app_env,
    database_backend,
    file_storage_backend,
    is_local_storage_mode,
    is_supabase_database_enabled,
    is_supabase_file_storage_enabled,
    memory_backend,
    projectx_storage_mode,
    supabase_service_role_key,
    supabase_storage_exports_bucket,
    supabase_storage_images_bucket,
    supabase_storage_uploads_bucket,
    supabase_url,
    vector_backend,
)

logger = logging.getLogger(__name__)

_ADMIN_CLIENT: Any | None = None


def is_configured() -> bool:
    return bool(supabase_url() and supabase_service_role_key())


def _supabase_enabled() -> bool:
    return not is_local_storage_mode()


def get_admin_client() -> Any:
    """Return a backend-only Supabase service-role client.

    This is intentionally lazy so local JSON/FAISS mode does not require Supabase
    configuration or dependency import at startup.
    """

    global _ADMIN_CLIENT
    if _ADMIN_CLIENT is not None:
        return _ADMIN_CLIENT

    url = supabase_url()
    service_key = supabase_service_role_key()
    if not url or not service_key:
        raise RuntimeError("Supabase admin client is not configured.")

    try:
        from supabase import create_client
    except ImportError as exc:
        raise RuntimeError("Supabase Python client is not installed.") from exc

    _ADMIN_CLIENT = create_client(url, service_key)
    return _ADMIN_CLIENT


def get_config_status() -> dict[str, Any]:
    enabled = _supabase_enabled()
    configured = is_configured()
    reason = None
    if not enabled:
        reason = "Supabase backend disabled in local mode"
    elif not configured:
        reason = "SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY is missing"
    return {
        "enabled": enabled,
        "configured": configured,
        "mode": projectx_storage_mode(),
        "database_backend": database_backend(),
        "vector_backend": vector_backend(),
        "file_storage_backend": file_storage_backend(),
        "memory_backend": memory_backend(),
        "reason": reason,
    }


def _classify_supabase_error(exc: Exception) -> str:
    message = str(exc).lower()
    if "relation" in message and "does not exist" in message:
        return "schema_missing"
    if "schema cache" in message or "pgrst205" in message or "pgrst202" in message:
        return "schema_missing"
    if "not installed" in message:
        return "dependency_missing"
    if "not configured" in message:
        return "misconfigured"
    return "error"


def check_database_connection() -> dict[str, Any]:
    if not is_supabase_database_enabled():
        return {"status": "disabled"}
    if not is_configured():
        return {"status": "misconfigured"}

    try:
        client = get_admin_client()
        client.table("profiles").select("id").limit(1).execute()
        return {"status": "ok"}
    except Exception as exc:
        status = _classify_supabase_error(exc)
        logger.info("Supabase database health check returned status=%s", status)
        return {"status": status}


def _bucket_names_from_response(response: Any) -> set[str]:
    names: set[str] = set()
    for bucket in response or []:
        if isinstance(bucket, dict):
            value = bucket.get("name") or bucket.get("id")
        else:
            value = getattr(bucket, "name", None) or getattr(bucket, "id", None)
        if value:
            names.add(str(value))
    return names


def check_storage_buckets() -> dict[str, Any]:
    expected = {
        "uploads": supabase_storage_uploads_bucket(),
        "exports": supabase_storage_exports_bucket(),
        "images": supabase_storage_images_bucket(),
    }
    if not is_supabase_file_storage_enabled():
        return {"status": "disabled", "buckets": {key: "unknown" for key in expected}}
    if not is_configured():
        return {"status": "misconfigured", "buckets": {key: "unknown" for key in expected}}

    try:
        client = get_admin_client()
        bucket_names = _bucket_names_from_response(client.storage.list_buckets())
        buckets = {key: "ok" if bucket in bucket_names else "missing" for key, bucket in expected.items()}
        status = "ok" if all(value == "ok" for value in buckets.values()) else "degraded"
        return {"status": status, "buckets": buckets}
    except Exception as exc:
        status = _classify_supabase_error(exc)
        logger.info("Supabase storage health check returned status=%s", status)
        return {"status": status, "buckets": {key: "error" for key in expected}}


def check_pgvector_status() -> dict[str, Any]:
    if vector_backend() != "pgvector":
        return {"status": "disabled"}
    if not is_supabase_database_enabled():
        return {"status": "misconfigured"}
    if not is_configured():
        return {"status": "misconfigured"}

    try:
        client = get_admin_client()
        client.table("document_chunks").select("id").limit(1).execute()
        return {"status": "ok"}
    except Exception as exc:
        status = _classify_supabase_error(exc)
        logger.info("Supabase pgvector health check returned status=%s", status)
        return {"status": status}


def check_semantic_memory_status() -> dict[str, Any]:
    if memory_backend() != "supabase":
        return {"status": "disabled"}
    if not is_supabase_database_enabled():
        return {"status": "misconfigured"}
    if not is_configured():
        return {"status": "misconfigured"}

    try:
        client = get_admin_client()
        client.table("semantic_memories").select("id").limit(1).execute()
        return {"status": "ok"}
    except Exception as exc:
        status = _classify_supabase_error(exc)
        logger.info("Supabase semantic memory health check returned status=%s", status)
        return {"status": status}


def get_storage_health() -> dict[str, Any]:
    config = get_config_status()
    database = check_database_connection()
    storage = check_storage_buckets()
    pgvector = check_pgvector_status()
    semantic_memory = check_semantic_memory_status()
    degraded_states = {"misconfigured", "schema_missing", "dependency_missing", "error", "degraded"}
    degraded = (
        database.get("status") in degraded_states
        or storage.get("status") in degraded_states
        or pgvector.get("status") in degraded_states
        or semantic_memory.get("status") in degraded_states
    )
    return {
        "status": "degraded" if degraded else "ok",
        "app": APP_NAME,
        "environment": app_env(),
        "storage_mode": config["mode"],
        "database_backend": config["database_backend"],
        "vector_backend": config["vector_backend"],
        "file_storage_backend": config["file_storage_backend"],
        "memory_backend": config["memory_backend"],
        "supabase": {
            "enabled": config["enabled"],
            "configured": config["configured"],
            "reason": config["reason"],
            "database": database.get("status", "unknown"),
            "storage": storage.get("status", "unknown"),
            "pgvector": pgvector.get("status", "unknown"),
            "semantic_memory": semantic_memory.get("status", "unknown"),
            "buckets": storage.get("buckets", {}),
        },
    }
