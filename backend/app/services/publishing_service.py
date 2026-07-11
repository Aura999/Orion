from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from app.config.settings import (
    database_backend,
    devto_default_publish_mode,
    devto_publishing_enabled,
    publishing_enabled,
)
from app.schemas.publishing import CreatePublishingJobRequest, clean_tags
from app.services.publishers.devto_publisher import DevtoPublishingError, publish_article
from app.services.supabase_service import get_admin_client, is_configured

logger = logging.getLogger(__name__)
DEVTO_DASHBOARD_URL = "https://dev.to/dashboard"


class PublishingError(RuntimeError):
    pass


class PublishingDisabled(PublishingError):
    pass


def is_enabled() -> bool:
    return publishing_enabled()


def _timestamp() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return str(value)


def _require_enabled() -> None:
    if not publishing_enabled():
        raise PublishingDisabled("Publishing is disabled.")
    if database_backend() != "supabase":
        raise PublishingDisabled("Publishing requires Supabase database mode.")
    if not is_configured():
        raise PublishingDisabled("Publishing persistence is not configured.")


def _client():
    _require_enabled()
    return get_admin_client()


def _row(response: Any) -> dict[str, Any]:
    data = getattr(response, "data", None)
    if isinstance(data, list):
        return data[0] if data else {}
    return data if isinstance(data, dict) else {}


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    return data if isinstance(data, list) else []


def _uuid_or_none(value: Any) -> str | None:
    if not value:
        return None
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError):
        return None


def _verify_message_ownership(user_id: str, message_id: str | None) -> dict[str, Any] | None:
    safe_message_id = _uuid_or_none(message_id)
    if not safe_message_id:
        return None
    response = (
        _client()
        .table("messages")
        .select("id, conversation_id, content, role")
        .eq("user_id", user_id)
        .eq("id", safe_message_id)
        .limit(1)
        .execute()
    )
    row = _row(response)
    if not row:
        raise PublishingError("Message was not found for this user.")
    return row


def _format_job(row: dict[str, Any]) -> dict[str, Any]:
    publish_mode = row.get("publish_mode")
    external_url = row.get("external_url")
    is_publicly_viewable = bool(publish_mode == "published" and external_url)
    return {
        "id": row.get("id"),
        "platform": row.get("platform"),
        "status": row.get("status"),
        "title": row.get("title"),
        "publish_mode": publish_mode,
        "external_url": external_url,
        "external_post_id": row.get("external_post_id"),
        "dashboard_url": DEVTO_DASHBOARD_URL if row.get("platform") == "devto" else None,
        "is_publicly_viewable": is_publicly_viewable,
        "error_message": row.get("error_message"),
        "created_at": row.get("created_at"),
        "approved_at": row.get("approved_at"),
        "published_at": row.get("published_at"),
        "failed_at": row.get("failed_at"),
        "scheduled_for": row.get("scheduled_for"),
        "timezone": row.get("timezone"),
        "schedule_status": row.get("schedule_status") or "unscheduled",
        "queued_at": row.get("queued_at"),
        "processing_started_at": row.get("processing_started_at"),
        "cancelled_at": row.get("cancelled_at"),
        "cancellation_reason": row.get("cancellation_reason"),
        "conversation_id": row.get("conversation_id"),
        "message_id": row.get("message_id"),
    }


def create_event(user_id: str, job_id: str, event_type: str, message: str | None = None, metadata: dict[str, Any] | None = None) -> None:
    try:
        _client().table("publishing_events").insert(
            {
                "user_id": user_id,
                "job_id": job_id,
                "event_type": event_type,
                "message": message,
                "metadata": metadata or {},
            }
        ).execute()
    except Exception as exc:
        logger.info("Could not write publishing event job_id=%s error=%s", job_id, type(exc).__name__)


def create_job(user_id: str, payload: CreatePublishingJobRequest) -> dict[str, Any]:
    _require_enabled()
    if payload.platform != "devto":
        raise PublishingError("Only DEV.to publishing is supported in this phase.")

    message = _verify_message_ownership(user_id, payload.message_id)
    conversation_id = _uuid_or_none(payload.conversation_id) or (message or {}).get("conversation_id")
    message_id = _uuid_or_none(payload.message_id)
    publish_mode = payload.publish_mode or devto_default_publish_mode()
    source_content = (message or {}).get("content") or ""
    row = {
        "user_id": user_id,
        "conversation_id": _uuid_or_none(conversation_id),
        "message_id": message_id,
        "platform": payload.platform,
        "title": payload.title.strip(),
        "content_markdown": payload.content_markdown,
        "tags": clean_tags(payload.tags),
        "canonical_url": payload.canonical_url,
        "cover_image_url": payload.cover_image_url,
        "publish_mode": publish_mode,
        "status": "pending_approval",
        "request_payload": {
            "platform": payload.platform,
            "publish_mode": publish_mode,
            "tags": clean_tags(payload.tags),
            "has_canonical_url": bool(payload.canonical_url),
            "has_cover_image_url": bool(payload.cover_image_url),
        },
        "metadata": {
            "approval_required": True,
            "source": "projectx_publish_modal",
            "source_message_content_length": len(source_content) if message else None,
            "content_modified_from_message": bool(message and source_content != payload.content_markdown),
        },
    }
    response = _client().table("publishing_jobs").insert(row).execute()
    job = _row(response)
    if not job:
        raise PublishingError("Publishing job was not created.")
    create_event(user_id, job["id"], "job_created", "Publishing job created and awaiting approval.")
    return _format_job(job)


def schedule_job(user_id: str, payload: Any) -> dict[str, Any]:
    _require_enabled()
    if getattr(payload, "approved", False) is not True:
        raise PublishingError("Scheduling requires explicit approval.")
    if payload.platform != "devto":
        raise PublishingError("Only DEV.to publishing is supported in this phase.")

    message = _verify_message_ownership(user_id, payload.message_id)
    conversation_id = _uuid_or_none(payload.conversation_id) or (message or {}).get("conversation_id")
    message_id = _uuid_or_none(payload.message_id)
    publish_mode = payload.publish_mode or devto_default_publish_mode()
    scheduled_for = payload.scheduled_for
    if scheduled_for.tzinfo is None:
        scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)
    source_content = (message or {}).get("content") or ""
    row = {
        "user_id": user_id,
        "conversation_id": _uuid_or_none(conversation_id),
        "message_id": message_id,
        "platform": payload.platform,
        "title": payload.title.strip(),
        "content_markdown": payload.content_markdown,
        "tags": clean_tags(payload.tags),
        "canonical_url": payload.canonical_url,
        "cover_image_url": payload.cover_image_url,
        "publish_mode": publish_mode,
        "status": "approved",
        "approved_at": _timestamp(),
        "scheduled_for": scheduled_for.astimezone(timezone.utc).isoformat(),
        "timezone": payload.timezone,
        "schedule_status": "scheduled",
        "request_payload": {
            "platform": payload.platform,
            "publish_mode": publish_mode,
            "tags": clean_tags(payload.tags),
            "scheduled_for": scheduled_for.astimezone(timezone.utc).isoformat(),
            "timezone": payload.timezone,
            "has_canonical_url": bool(payload.canonical_url),
            "has_cover_image_url": bool(payload.cover_image_url),
        },
        "metadata": {
            "approval_required": True,
            "scheduled": True,
            "source": "projectx_publish_modal",
            "source_message_content_length": len(source_content) if message else None,
            "content_modified_from_message": bool(message and source_content != payload.content_markdown),
        },
    }
    response = _client().table("publishing_jobs").insert(row).execute()
    job = _row(response)
    if not job:
        raise PublishingError("Publishing job was not scheduled.")
    create_event(user_id, job["id"], "scheduled", "User approved and scheduled publishing.", {"scheduled_for": row["scheduled_for"]})
    return _format_job(job)


def get_job(user_id: str, job_id: str) -> dict[str, Any] | None:
    safe_job_id = _uuid_or_none(job_id)
    if not safe_job_id:
        return None
    response = (
        _client()
        .table("publishing_jobs")
        .select("*")
        .eq("user_id", user_id)
        .eq("id", safe_job_id)
        .limit(1)
        .execute()
    )
    row = _row(response)
    return row or None


def list_jobs(
    user_id: str,
    limit: int = 50,
    status: str | None = None,
    platform: str | None = None,
    schedule_status: str | None = None,
) -> list[dict[str, Any]]:
    query = _client().table("publishing_jobs").select("*").eq("user_id", user_id)
    if status:
        query = query.eq("status", status)
    if platform:
        query = query.eq("platform", platform)
    if schedule_status:
        query = query.eq("schedule_status", schedule_status)
    response = query.order("created_at", desc=True).limit(max(1, min(int(limit or 50), 100))).execute()
    return [_format_job(row) for row in _rows(response)]


def list_calendar_jobs(
    user_id: str,
    start: str | None = None,
    end: str | None = None,
    platform: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    query = _client().table("publishing_jobs").select("*").eq("user_id", user_id)
    if start:
        query = query.gte("scheduled_for", start)
    if end:
        query = query.lte("scheduled_for", end)
    if platform:
        query = query.eq("platform", platform)
    if status:
        query = query.eq("schedule_status", status)
    response = query.not_.is_("scheduled_for", "null").order("scheduled_for").limit(200).execute()
    return [_format_job(row) for row in _rows(response)]


def list_due_jobs(user_id: str, limit: int = 50) -> list[dict[str, Any]]:
    response = (
        _client()
        .table("publishing_jobs")
        .select("*")
        .eq("user_id", user_id)
        .in_("schedule_status", ["scheduled", "due"])
        .lte("scheduled_for", _now_utc().isoformat())
        .order("scheduled_for")
        .limit(max(1, min(int(limit or 50), 100)))
        .execute()
    )
    return [_format_job(row) for row in _rows(response)]


def list_job_events(user_id: str, job_id: str) -> list[dict[str, Any]]:
    job = get_job(user_id, job_id)
    if not job:
        raise PublishingError("Publishing job was not found.")
    response = (
        _client()
        .table("publishing_events")
        .select("event_type, message, metadata, created_at")
        .eq("user_id", user_id)
        .eq("job_id", job["id"])
        .order("created_at")
        .execute()
    )
    return _rows(response)


def cancel_job(user_id: str, job_id: str) -> dict[str, Any]:
    job = get_job(user_id, job_id)
    if not job:
        raise PublishingError("Publishing job was not found.")
    if job.get("status") == "published":
        raise PublishingError("Published jobs cannot be cancelled from ProjectX.")
    schedule_status = job.get("schedule_status") or "unscheduled"
    if job.get("status") != "pending_approval" and schedule_status not in {"scheduled", "due"}:
        raise PublishingError("Only pending or scheduled publishing jobs can be cancelled.")
    updates = {"status": "cancelled"}
    if schedule_status != "unscheduled":
        updates.update({"schedule_status": "cancelled", "cancelled_at": _timestamp()})
    cancelled = _update_job(user_id, job["id"], updates)
    create_event(user_id, job["id"], "cancelled", "Publishing job cancelled before publishing.")
    return _format_job(cancelled)


def cancel_scheduled_job(user_id: str, job_id: str, reason: str | None = None) -> dict[str, Any]:
    job = get_job(user_id, job_id)
    if not job:
        raise PublishingError("Publishing job was not found.")
    if job.get("status") == "published":
        raise PublishingError("Published jobs cannot be cancelled from ProjectX.")
    if (job.get("schedule_status") or "unscheduled") not in {"scheduled", "due"}:
        raise PublishingError("Only scheduled or due jobs can be cancelled.")
    cancelled = _update_job(
        user_id,
        job["id"],
        {
            "status": "cancelled",
            "schedule_status": "cancelled",
            "cancelled_at": _timestamp(),
            "cancellation_reason": (reason or "").strip() or None,
        },
    )
    create_event(user_id, job["id"], "cancelled", "Scheduled publishing job cancelled.", {"reason": reason})
    return _format_job(cancelled)


def update_schedule(user_id: str, job_id: str, payload: Any) -> dict[str, Any]:
    job = get_job(user_id, job_id)
    if not job:
        raise PublishingError("Publishing job was not found.")
    if job.get("status") == "published":
        raise PublishingError("Published jobs cannot be rescheduled.")
    if (job.get("schedule_status") or "unscheduled") not in {"scheduled", "due"}:
        raise PublishingError("Only scheduled jobs can be rescheduled.")
    scheduled_for = payload.scheduled_for
    if scheduled_for.tzinfo is None:
        scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)
    updated = _update_job(
        user_id,
        job["id"],
        {
            "scheduled_for": scheduled_for.astimezone(timezone.utc).isoformat(),
            "timezone": payload.timezone,
            "schedule_status": "scheduled",
        },
    )
    create_event(user_id, job["id"], "rescheduled", "Scheduled publishing time updated.", {"scheduled_for": updated.get("scheduled_for")})
    return _format_job(updated)


def _update_job(user_id: str, job_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    response = (
        _client()
        .table("publishing_jobs")
        .update(updates)
        .eq("user_id", user_id)
        .eq("id", job_id)
        .execute()
    )
    row = _row(response)
    if not row:
        raise PublishingError("Publishing job could not be updated.")
    return row


def _publish_job_row(user_id: str, job: dict[str, Any], from_queue: bool = False) -> dict[str, Any]:
    if job.get("status") == "published" or job.get("external_post_id"):
        raise PublishingError("Publishing job has already been published.")
    if job.get("platform") != "devto":
        raise PublishingError("Only DEV.to publishing is supported in this phase.")
    if not devto_publishing_enabled():
        raise PublishingError("DEV.to publishing is disabled.")

    schedule_updates = {}
    if from_queue or (job.get("schedule_status") or "unscheduled") in {"scheduled", "due"}:
        schedule_updates = {"schedule_status": "processing", "processing_started_at": _timestamp()}
    _update_job(user_id, job["id"], {"status": "publishing", **schedule_updates})
    create_event(user_id, job["id"], "publishing", "Publishing request sent to DEV.to.")

    try:
        result = publish_article(
            title=job["title"],
            content_markdown=job["content_markdown"],
            tags=job.get("tags") or [],
            publish_mode=job.get("publish_mode") or "draft",
            canonical_url=job.get("canonical_url"),
            cover_image_url=job.get("cover_image_url"),
        )
    except DevtoPublishingError as exc:
        failed_updates = {
            "status": "failed",
            "failed_at": _timestamp(),
            "error_message": str(exc),
            "response_payload": {"error": "devto_publish_failed"},
        }
        if schedule_updates:
            failed_updates["schedule_status"] = "failed"
        failed = _update_job(user_id, job["id"], failed_updates)
        create_event(user_id, job["id"], "failed", str(exc))
        return _format_job(failed)

    published_updates = {
        "status": "published",
        "published_at": _timestamp(),
        "external_post_id": result.external_post_id,
        "external_url": result.external_url,
        "response_payload": {
            **result.response_payload,
            "projectx": {
                "dashboard_url": DEVTO_DASHBOARD_URL,
                "is_publicly_viewable": job.get("publish_mode") == "published",
            },
        },
        "error_message": None,
        "metadata": {
            **(job.get("metadata") or {}),
            "dashboard_url": DEVTO_DASHBOARD_URL,
            "is_publicly_viewable": job.get("publish_mode") == "published",
        },
    }
    if schedule_updates:
        published_updates["schedule_status"] = "completed"
    published = _update_job(user_id, job["id"], published_updates)
    create_event(user_id, job["id"], "published", "DEV.to publishing completed.", {"external_url": result.external_url})
    return _format_job(published)


def approve_and_publish_job(user_id: str, job_id: str, approved: bool) -> dict[str, Any]:
    if approved is not True:
        raise PublishingError("Publishing requires explicit approval.")
    job = get_job(user_id, job_id)
    if not job:
        raise PublishingError("Publishing job was not found.")
    if job.get("status") not in {"pending_approval", "failed"}:
        raise PublishingError("Publishing job is not awaiting approval.")

    approved_at = _timestamp()
    approved_job = _update_job(user_id, job["id"], {"status": "approved", "approved_at": approved_at})
    create_event(user_id, job["id"], "approved", "User explicitly approved publishing.")
    return _publish_job_row(user_id, approved_job)


def publish_scheduled_job_now(user_id: str, job_id: str) -> dict[str, Any]:
    job = get_job(user_id, job_id)
    if not job:
        raise PublishingError("Publishing job was not found.")
    if job.get("status") not in {"approved", "failed"}:
        raise PublishingError("Only approved scheduled jobs can be published.")
    if (job.get("schedule_status") or "unscheduled") not in {"scheduled", "due", "failed"}:
        raise PublishingError("Job is not scheduled for publishing.")
    if (job.get("schedule_status") or "unscheduled") == "scheduled" and job.get("scheduled_for"):
        _update_job(user_id, job["id"], {"schedule_status": "due", "queued_at": _timestamp()})
        create_event(user_id, job["id"], "due", "Scheduled job manually queued for publishing.")
        job = get_job(user_id, job_id) or job
    return _publish_job_row(user_id, job, from_queue=True)


def process_due_jobs(user_id: str, limit: int = 10) -> list[dict[str, Any]]:
    due_jobs = list_due_jobs(user_id, limit=limit)
    processed: list[dict[str, Any]] = []
    for item in due_jobs:
        job = get_job(user_id, item["id"])
        if not job or job.get("status") == "published" or job.get("external_post_id"):
            continue
        if job.get("status") != "approved":
            continue
        if (job.get("schedule_status") or "unscheduled") == "scheduled":
            job = _update_job(user_id, job["id"], {"schedule_status": "due", "queued_at": _timestamp()})
            create_event(user_id, job["id"], "due", "Scheduled publishing job is due.")
        processed.append(_publish_job_row(user_id, job, from_queue=True))
    return processed


def approve_and_publish(user_id: str, payload: CreatePublishingJobRequest, approved: bool) -> dict[str, Any]:
    if approved is not True:
        raise PublishingError("Publishing requires explicit approval.")
    job = create_job(user_id, payload)
    return approve_and_publish_job(user_id, job["id"], approved=True)
