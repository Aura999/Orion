from __future__ import annotations

import logging
from typing import Any

from anyio import to_thread
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.auth_service import CurrentUser, get_current_user
from app.services.conversation_service import (
    ConversationPersistenceUnavailable,
    archive_conversation,
    create_conversation,
    format_conversation,
    get_conversation_with_messages,
    is_enabled,
    list_conversations,
    update_conversation,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConversationUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    archived: bool | None = None
    metadata: dict[str, Any] | None = None


def _local_response(**extra):
    return {"mode": "local", "items": [], **extra}


def _service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ConversationPersistenceUnavailable):
        return HTTPException(status_code=503, detail="Conversation persistence is not available.")
    message = str(exc).lower()
    if "schema" in message or "relation" in message:
        return HTTPException(status_code=503, detail="Conversation persistence schema is not available.")
    logger.warning("Conversation API failure: %s", type(exc).__name__)
    return HTTPException(status_code=500, detail="Conversation persistence failed.")


@router.get("")
async def list_user_conversations(
    limit: int = Query(default=50, ge=1, le=100),
    current_user: CurrentUser = Depends(get_current_user),
):
    if not is_enabled():
        return _local_response(limit=limit)
    try:
        rows = await to_thread.run_sync(lambda: list_conversations(current_user.user_id, limit=limit))
        return {"mode": "supabase", "items": [format_conversation(row) for row in rows]}
    except Exception as exc:
        raise _service_error(exc) from exc


@router.post("")
async def create_user_conversation(
    payload: ConversationCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
):
    if not is_enabled():
        return {"mode": "local", "conversation": None}
    try:
        row = await to_thread.run_sync(
            lambda: create_conversation(current_user.user_id, title=payload.title, metadata=payload.metadata)
        )
        return {"mode": "supabase", "conversation": format_conversation(row)}
    except Exception as exc:
        raise _service_error(exc) from exc


@router.get("/{conversation_id}")
async def get_user_conversation(conversation_id: str, current_user: CurrentUser = Depends(get_current_user)):
    if not is_enabled():
        return {"mode": "local", "conversation": None}
    try:
        conversation = await to_thread.run_sync(lambda: get_conversation_with_messages(current_user.user_id, conversation_id))
    except Exception as exc:
        raise _service_error(exc) from exc
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"mode": "supabase", "conversation": conversation}


@router.patch("/{conversation_id}")
async def patch_user_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
):
    if not is_enabled():
        return {"mode": "local", "conversation": None}
    try:
        row = await to_thread.run_sync(
            lambda: update_conversation(
                current_user.user_id,
                conversation_id,
                title=payload.title,
                archived=payload.archived,
                metadata=payload.metadata,
            )
        )
    except Exception as exc:
        raise _service_error(exc) from exc
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"mode": "supabase", "conversation": format_conversation(row)}


@router.delete("/{conversation_id}")
async def delete_user_conversation(conversation_id: str, current_user: CurrentUser = Depends(get_current_user)):
    if not is_enabled():
        return {"mode": "local", "archived": False}
    try:
        row = await to_thread.run_sync(lambda: archive_conversation(current_user.user_id, conversation_id))
    except Exception as exc:
        raise _service_error(exc) from exc
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"mode": "supabase", "archived": True}
