from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field


class DocumentStatus(str, Enum):
    pending = "pending"
    chunking = "chunking"
    embedding = "embedding"
    ready = "ready"
    failed = "failed"


class Document(BaseModel):
    id: UUID
    user_id: UUID | None
    filename: str
    byte_size: int
    storage_path: str
    status: DocumentStatus
    error: str | None = None
    chunk_count: int = 0
    metadata: dict = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class DocumentPreview(BaseModel):
    text: str
    truncated: bool


class DownloadLink(BaseModel):
    url: str


class DocumentOut(BaseModel):
    id: UUID
    filename: str
    byte_size: int
    status: DocumentStatus
    error: str | None = None
    chunk_count: int = 0
    metadata: dict = Field(default_factory=dict)
    # Indexed with another embedding model, so searches do not include it.
    needs_reprocessing: bool = False
    # Null when that account was deleted.
    user_id: UUID | None = None
    created_at: datetime
    updated_at: datetime
