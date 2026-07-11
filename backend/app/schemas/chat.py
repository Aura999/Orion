from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    intent: str | None = None


class ChatRequest(BaseModel):
    topic: str = Field(..., min_length=1)
    messages: list[ChatMessage] = Field(default_factory=list)
    document_ids: list[str] = Field(default_factory=list)
    conversation_id: str | None = None


class ChatSource(BaseModel):
    type: Literal["pdf_chunk", "web_reference", "unavailable"] = "pdf_chunk"
    label: str | None = None
    source_id: str | None = None
    chunk_id: str | None = None
    document_id: str | None = None
    filename: str | None = None
    page: int | None = None
    chunk_index: int | None = None
    snippet: str | None = None
    title: str | None = None
    url: str | None = None
    source_index: int | None = None


class ChatResponse(BaseModel):
    success: bool
    intent: str | None = None
    topic: str
    content: str
    sources: list[ChatSource] = Field(default_factory=list)
    evaluation: dict | None = None
    generated_at: str


class ErrorResponse(BaseModel):
    success: bool = False
    error: str
