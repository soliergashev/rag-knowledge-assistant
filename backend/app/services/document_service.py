"""Saving uploaded files, for the interface and for the document API.

The caller passes the database client: a signed-in user's, which the access rules
apply to, or the one of `workspace_documents`. Every query names the workspace.
"""

import logging
import os
import unicodedata
from collections.abc import Callable
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile
from postgrest.exceptions import APIError
from supabase import Client

from app.config import get_settings
from app.models.document import DocumentStatus
from app.services.hashing_service import compute_content_hash
from app.services.processing_queue import wake_workers

logger = logging.getLogger(__name__)

Outcome = Literal["created", "updated", "unchanged"]

_NAME_TAKEN = (
    "A document with this name already exists. Ask an admin to update it, or rename your file."
)
_CHANGED_MEANWHILE = "This document was just uploaded by someone else. Refresh the library."
_UNIQUE_VIOLATION = "23505"
_MAX_FILENAME_CHARS = 200


def clean_filename(name: str) -> str:
    """The name as people see it. It identifies the document, so different names must
    stay different: only invisible characters are removed."""
    # A Mac sends "é" as two characters, other systems as one.
    name = unicodedata.normalize("NFC", os.path.basename(name))
    name = "".join(" " if c.isspace() else c for c in name)
    name = "".join(c for c in name if c.isprintable()).strip()
    if len(name) > _MAX_FILENAME_CHARS:
        raise HTTPException(400, f"The file name is longer than {_MAX_FILENAME_CHARS} characters.")
    return name


def _extension(filename: str) -> str:
    return os.path.splitext(filename)[1].lower()


def read_upload(file: UploadFile) -> bytes:
    """The content of the file, if its type and size are allowed."""
    settings = get_settings()
    ext = _extension(clean_filename(file.filename or ""))
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            400, f"unsupported file type {ext!r}; allowed: {settings.ALLOWED_EXTENSIONS}"
        )
    body = file.file.read(settings.MAX_UPLOAD_BYTES + 1)
    if not body:
        raise HTTPException(400, "empty file")
    if len(body) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(400, f"file exceeds {settings.MAX_UPLOAD_BYTES} bytes")
    return body


def save_document(
    sb: Client,
    *,
    workspace_id: UUID,
    uploader: str | None,
    filename: str,
    body: bytes,
    content_type: str | None,
    may_replace: Callable[[dict], bool],
    max_documents: int | None = None,
) -> tuple[dict, Outcome]:
    """Stores the file and queues it, or finds that the workspace already has it.

    A file name is used once per workspace: the same name with new content replaces
    that document, which keeps its id.
    """

    def find(column: str, value: str) -> list[dict]:
        return (
            sb.table("documents")
            .select("*")
            .eq("workspace_id", str(workspace_id))
            .eq(column, value)
            .limit(1)
            .execute()
            .data
        )

    content_hash = compute_content_hash(body)
    same = find("content_hash", content_hash)
    # Uploading a failed document again is a new attempt, which stores the file anew.
    retry = [d for d in same if d["status"] == DocumentStatus.failed.value and may_replace(d)]
    if same and not retry:
        return same[0], "unchanged"

    existing = retry or find("filename", filename)
    if existing and not may_replace(existing[0]):
        raise HTTPException(409, _NAME_TAKEN)
    if not existing and max_documents is not None:
        count = (
            sb.table("documents")
            .select("id", count="exact", head=True)
            .eq("workspace_id", str(workspace_id))
            .execute()
            .count
        )
        if (count or 0) >= max_documents:
            raise HTTPException(403, f"This workspace already has {max_documents} documents.")

    document_id = existing[0]["id"] if existing else str(uuid4())
    # Not under its own name: storage does not allow every character.
    path = (
        existing[0]["storage_path"]
        if existing
        else f"{workspace_id}/{document_id}/document{_extension(filename)}"
    )
    bucket = sb.storage.from_(get_settings().STORAGE_BUCKET)
    if existing:
        # Remove and upload: signed-in users have no right to overwrite a file.
        remove_file(sb, path)
    bucket.upload(path=path, file=body, file_options={"content-type": content_type or "text/plain"})

    # Saved after the file, because a worker starts on a 'pending' document at once.
    values = {
        "byte_size": len(body),
        "content_hash": content_hash,
        "status": DocumentStatus.pending.value,
        "error": None,
    }
    documents = sb.table("documents")
    if existing:
        query = (
            documents.update(values).eq("id", document_id).eq("workspace_id", str(workspace_id))
        )
    else:
        query = documents.insert(
            {
                **values,
                "id": document_id,
                "user_id": uploader,
                "workspace_id": str(workspace_id),
                "filename": filename,
                "storage_path": path,
                "chunk_count": 0,
            }
        )
    try:
        rows = query.execute().data
    except APIError as e:
        if not existing:
            bucket.remove([path])
        if e.code != _UNIQUE_VIOLATION:
            raise
        # Someone else uploaded the same name or content a moment earlier.
        raise HTTPException(409, _CHANGED_MEANWHILE) from e
    if not rows:
        # Deleted meanwhile: do not leave a file behind that belongs to nothing.
        remove_file(sb, path)
        raise HTTPException(409, "This document was just deleted. Upload the file again.")
    wake_workers()
    return rows[0], "updated" if existing else "created"


def remove_file(sb: Client, path: str) -> None:
    try:
        sb.storage.from_(get_settings().STORAGE_BUCKET).remove([path])
    except Exception:
        logger.exception("could not remove %s from storage; continuing", path)
