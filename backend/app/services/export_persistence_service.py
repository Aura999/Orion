from __future__ import annotations

import logging
import mimetypes
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from app.config.settings import (
    database_backend,
    file_storage_backend,
    is_supabase_file_storage_enabled,
    projectx_storage_mode,
    supabase_storage_exports_bucket,
)
from app.services.supabase_service import get_admin_client, is_configured

logger = logging.getLogger(__name__)

SIGNED_URL_TTL_SECONDS = 3600


def is_enabled() -> bool:
    return is_supabase_file_storage_enabled()


def _database_enabled() -> bool:
    return projectx_storage_mode() in {"hybrid", "supabase"} or database_backend() == "supabase"


def _safe_filename(filename: str) -> str:
    name = Path(filename or "projectx-export").name
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", name).strip("._")
    return stem[:140] or "projectx-export"


def _safe_path_segment(value: str | None, fallback: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(value or "").strip()).strip("._")
    return cleaned[:80] or fallback


def _uuid_or_none(value: Any) -> str | None:
    if not value:
        return None
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError):
        return None


def _signed_url_from_response(response: Any) -> str | None:
    if isinstance(response, dict):
        return (
            response.get("signedURL")
            or response.get("signed_url")
            or response.get("signedUrl")
            or response.get("url")
        )
    return (
        getattr(response, "signed_url", None)
        or getattr(response, "signedURL", None)
        or getattr(response, "signedUrl", None)
    )


def _content_type(filename: str, export_format: str) -> str:
    if export_format == "markdown":
        return "text/markdown"
    if export_format == "pdf":
        return "application/pdf"
    if export_format == "docx":
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return mimetypes.guess_type(filename)[0] or "application/octet-stream"


def upload_export_file(
    *,
    user_id: str,
    local_path: str | Path,
    export_format: str,
    filename: str,
    title: str | None = None,
    conversation_id: str | None = None,
    message_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    local_export_id: str | None = None,
) -> dict[str, Any]:
    if not is_enabled():
        return {"enabled": False}
    if not is_configured():
        raise RuntimeError("Supabase Storage is not configured.")
    if not _database_enabled():
        raise RuntimeError("Supabase export storage requires DATABASE_BACKEND=supabase.")

    path = Path(local_path)
    if not path.exists() or not path.is_file():
        raise RuntimeError("Export file is not available for upload.")

    export_id = str(uuid4())
    bucket = supabase_storage_exports_bucket()
    safe_filename = _safe_filename(filename)
    conversation_segment = _safe_path_segment(_uuid_or_none(conversation_id), "standalone")
    storage_path = f"users/{user_id}/exports/{conversation_segment}/{export_id}/{safe_filename}"
    content_type = _content_type(safe_filename, export_format)
    size_bytes = path.stat().st_size
    client = get_admin_client()

    client.storage.from_(bucket).upload(
        storage_path,
        path.read_bytes(),
        file_options={"content-type": content_type},
    )

    row_metadata = {
        **(metadata or {}),
        "title": title,
        "local_export_id": local_export_id,
        "content_type": content_type,
        "generated_by": "ProjectX AI Studio",
    }
    row = {
        "id": export_id,
        "user_id": user_id,
        "conversation_id": _uuid_or_none(conversation_id),
        "message_id": _uuid_or_none(message_id),
        "format": export_format,
        "filename": safe_filename,
        "storage_bucket": bucket,
        "storage_path": storage_path,
        "size_bytes": size_bytes,
        "metadata": row_metadata,
    }
    client.table("exports").insert(row).execute()
    signed_url = create_signed_export_url(user_id=user_id, export_id=export_id)
    return {
        "enabled": True,
        "export_id": export_id,
        "filename": safe_filename,
        "storage_bucket": bucket,
        "storage_path": storage_path,
        "download_url": signed_url,
        "expires_in": SIGNED_URL_TTL_SECONDS,
    }


def get_export(user_id: str, export_id: str) -> dict[str, Any] | None:
    if not _uuid_or_none(export_id):
        return None
    client = get_admin_client()
    response = (
        client.table("exports")
        .select("*")
        .eq("user_id", user_id)
        .eq("id", export_id)
        .limit(1)
        .execute()
    )
    rows = response.data or []
    return rows[0] if rows else None


def create_signed_export_url(user_id: str, export_id: str, expires_in: int = SIGNED_URL_TTL_SECONDS) -> str | None:
    export = get_export(user_id, export_id)
    if not export:
        return None
    bucket = export.get("storage_bucket") or supabase_storage_exports_bucket()
    storage_path = export.get("storage_path")
    if not storage_path:
        return None
    response = get_admin_client().storage.from_(bucket).create_signed_url(storage_path, expires_in)
    return _signed_url_from_response(response)
