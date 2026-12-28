from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


class Source(BaseModel):
    document_id: str
    document_name: str
    chunk_index: int
    score: float
    category: str | None = None
    number: int | None = None


class MessageOut(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime | None = None
    sources: list[Source] = Field(default_factory=list)


class CurrentUser(BaseModel):
    id: str
    email: str = ""
