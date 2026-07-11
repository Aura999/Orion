from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from app.config.settings import (
    database_backend,
    file_storage_backend,
    supabase_storage_uploads_bucket,
)
from app.services.supabase_service import get_admin_client, is_configured as supabase_is_configured

logger = logging.getLogger(__name__)


def database_enabled() -> bool:
    return database_backend() == "supabase"


def file_storage_enabled() -> bool:
    return file_storage_backend() == "supabase"


def _safe_filename(filename: str | None) -> str:
    basename = Path(filename or "document.pdf").name.strip() or "document.pdf"
    basename = re.sub(r"[\x00-\x1f\x7f]+", "", basename)
    basename = re.sub(r"[\\/]+", "-", basename)
    basename = re.sub(r"\s+", "_", basename).strip("._-")
    if not basename.lower().endswith(".pdf"):
        basename = f"{basename}.pdf"
    if len(basename) > 140:
        stem = Path(basename).stem[:125].rstrip("._-") or "document"
        basename = f"{stem}.pdf"
    return basename or "document.pdf"


def _client():
    if not supabase_is_configured():
        raise RuntimeError("Supabase document persistence is not configured.")
    return get_admin_client()


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    return data if isinstance(data, list) else []


def _row(response: Any) -> dict[str, Any]:
    rows = _rows(response)
    return rows[0] if rows else {}


def storage_path_for(user_id: str, local_document_id: str, filename: str) -> str:
    return f"users/{user_id}/documents/{local_document_id}/{_safe_filename(filename)}"


def create_document_record(
    *,
    user_id: str,
    local_document_id: str,
    filename: str,
    original_filename: str | None = None,
    size_bytes: int | None = None,
    status: str = "indexing",
    storage_bucket: str | None = None,
    storage_path: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if not database_enabled():
        return None
    payload = {
        "user_id": user_id,
        "filename": _safe_filename(filename),
        "original_filename": original_filename or filename,
        "mime_type": "application/pdf",
        "size_bytes": size_bytes,
        "storage_bucket": storage_bucket,
        "storage_path": storage_path,
        "status": status,
        "metadata": {
            **(metadata or {}),
            "local_document_id": local_document_id,
        },
    }
    response = _client().table("documents").insert(payload).execute()
    return _row(response) or None


def update_document_record(
    *,
    user_id: str,
    supabase_document_id: str | None,
    status: str | None = None,
    page_count: int | None = None,
    chunk_count: int | None = None,
    size_bytes: int | None = None,
    storage_bucket: str | None = None,
    storage_path: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if not database_enabled() or not supabase_document_id:
        return None
    updates: dict[str, Any] = {}
    if status is not None:
        updates["status"] = status
    if page_count is not None:
        updates["page_count"] = page_count
    if chunk_count is not None:
        updates["chunk_count"] = chunk_count
    if size_bytes is not None:
        updates["size_bytes"] = size_bytes
    if storage_bucket is not None:
        updates["storage_bucket"] = storage_bucket
    if storage_path is not None:
        updates["storage_path"] = storage_path
    if metadata is not None:
        current = get_document_record(user_id=user_id, supabase_document_id=supabase_document_id) or {}
        current_metadata = current.get("metadata") if isinstance(current.get("metadata"), dict) else {}
        updates["metadata"] = {**current_metadata, **metadata}
    if not updates:
        return None
    response = (
        _client()
        .table("documents")
        .update(updates)
        .eq("user_id", user_id)
        .eq("id", supabase_document_id)
        .execute()
    )
    return _row(response) or None


def mark_document_failed(*, user_id: str, supabase_document_id: str | None, error: str) -> None:
    if not supabase_document_id:
        return
    try:
        update_document_record(
            user_id=user_id,
            supabase_document_id=supabase_document_id,
            status="failed",
            metadata={"error": str(error)[:500]},
        )
    except Exception as exc:
        logger.info("Could not mark Supabase document failed document_id=%s error=%s", supabase_document_id, type(exc).__name__)


def upload_pdf_file(*, user_id: str, local_document_id: str, filename: str, path: Path) -> dict[str, str] | None:
    if not file_storage_enabled():
        return None
    bucket = supabase_storage_uploads_bucket()
    storage_path = storage_path_for(user_id, local_document_id, filename)
    with path.open("rb") as file:
        data = file.read()
    _client().storage.from_(bucket).upload(
        storage_path,
        data,
        file_options={"content-type": "application/pdf", "upsert": "true"},
    )
    return {"bucket": bucket, "path": storage_path}


def list_documents(user_id: str, limit: int = 100) -> list[dict[str, Any]]:
    if not database_enabled():
        return []
    response = (
        _client()
        .table("documents")
        .select("*")
        .eq("user_id", user_id)
        .neq("status", "deleted")
        .order("uploaded_at", desc=True)
        .limit(max(1, min(int(limit or 100), 200)))
        .execute()
    )
    return _rows(response)


def get_document_record(*, user_id: str, supabase_document_id: str) -> dict[str, Any] | None:
    if not database_enabled():
        return None
    response = (
        _client()
        .table("documents")
        .select("*")
        .eq("user_id", user_id)
        .eq("id", supabase_document_id)
        .limit(1)
        .execute()
    )
    return _row(response) or None


def format_document(row: dict[str, Any]) -> dict[str, Any]:
    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    local_document_id = metadata.get("local_document_id")
    return {
        "document_id": local_document_id or row.get("id"),
        "supabase_document_id": row.get("id"),
        "filename": row.get("filename") or row.get("original_filename") or "document.pdf",
        "original_filename": row.get("original_filename"),
        "page_count": row.get("page_count"),
        "pages": row.get("page_count"),
        "chunk_count": row.get("chunk_count"),
        "chunks_indexed": row.get("chunk_count"),
        "status": "indexed" if row.get("status") == "ready" else row.get("status"),
        "ready": row.get("status") == "ready",
        "storage_bucket": row.get("storage_bucket"),
        "storage_path": row.get("storage_path"),
        "uploaded_at": row.get("uploaded_at"),
        "user_id": row.get("user_id"),
    }
