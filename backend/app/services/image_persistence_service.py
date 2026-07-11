from __future__ import annotations

import logging
import mimetypes
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from app.config.settings import (
    database_backend,
    is_supabase_file_storage_enabled,
    projectx_storage_mode,
    supabase_storage_images_bucket,
)
from app.services.supabase_service import get_admin_client, is_configured

logger = logging.getLogger(__name__)

SIGNED_URL_TTL_SECONDS = 3600


def is_enabled() -> bool:
    return is_supabase_file_storage_enabled()


def _database_enabled() -> bool:
    return projectx_storage_mode() in {"hybrid", "supabase"} or database_backend() == "supabase"


def _safe_filename(filename: str) -> str:
    name = Path(filename or "projectx-image.png").name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", name).strip("._")
    return cleaned[:140] or "projectx-image.png"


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


def upload_generated_image(
    *,
    user_id: str,
    local_path: str | Path,
    filename: str,
    prompt: str | None = None,
    alt_text: str | None = None,
    conversation_id: str | None = None,
    message_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not is_enabled():
        return {"enabled": False}
    if not is_configured():
        raise RuntimeError("Supabase Storage is not configured.")
    if not _database_enabled():
        raise RuntimeError("Supabase image storage requires DATABASE_BACKEND=supabase.")

    path = Path(local_path)
    if not path.exists() or not path.is_file():
        raise RuntimeError("Generated image file is not available for upload.")

    image_id = str(uuid4())
    bucket = supabase_storage_images_bucket()
    safe_filename = _safe_filename(filename)
    conversation_segment = _safe_path_segment(_uuid_or_none(conversation_id), "standalone")
    storage_path = f"users/{user_id}/images/{conversation_segment}/{image_id}/{safe_filename}"
    content_type = mimetypes.guess_type(safe_filename)[0] or "image/png"
    size_bytes = path.stat().st_size
    client = get_admin_client()

    client.storage.from_(bucket).upload(
        storage_path,
        path.read_bytes(),
        file_options={"content-type": content_type},
    )
    row = {
        "id": image_id,
        "user_id": user_id,
        "conversation_id": _uuid_or_none(conversation_id),
        "message_id": _uuid_or_none(message_id),
        "filename": safe_filename,
        "storage_bucket": bucket,
        "storage_path": storage_path,
        "prompt": (prompt or "")[:4000] if prompt else None,
        "alt_text": alt_text,
        "metadata": {
            **(metadata or {}),
            "content_type": content_type,
            "size_bytes": size_bytes,
            "generated_by": "ProjectX AI Studio",
        },
    }
    client.table("generated_images").insert(row).execute()
    signed_url = create_signed_image_url(user_id=user_id, image_id=image_id)
    return {
        "enabled": True,
        "image_id": image_id,
        "filename": safe_filename,
        "storage_bucket": bucket,
        "storage_path": storage_path,
        "image_url": signed_url,
        "expires_in": SIGNED_URL_TTL_SECONDS,
    }


def get_image(user_id: str, image_id: str) -> dict[str, Any] | None:
    if not _uuid_or_none(image_id):
        return None
    response = (
        get_admin_client()
        .table("generated_images")
        .select("*")
        .eq("user_id", user_id)
        .eq("id", image_id)
        .limit(1)
        .execute()
    )
    rows = response.data or []
    return rows[0] if rows else None


def create_signed_image_url(user_id: str, image_id: str, expires_in: int = SIGNED_URL_TTL_SECONDS) -> str | None:
    image = get_image(user_id, image_id)
    if not image:
        return None
    bucket = image.get("storage_bucket") or supabase_storage_images_bucket()
    storage_path = image.get("storage_path")
    if not storage_path:
        return None
    response = get_admin_client().storage.from_(bucket).create_signed_url(storage_path, expires_in)
    return _signed_url_from_response(response)
