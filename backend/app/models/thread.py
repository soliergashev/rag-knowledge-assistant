from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class Thread(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ThreadCreate(BaseModel):
    title: str | None = Field(default=None, max_length=120)


class ThreadOut(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
