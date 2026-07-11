from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.config.settings import (
    app_env,
    auth_enabled,
    cors_origins,
    database_backend,
    devto_api_key,
    devto_publishing_enabled,
    dev_auth_bypass_enabled,
    file_storage_backend,
    is_supabase_database_enabled,
    memory_backend,
    projectx_storage_mode,
    publishing_enabled,
    publishing_queue_enabled,
    publishing_queue_manual_only,
    supabase_jwks_url,
    supabase_jwt_secret,
    supabase_service_role_key,
    supabase_storage_url,
    supabase_url,
    vector_backend,
)
from app.services.supabase_service import get_storage_health

logger = logging.getLogger(__name__)

CRITICAL_STATUSES = {"misconfigured", "schema_missing", "dependency_missing", "error", "degraded"}


@dataclass
class ConfigIssue:
    code: str
    message: str
    severity: str = "warning"

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message, "severity": self.severity}


def _is_production() -> bool:
    return app_env() in {"production", "prod"}


def validate_static_config() -> list[ConfigIssue]:
    issues: list[ConfigIssue] = []
    production = _is_production()

    if database_backend() == "supabase" and not supabase_url():
        issues.append(ConfigIssue("supabase_url_missing", "SUPABASE_URL is required when DATABASE_BACKEND=supabase.", "error"))
    if database_backend() == "supabase" and not supabase_service_role_key():
        issues.append(ConfigIssue("service_role_missing", "SUPABASE_SERVICE_ROLE_KEY is required when DATABASE_BACKEND=supabase.", "error"))
    if vector_backend() == "pgvector" and database_backend() != "supabase":
        issues.append(ConfigIssue("pgvector_requires_database", "VECTOR_BACKEND=pgvector requires DATABASE_BACKEND=supabase.", "error"))
    if file_storage_backend() == "supabase" and database_backend() != "supabase":
        issues.append(ConfigIssue("storage_requires_database", "FILE_STORAGE_BACKEND=supabase requires DATABASE_BACKEND=supabase.", "error"))
    if file_storage_backend() == "supabase" and not supabase_storage_url():
        issues.append(ConfigIssue("storage_url_missing", "SUPABASE_STORAGE_URL or SUPABASE_URL is required for Supabase file storage.", "error"))
    if memory_backend() == "supabase" and database_backend() != "supabase":
        issues.append(ConfigIssue("memory_requires_database", "MEMORY_BACKEND=supabase requires DATABASE_BACKEND=supabase.", "error"))

    if auth_enabled():
        if not supabase_url():
            issues.append(ConfigIssue("auth_supabase_url_missing", "SUPABASE_URL is required when AUTH_ENABLED=true.", "error"))
        if not supabase_jwks_url() and not supabase_jwt_secret():
            issues.append(ConfigIssue("auth_verifier_missing", "SUPABASE_JWKS_URL or legacy SUPABASE_JWT_SECRET is required when AUTH_ENABLED=true.", "error"))

    if publishing_enabled():
        if database_backend() != "supabase":
            issues.append(ConfigIssue("publishing_requires_database", "Publishing requires DATABASE_BACKEND=supabase.", "error"))
        if devto_publishing_enabled() and not devto_api_key():
            issues.append(ConfigIssue("devto_api_key_missing", "DEVTO_API_KEY is required when DEVTO_PUBLISHING_ENABLED=true.", "error"))

    if production:
        if not auth_enabled():
            issues.append(ConfigIssue("production_auth_disabled", "AUTH_ENABLED should be true in production.", "error"))
        if dev_auth_bypass_enabled():
            issues.append(ConfigIssue("production_dev_bypass", "DEV_AUTH_BYPASS must be false in production.", "error"))
        if "*" in cors_origins():
            issues.append(ConfigIssue("production_wildcard_cors", "Wildcard CORS is not allowed for production readiness.", "error"))
        if projectx_storage_mode() == "local":
            issues.append(ConfigIssue("production_local_storage", "Production should use hybrid or supabase storage mode.", "warning"))

    return issues


def log_startup_validation() -> None:
    issues = validate_static_config()
    for issue in issues:
        if issue.severity == "error":
            logger.error("Config validation issue [%s]: %s", issue.code, issue.message)
        else:
            logger.warning("Config validation issue [%s]: %s", issue.code, issue.message)
    if _is_production() and any(issue.severity == "error" for issue in issues):
        raise RuntimeError("Critical production configuration is invalid. See startup logs for issue codes.")


def get_readiness_status() -> tuple[int, dict[str, Any]]:
    issues = validate_static_config()
    storage_health = get_storage_health()
    checks: dict[str, Any] = {
        "static_config": "ok" if not any(issue.severity == "error" for issue in issues) else "error",
        "auth_config": "ok" if not auth_enabled() or (supabase_url() and (supabase_jwks_url() or supabase_jwt_secret())) else "error",
        "publishing": "disabled",
        "publishing_queue": "disabled",
        "database": storage_health.get("supabase", {}).get("database", "unknown"),
        "pgvector": storage_health.get("supabase", {}).get("pgvector", "unknown"),
        "storage": storage_health.get("supabase", {}).get("storage", "unknown"),
        "semantic_memory": storage_health.get("supabase", {}).get("semantic_memory", "unknown"),
    }
    if not is_supabase_database_enabled():
        checks["database"] = "disabled"
    if vector_backend() != "pgvector":
        checks["pgvector"] = "disabled"
    if file_storage_backend() != "supabase":
        checks["storage"] = "disabled"
    if memory_backend() != "supabase":
        checks["semantic_memory"] = "disabled"
    if publishing_enabled():
        if devto_publishing_enabled():
            checks["publishing"] = "ok" if devto_api_key() else "missing_api_key"
        else:
            checks["publishing"] = "disabled"
        if publishing_queue_enabled():
            checks["publishing_queue"] = "manual" if publishing_queue_manual_only() else "enabled"

    critical_failed = any(issue.severity == "error" for issue in issues)
    for name, value in checks.items():
        if name == "static_config":
            continue
        if value in CRITICAL_STATUSES:
            critical_failed = True

    payload = {
        "status": "not_ready" if critical_failed else "ready",
        "environment": app_env(),
        "storage_mode": projectx_storage_mode(),
        "database_backend": database_backend(),
        "vector_backend": vector_backend(),
        "file_storage_backend": file_storage_backend(),
        "memory_backend": memory_backend(),
        "auth_enabled": auth_enabled(),
        "checks": checks,
        "issues": [issue.as_dict() for issue in issues],
    }
    return (503 if critical_failed else 200), payload
