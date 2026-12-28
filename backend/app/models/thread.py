from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class Thread(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    starred: bool = False
    created_at: datetime
    updated_at: datetime


class ThreadCreate(BaseModel):
    title: str | None = Field(default=None, max_length=120)


class ThreadUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    starred: bool | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _trim(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ThreadOut(BaseModel):
    id: UUID
    title: str
    starred: bool = False
    created_at: datetime
    updated_at: datetime
