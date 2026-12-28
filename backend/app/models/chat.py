from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    mode: Literal["documents", "auto"] = "documents"
    # An id from GET /api/models; None uses the default.
    model: str | None = None
    # None searches the whole library.
    document_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=200)


class Source(BaseModel):
    document_id: str
    document_name: str
    chunk_index: int
    score: float
    category: str | None = None
    number: int | None = None
    excerpt: str | None = None
    page_start: int | None = None
    page_end: int | None = None


class MessageOut(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime | None = None
    sources: list[Source] = Field(default_factory=list)
    origin: Literal["documents", "general", "not_found"] | None = None
    feedback: Literal[-1, 1] | None = None
    # The model that wrote it; None for user messages and older answers.
    model: str | None = None


class FeedbackRequest(BaseModel):
    value: Literal[-1, 1] | None


class CurrentUser(BaseModel):
    id: str
    email: str = ""
