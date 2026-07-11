from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

RewriteTarget = Literal["devto", "linkedin", "twitter_thread", "newsletter", "seo"]

DEFAULT_REWRITE_TARGETS: list[RewriteTarget] = ["devto", "linkedin", "twitter_thread", "newsletter", "seo"]
ALLOWED_TONES = {"professional", "consulting-style", "casual", "executive"}


class RewriteGenerateRequest(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=160)
    message_id: str | None = Field(default=None, max_length=160)
    source_content: str = Field(min_length=200, max_length=200_000)
    targets: list[RewriteTarget] = Field(default_factory=lambda: DEFAULT_REWRITE_TARGETS.copy())
    tone: str = Field(default="professional", max_length=80)
    preserve_claims: bool = True

    @field_validator("targets")
    @classmethod
    def clean_targets(cls, value: list[RewriteTarget]) -> list[RewriteTarget]:
        ordered: list[RewriteTarget] = []
        for target in value or DEFAULT_REWRITE_TARGETS:
            if target not in ordered:
                ordered.append(target)
        return ordered or DEFAULT_REWRITE_TARGETS.copy()

    @field_validator("tone")
    @classmethod
    def clean_tone(cls, value: str) -> str:
        cleaned = (value or "professional").strip().lower()
        return cleaned if cleaned in ALLOWED_TONES else "professional"


class RewriteGenerateResponse(BaseModel):
    rewrite_id: str
    conversation_id: str | None = None
    source_message_id: str | None = None
    outputs: dict
