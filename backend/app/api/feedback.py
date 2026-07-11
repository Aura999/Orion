from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.auth_service import CurrentUser, get_current_user
from app.services.feedback_service import list_recent_feedback, save_feedback

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


class FeedbackRequest(BaseModel):
    message_id: str | None = Field(default=None, max_length=160)
    request_id: str | None = Field(default=None, max_length=160)
    conversation_id: str | None = Field(default=None, max_length=160)
    route_type: str | None = Field(default="unknown", max_length=80)
    intent: str | None = Field(default=None, max_length=120)
    rating: Literal["positive", "negative"]
    reason: str | None = Field(default=None, max_length=80)
    comment: str | None = Field(default=None, max_length=1000)
    message_preview: str | None = Field(default="", max_length=1000)
    evaluation_id: str | None = Field(default=None, max_length=160)
    evaluation_overall: float | int | None = None
    evaluation_passed: bool | None = None
    sources_count: int | None = Field(default=None, ge=0)


def _model_to_dict(model: BaseModel) -> dict:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


@router.post("")
def submit_feedback(payload: FeedbackRequest, current_user: CurrentUser = Depends(get_current_user)):
    try:
        data = _model_to_dict(payload)
        data["user_id"] = current_user.user_id
        record = save_feedback(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to save feedback")
        raise HTTPException(status_code=500, detail="Could not save feedback.") from exc

    return {
        "status": "saved",
        "feedback_id": record.feedback_id,
        "created_at": record.created_at,
    }


@router.get("/recent")
def recent_feedback(limit: int = Query(default=20, ge=1, le=100), current_user: CurrentUser = Depends(get_current_user)):
    try:
        return {
            "feedback": list_recent_feedback(limit, user_id=current_user.user_id),
            "limit": limit,
        }
    except Exception as exc:
        logger.exception("Failed to read recent feedback")
        raise HTTPException(status_code=500, detail="Could not read feedback.") from exc
