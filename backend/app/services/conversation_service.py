from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from app.config.settings import database_backend
from app.services.supabase_service import get_admin_client, is_configured

logger = logging.getLogger(__name__)

MAX_TITLE_CHARS = 80
MAX_MESSAGE_CONTENT_CHARS = 500_000


class ConversationPersistenceError(RuntimeError):
    pass


class ConversationPersistenceUnavailable(ConversationPersistenceError):
    pass


def is_enabled() -> bool:
    return database_backend() == "supabase"


def _timestamp() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _require_enabled() -> None:
    if not is_enabled():
        raise ConversationPersistenceUnavailable("Conversation persistence is disabled in local database mode.")
    if not is_configured():
        raise ConversationPersistenceUnavailable("Supabase conversation persistence is not configured.")


def _client():
    _require_enabled()
    return get_admin_client()


def _safe_title(title: str | None, fallback: str = "New Chat") -> str:
    candidate = " ".join((title or "").split()).strip()
    if not candidate:
        candidate = " ".join((fallback or "").split()).strip() or "New Chat"
    return candidate[:MAX_TITLE_CHARS].rstrip() or "New Chat"


def title_from_message(content: str) -> str:
    return _safe_title(content, fallback="New Chat")


def _safe_json(value: Any, default: Any) -> Any:
    return value if value is not None else default


def _row(response: Any) -> dict[str, Any]:
    data = getattr(response, "data", None)
    if isinstance(data, list):
        return data[0] if data else {}
    return data if isinstance(data, dict) else {}


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    return data if isinstance(data, list) else []


def _conversation_preview(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "assistant" and message.get("content"):
            return " ".join(str(message["content"]).split())[:120]
    for message in reversed(messages):
        if message.get("content"):
            return " ".join(str(message["content"]).split())[:120]
    return ""


def format_conversation(row: dict[str, Any], messages: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    mapped_messages = [format_message(message) for message in messages or []]
    return {
        "id": row.get("id"),
        "backendConversationId": row.get("id"),
        "title": row.get("title") or "New Chat",
        "preview": _conversation_preview(messages or []),
        "createdAt": row.get("created_at"),
        "updatedAt": row.get("updated_at") or row.get("created_at"),
        "archived": bool(row.get("archived")),
        "metadata": row.get("metadata") or {},
        "documentIds": (row.get("metadata") or {}).get("document_ids", []),
        "documents": (row.get("metadata") or {}).get("documents", []),
        "messages": mapped_messages,
    }


def format_message(row: dict[str, Any]) -> dict[str, Any]:
    metadata = row.get("metadata") or {}
    return {
        "id": row.get("id"),
        "backendMessageId": row.get("id"),
        "conversationId": row.get("conversation_id"),
        "backendConversationId": row.get("conversation_id"),
        "role": row.get("role"),
        "content": row.get("content") or "",
        "routeType": row.get("route_type"),
        "intent": row.get("intent"),
        "requestId": row.get("request_id"),
        "sources": row.get("sources") or [],
        "evaluation": metadata.get("evaluation"),
        "createdAt": row.get("created_at"),
        "metadata": metadata,
    }


def create_conversation(user_id: str, title: str | None = None, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    client = _client()
    payload = {
        "user_id": user_id,
        "title": _safe_title(title),
        "metadata": _safe_json(metadata, {}),
    }
    response = client.table("conversations").insert(payload).execute()
    row = _row(response)
    if not row:
        raise ConversationPersistenceError("Conversation was not created.")
    return row


def list_conversations(user_id: str, limit: int = 50) -> list[dict[str, Any]]:
    client = _client()
    bounded_limit = max(1, min(int(limit or 50), 100))
    response = (
        client.table("conversations")
        .select("*")
        .eq("user_id", user_id)
        .eq("archived", False)
        .order("updated_at", desc=True)
        .limit(bounded_limit)
        .execute()
    )
    return _rows(response)


def get_conversation(user_id: str, conversation_id: str) -> dict[str, Any] | None:
    client = _client()
    response = (
        client.table("conversations")
        .select("*")
        .eq("user_id", user_id)
        .eq("id", conversation_id)
        .limit(1)
        .execute()
    )
    row = _row(response)
    return row or None


def get_conversation_with_messages(user_id: str, conversation_id: str) -> dict[str, Any] | None:
    conversation = get_conversation(user_id, conversation_id)
    if not conversation:
        return None
    messages_response = (
        _client()
        .table("messages")
        .select("*")
        .eq("user_id", user_id)
        .eq("conversation_id", conversation_id)
        .order("created_at")
        .execute()
    )
    return format_conversation(conversation, _rows(messages_response))


def update_conversation(
    user_id: str,
    conversation_id: str,
    *,
    title: str | None = None,
    archived: bool | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    updates: dict[str, Any] = {"updated_at": _timestamp()}
    if title is not None:
        updates["title"] = _safe_title(title)
    if archived is not None:
        updates["archived"] = bool(archived)
    if metadata is not None:
        updates["metadata"] = metadata
    response = (
        _client()
        .table("conversations")
        .update(updates)
        .eq("user_id", user_id)
        .eq("id", conversation_id)
        .execute()
    )
    row = _row(response)
    return row or None


def archive_conversation(user_id: str, conversation_id: str) -> dict[str, Any] | None:
    return update_conversation(user_id, conversation_id, archived=True)


def delete_conversation(user_id: str, conversation_id: str) -> bool:
    response = (
        _client()
        .table("conversations")
        .delete()
        .eq("user_id", user_id)
        .eq("id", conversation_id)
        .execute()
    )
    return bool(_rows(response))


def create_message(
    user_id: str,
    conversation_id: str,
    role: str,
    content: str,
    *,
    route_type: str | None = None,
    intent: str | None = None,
    request_id: str | None = None,
    sources: list[dict[str, Any]] | None = None,
    evaluation_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    client = _client()
    safe_content = (content or "")[:MAX_MESSAGE_CONTENT_CHARS]
    payload = {
        "conversation_id": conversation_id,
        "user_id": user_id,
        "role": role,
        "content": safe_content,
        "route_type": route_type,
        "intent": intent,
        "request_id": request_id,
        "sources": sources or [],
        "evaluation_id": evaluation_id,
        "metadata": metadata or {},
    }
    response = client.table("messages").insert(payload).execute()
    row = _row(response)
    if not row:
        raise ConversationPersistenceError("Message was not created.")
    _touch_conversation(user_id, conversation_id)
    return row


def update_message(
    user_id: str,
    message_id: str,
    *,
    content: str | None = None,
    route_type: str | None = None,
    intent: str | None = None,
    request_id: str | None = None,
    sources: list[dict[str, Any]] | None = None,
    evaluation_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    updates: dict[str, Any] = {}
    if content is not None:
        updates["content"] = content[:MAX_MESSAGE_CONTENT_CHARS]
    if route_type is not None:
        updates["route_type"] = route_type
    if intent is not None:
        updates["intent"] = intent
    if request_id is not None:
        updates["request_id"] = request_id
    if sources is not None:
        updates["sources"] = sources
    if evaluation_id is not None:
        updates["evaluation_id"] = evaluation_id
    if metadata is not None:
        updates["metadata"] = metadata
    if not updates:
        return None
    response = _client().table("messages").update(updates).eq("user_id", user_id).eq("id", message_id).execute()
    return _row(response) or None


def ensure_conversation_for_message(user_id: str, conversation_id: str | None, first_message: str) -> dict[str, Any]:
    if conversation_id:
        existing = get_conversation(user_id, conversation_id)
        if existing:
            return existing
        logger.info("Conversation id not found for user; creating a new conversation.")
    return create_conversation(user_id, title=title_from_message(first_message))


def _touch_conversation(user_id: str, conversation_id: str) -> None:
    try:
        _client().table("conversations").update({"updated_at": _timestamp()}).eq("user_id", user_id).eq("id", conversation_id).execute()
    except Exception as exc:
        logger.info("Could not update conversation timestamp conversation_id=%s error=%s", conversation_id, type(exc).__name__)
