from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from app.config.settings import database_backend, storage_dir
from app.services.supabase_service import get_admin_client, is_configured as supabase_is_configured
from app.utils.observability import add_trace_outputs, trace_block

logger = logging.getLogger(__name__)

FEEDBACK_FILE_VERSION = 1
MAX_PREVIEW_CHARS = 500
MAX_COMMENT_CHARS = 1000

Rating = Literal["positive", "negative"]


class FeedbackRecord(BaseModel):
    feedback_id: str
    user_id: str | None = None
    message_id: str | None = None
    request_id: str | None = None
    conversation_id: str | None = None
    route_type: str = "unknown"
    intent: str | None = None
    rating: Rating
    reason: str | None = None
    comment: str | None = None
    message_preview: str = ""
    evaluation_id: str | None = None
    evaluation_overall: float | int | None = None
    evaluation_passed: bool | None = None
    sources_count: int | None = None
    created_at: str


def feedback_store_path() -> Path:
    return storage_dir() / "feedback" / "feedback.json"


def _timestamp() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _using_supabase_database() -> bool:
    return database_backend() == "supabase"


def _is_uuid(value: str | None) -> bool:
    if not value:
        return False
    try:
        UUID(str(value))
        return True
    except (TypeError, ValueError):
        return False


def _serialize_model(model: BaseModel) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def _empty_store() -> dict[str, Any]:
    return {"version": FEEDBACK_FILE_VERSION, "feedback": []}


def _ensure_store() -> None:
    path = feedback_store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(json.dumps(_empty_store(), indent=2), encoding="utf-8")


def _load_store() -> dict[str, Any]:
    _ensure_store()
    path = feedback_store_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError:
        backup = path.with_suffix(f".corrupt.{datetime.utcnow().strftime('%Y%m%d%H%M%S')}.json")
        logger.warning("Feedback store is invalid JSON. Backing up to %s", backup)
        path.replace(backup)
        payload = _empty_store()
        _write_store(payload)
    if not isinstance(payload, dict):
        payload = _empty_store()
    if not isinstance(payload.get("feedback"), list):
        payload["feedback"] = []
    payload.setdefault("version", FEEDBACK_FILE_VERSION)
    return payload


def _write_store(payload: dict[str, Any]) -> None:
    path = feedback_store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    temp_path.replace(path)


def _clean_text(value: Any, max_chars: int | None = None) -> str | None:
    if value is None:
        return None
    text = str(value).replace("\x00", "").strip()
    if max_chars and len(text) > max_chars:
        return text[:max_chars].rstrip()
    return text


def _clean_count(value: Any) -> int | None:
    if value is None:
        return None
    try:
        count = int(value)
    except (TypeError, ValueError):
        return None
    return max(0, count)


def _clean_score(value: Any) -> float | int | None:
    if value is None:
        return None
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    if score.is_integer():
        return int(score)
    return score


def _build_feedback_record(payload: dict[str, Any]) -> FeedbackRecord:
    rating = payload.get("rating")
    if rating not in {"positive", "negative"}:
        raise ValueError("rating must be positive or negative")

    return FeedbackRecord(
        feedback_id=f"feedback_{uuid4().hex}",
        user_id=_clean_text(payload.get("user_id"), 160),
        message_id=_clean_text(payload.get("message_id"), 120),
        request_id=_clean_text(payload.get("request_id"), 120),
        conversation_id=_clean_text(payload.get("conversation_id"), 120),
        route_type=_clean_text(payload.get("route_type"), 80) or "unknown",
        intent=_clean_text(payload.get("intent"), 120),
        rating=rating,
        reason=_clean_text(payload.get("reason"), 80),
        comment=_clean_text(payload.get("comment"), MAX_COMMENT_CHARS),
        message_preview=_clean_text(payload.get("message_preview"), MAX_PREVIEW_CHARS) or "",
        evaluation_id=_clean_text(payload.get("evaluation_id"), 120),
        evaluation_overall=_clean_score(payload.get("evaluation_overall")),
        evaluation_passed=payload.get("evaluation_passed") if isinstance(payload.get("evaluation_passed"), bool) else None,
        sources_count=_clean_count(payload.get("sources_count")),
        created_at=_timestamp(),
    )


def _save_feedback_local(record: FeedbackRecord) -> FeedbackRecord:
    store = _load_store()
    store["feedback"].append(_serialize_model(record))
    _write_store(store)
    return record


def _update_message_feedback_summary(record: FeedbackRecord) -> None:
    if not record.user_id or not _is_uuid(record.message_id):
        return
    summary = {
        "rating": record.rating,
        "reason": record.reason,
        "created_at": record.created_at,
        "feedback_id": record.feedback_id,
    }
    try:
        client = get_admin_client()
        response = (
            client.table("messages")
            .select("feedback_summary,metadata")
            .eq("user_id", record.user_id)
            .eq("id", record.message_id)
            .limit(1)
            .execute()
        )
        rows = getattr(response, "data", None) or []
        if not rows:
            return
        client.table("messages").update({"feedback_summary": summary}).eq("user_id", record.user_id).eq("id", record.message_id).execute()
    except Exception as exc:
        logger.info("Could not update message feedback summary message_id=%s error=%s", record.message_id, type(exc).__name__)


def _save_feedback_supabase(record: FeedbackRecord) -> FeedbackRecord:
    if not supabase_is_configured():
        raise RuntimeError("Supabase feedback persistence is not configured.")
    if not record.user_id:
        raise RuntimeError("Supabase feedback persistence requires user_id.")

    saved_record = record.model_copy(update={"feedback_id": str(uuid4())})
    client = get_admin_client()
    local_id = record.feedback_id if record.feedback_id != saved_record.feedback_id else None
    response = (
        client.table("feedback")
        .insert(
            {
                "id": saved_record.feedback_id,
                "user_id": saved_record.user_id,
                "conversation_id": saved_record.conversation_id if _is_uuid(saved_record.conversation_id) else None,
                "message_id": saved_record.message_id if _is_uuid(saved_record.message_id) else None,
                "evaluation_id": saved_record.evaluation_id if _is_uuid(saved_record.evaluation_id) else None,
                "request_id": saved_record.request_id,
                "route_type": saved_record.route_type,
                "rating": saved_record.rating,
                "reason": saved_record.reason,
                "comment": saved_record.comment,
                "message_preview": saved_record.message_preview,
                "evaluation_overall": saved_record.evaluation_overall,
                "evaluation_passed": saved_record.evaluation_passed,
                "sources_count": saved_record.sources_count,
                "metadata": {
                    "local_feedback_id": local_id,
                    "local_evaluation_id": saved_record.evaluation_id if saved_record.evaluation_id and not _is_uuid(saved_record.evaluation_id) else None,
                    "intent": saved_record.intent,
                },
            }
        )
        .execute()
    )
    if not getattr(response, "data", None):
        raise RuntimeError("Supabase feedback insert returned no row.")
    _update_message_feedback_summary(saved_record)
    return saved_record


def save_feedback(payload: dict[str, Any]) -> FeedbackRecord:
    record = _build_feedback_record(payload)

    with trace_block(
        "projectx.feedback.save",
        metadata={
            "rating": record.rating,
            "route_type": record.route_type,
            "has_reason": bool(record.reason),
            "has_comment": bool(record.comment),
            "has_evaluation": bool(record.evaluation_id),
            "sources_count": record.sources_count,
            "user_id": record.user_id,
            "database_backend": database_backend(),
        },
    ) as run:
        if _using_supabase_database():
            record = _save_feedback_supabase(record)
            add_trace_outputs(run, feedback_id=record.feedback_id, status="saved", persistence_backend="supabase")
        else:
            record = _save_feedback_local(record)
            add_trace_outputs(run, feedback_id=record.feedback_id, status="saved", persistence_backend="local")

    logger.info(
        "Saved feedback feedback_id=%s rating=%s route_type=%s request_id=%s",
        record.feedback_id,
        record.rating,
        record.route_type,
        record.request_id,
    )
    return record


def _list_recent_feedback_supabase(user_id: str | None, limit: int) -> list[dict[str, Any]]:
    if not user_id:
        return []
    response = (
        get_admin_client()
        .table("feedback")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    rows = getattr(response, "data", None)
    if not isinstance(rows, list):
        return []
    return [
        {
            "feedback_id": row.get("id"),
            "user_id": row.get("user_id"),
            "conversation_id": row.get("conversation_id"),
            "message_id": row.get("message_id"),
            "evaluation_id": row.get("evaluation_id"),
            "request_id": row.get("request_id"),
            "route_type": row.get("route_type"),
            "rating": row.get("rating"),
            "reason": row.get("reason"),
            "comment": row.get("comment"),
            "message_preview": row.get("message_preview") or "",
            "evaluation_overall": row.get("evaluation_overall"),
            "evaluation_passed": row.get("evaluation_passed"),
            "sources_count": row.get("sources_count"),
            "created_at": row.get("created_at"),
            "metadata": row.get("metadata") or {},
        }
        for row in rows
    ]


def list_recent_feedback(limit: int = 20, user_id: str | None = None) -> list[dict[str, Any]]:
    bounded_limit = max(1, min(int(limit or 20), 100))
    with trace_block("projectx.feedback.recent", metadata={"limit": bounded_limit, "database_backend": database_backend()}) as run:
        if _using_supabase_database():
            recent = _list_recent_feedback_supabase(user_id, bounded_limit)
            add_trace_outputs(run, returned=len(recent), persistence_backend="supabase")
            return recent

        store = _load_store()
        records = store.get("feedback", [])
        if user_id:
            records = [record for record in records if isinstance(record, dict) and record.get("user_id") == user_id]
        recent = list(reversed(records[-bounded_limit:]))
        add_trace_outputs(run, returned=len(recent), persistence_backend="local")
        return recent
