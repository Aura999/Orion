from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.services.auth_service import CurrentUser, get_current_user
from app.services.export_persistence_service import (
    create_signed_export_url,
    is_enabled as supabase_export_storage_enabled,
    upload_export_file,
)
from app.services.export_service import MAX_EXPORT_CHARS, create_export, get_export_file, list_exports
from app.utils.observability import add_trace_outputs, trace_block

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/exports", tags=["exports"])

MEDIA_TYPES = {
    "markdown": "text/markdown",
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class ExportRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=MAX_EXPORT_CHARS)
    format: Literal["markdown", "pdf", "docx"]
    title: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


@router.post("")
async def create_export_endpoint(payload: ExportRequest, current_user: CurrentUser = Depends(get_current_user)):
    with trace_block(
        "projectx.export.request",
        metadata={
            "format": payload.format,
            "content_length": len(payload.content or ""),
            "route_type": payload.metadata.get("route_type"),
            "user_id": current_user.user_id,
        },
    ) as run:
        try:
            metadata = {**(payload.metadata or {}), "user_id": current_user.user_id}
            record = create_export(
                content=payload.content,
                export_format=payload.format,
                title=payload.title,
                metadata=metadata,
            )
        except ValueError as exc:
            add_trace_outputs(run, success=False, error=str(exc))
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except RuntimeError as exc:
            logger.warning("Export dependency/runtime failure: %s", exc)
            add_trace_outputs(run, success=False, error=str(exc))
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Export creation failed.")
            add_trace_outputs(run, success=False, error=type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Export failed. Please try again.",
            ) from exc

        persisted_export: dict[str, Any] | None = None
        if supabase_export_storage_enabled():
            try:
                persisted_export = upload_export_file(
                    user_id=current_user.user_id,
                    local_path=record.file_path,
                    export_format=record.format,
                    filename=record.filename,
                    title=record.title,
                    conversation_id=metadata.get("conversation_id"),
                    message_id=metadata.get("message_id"),
                    metadata={
                        "route_type": metadata.get("route_type"),
                        "intent": metadata.get("intent"),
                        "document_type": metadata.get("document_type"),
                        "sources_count": metadata.get("sources_count") or metadata.get("source_count"),
                        "evaluation_overall": (
                            ((metadata.get("evaluation") or {}).get("scores") or {}).get("overall")
                            if isinstance(metadata.get("evaluation"), dict)
                            else None
                        ),
                        "evaluation_passed": (
                            metadata.get("evaluation", {}).get("passed")
                            if isinstance(metadata.get("evaluation"), dict)
                            else None
                        ),
                    },
                    local_export_id=record.export_id,
                )
                add_trace_outputs(run, supabase_export_id=persisted_export.get("export_id"), supabase_export_uploaded=True)
            except Exception as exc:
                logger.warning("Supabase export persistence failed export_id=%s error=%s", record.export_id, type(exc).__name__)
                add_trace_outputs(run, supabase_export_uploaded=False, supabase_export_error=type(exc).__name__)

        add_trace_outputs(run, success=True, export_id=record.export_id, filename=record.filename)
        return {
            "export_id": (persisted_export or {}).get("export_id") or record.export_id,
            "format": record.format,
            "filename": (persisted_export or {}).get("filename") or record.filename,
            "download_url": (persisted_export or {}).get("download_url") or f"/api/exports/{record.export_id}/download",
            "expires_in": (persisted_export or {}).get("expires_in"),
            "created_at": record.created_at,
        }


@router.get("/{export_id}/download-url")
async def get_export_download_url(export_id: str, current_user: CurrentUser = Depends(get_current_user)):
    if not supabase_export_storage_enabled():
        record = get_export_file(export_id)
        if record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found.")
        return {
            "export_id": record.export_id,
            "filename": record.filename,
            "download_url": f"/api/exports/{record.export_id}/download",
            "expires_in": None,
        }
    try:
        signed_url = create_signed_export_url(user_id=current_user.user_id, export_id=export_id)
    except Exception as exc:
        logger.warning("Could not create signed export URL export_id=%s error=%s", export_id, type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Could not create export download URL.") from exc
    if not signed_url:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found.")
    return {"export_id": export_id, "download_url": signed_url, "expires_in": 3600}


@router.get("/{export_id}/download")
async def download_export(export_id: str, current_user: CurrentUser = Depends(get_current_user)):
    with trace_block("projectx.export.download", metadata={"export_id": export_id}) as run:
        record = get_export_file(export_id)
        if record is None:
            add_trace_outputs(run, success=False, error="not_found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found.")

        logger.info("Download requested export_id=%s format=%s", record.export_id, record.format)
        add_trace_outputs(run, success=True, format=record.format, filename=record.filename)
        return FileResponse(
            path=Path(record.file_path),
            media_type=MEDIA_TYPES.get(record.format, "application/octet-stream"),
            filename=record.filename,
        )


@router.get("")
async def get_recent_exports(limit: int = 50, current_user: CurrentUser = Depends(get_current_user)):
    bounded_limit = max(1, min(limit, 100))
    return {"success": True, "exports": list_exports(limit=bounded_limit)}
