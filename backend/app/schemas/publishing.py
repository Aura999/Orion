from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Platform = Literal["devto"]
PublishMode = Literal["draft", "published"]


def clean_tags(tags: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    for tag in tags or []:
        value = re.sub(r"[^a-zA-Z0-9_-]+", "", str(tag).strip().lower())
        if value and value not in cleaned:
            cleaned.append(value[:30])
        if len(cleaned) >= 4:
            break
    return cleaned


class PublishPreviewRequest(BaseModel):
    message_id: str | None = Field(default=None, max_length=160)
    conversation_id: str | None = Field(default=None, max_length=160)
    title: str = Field(..., min_length=1, max_length=160)
    content_markdown: str = Field(..., min_length=1, max_length=500_000)
    tags: list[str] = Field(default_factory=list, max_length=4)
    canonical_url: str | None = Field(default=None, max_length=500)
    cover_image_url: str | None = Field(default=None, max_length=1000)
    platform: Platform = "devto"
    publish_mode: PublishMode = "draft"

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return clean_tags(value)


class CreatePublishingJobRequest(PublishPreviewRequest):
    pass


class ApproveAndPublishRequest(CreatePublishingJobRequest):
    approved: bool = False

    @model_validator(mode="after")
    def require_approval(self):
        if self.approved is not True:
            raise ValueError("Publishing requires explicit approval.")
        return self


class SchedulePublishingJobRequest(CreatePublishingJobRequest):
    scheduled_for: datetime
    timezone: str | None = Field(default=None, max_length=80)
    approved: bool = False

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.approved is not True:
            raise ValueError("Scheduling requires explicit approval.")
        scheduled_for = self.scheduled_for
        if scheduled_for.tzinfo is None:
            scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)
        if scheduled_for <= datetime.now(timezone.utc):
            raise ValueError("Scheduled time must be in the future.")
        return self


class UpdatePublishingScheduleRequest(BaseModel):
    scheduled_for: datetime
    timezone: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def validate_schedule(self):
        scheduled_for = self.scheduled_for
        if scheduled_for.tzinfo is None:
            scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)
        if scheduled_for <= datetime.now(timezone.utc):
            raise ValueError("Scheduled time must be in the future.")
        return self


class CancelScheduledJobRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class ApprovePublishingJobRequest(BaseModel):
    approved: bool = False

    @model_validator(mode="after")
    def require_approval(self):
        if self.approved is not True:
            raise ValueError("Publishing requires explicit approval.")
        return self


class PublishingJobResponse(BaseModel):
    id: str
    platform: str
    status: str
    title: str
    publish_mode: str
    external_url: str | None = None
    external_post_id: str | None = None
    dashboard_url: str | None = None
    is_publicly_viewable: bool = False
    error_message: str | None = None
    created_at: str | None = None
    approved_at: str | None = None
    published_at: str | None = None
    failed_at: str | None = None
    scheduled_for: str | None = None
    timezone: str | None = None
    schedule_status: str | None = None
    queued_at: str | None = None
    processing_started_at: str | None = None
    cancelled_at: str | None = None
    cancellation_reason: str | None = None
