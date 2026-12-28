"""What the document API sends. Other systems depend on it: add fields, but do not
rename or remove any."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel

from app.services.document_service import Outcome

ApiStatus = Literal["pending", "processing", "ready", "failed"]
# The steps inside "processing" may change, so the API does not show them.
STORED_STATUSES: dict[ApiStatus, list[str]] = {
    "pending": ["pending"],
    "processing": ["chunking", "embedding"],
    "ready": ["ready"],
    "failed": ["failed"],
}


class ApiDocument(BaseModel):
    id: UUID
    filename: str
    status: ApiStatus
    # Why processing failed.
    error: str | None
    category: str | None
    passages: int
    byte_size: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_row(cls, row: dict, **extra) -> Self:
        status = next(s for s, stored in STORED_STATUSES.items() if row["status"] in stored)
        return cls(
            **{**row, "status": status},
            category=(row.get("metadata") or {}).get("category"),
            passages=row["chunk_count"],
            **extra,
        )


class ApiUpload(ApiDocument):
    result: Outcome


class ApiDocumentPage(BaseModel):
    documents: list[ApiDocument]
    # Pass it as `cursor` to get the next page. Null on the last page.
    next_cursor: UUID | None


class ApiErrorDetail(BaseModel):
    code: str
    message: str


class ApiError(BaseModel):
    error: ApiErrorDetail
