import logging
import os
import re
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from supabase import Client

from app.config import get_settings
from app.deps import get_current_user, get_user_jwt_dep, get_user_supabase_dep
from app.models.chat import CurrentUser
from app.models.document import DocumentOut, DocumentPreview, DocumentStatus, DownloadLink
from app.services.embedding_service import get_embedder
from app.services.hashing_service import compute_content_hash
from app.services.ingestion_service import (
    process_document,
    process_document_incremental,
)
from app.services.parsing_service import extract_text

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/documents", tags=["documents"])


_COLUMNS = (
    "id, filename, byte_size, status, error, chunk_count, metadata, embedding_model, "
    "created_at, updated_at"
)
_PREVIEW_CHARS = 20_000
_DOWNLOAD_LINK_SECONDS = 60
_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def _safe_filename(name: str) -> str:
    base = os.path.basename(name or "").strip() or "upload"
    return _UNSAFE_FILENAME_RE.sub("_", base)


def _to_out(row: dict) -> DocumentOut:
    outdated = row["status"] == "ready" and row["embedding_model"] != get_embedder().model
    return DocumentOut(**row, needs_reprocessing=outdated)


@router.post(
    "", response_model=DocumentOut, status_code=status.HTTP_201_CREATED
)
async def upload_document(
    response: Response,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
    user_jwt: str = Depends(get_user_jwt_dep),
) -> DocumentOut:
    settings = get_settings()

    filename = _safe_filename(file.filename or "")
    ext = os.path.splitext(filename)[1].lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"unsupported file type {ext!r}; allowed: {settings.ALLOWED_EXTENSIONS}",
        )

    body = await file.read()
    if len(body) == 0:
        raise HTTPException(status_code=400, detail="empty file")
    if len(body) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"file exceeds {settings.MAX_UPLOAD_BYTES} bytes",
        )

    # Dedup gate: if this user already has a row with the same content hash,
    # return it idempotently (HTTP 200) — no new storage write, no re-ingest.
    # RLS on `documents` scopes the select to the caller's user_id.
    content_hash = compute_content_hash(body)
    existing = (
        user_sb.table("documents")
        .select(_COLUMNS)
        .eq("content_hash", content_hash)
        .limit(1)
        .execute()
        .data
    )
    if existing:
        response.status_code = status.HTTP_200_OK
        return _to_out(existing[0])

    # Update gate (3.2): same filename, different content for this user → treat
    # as a re-upload of an existing doc. Keep the doc id, overwrite the storage
    # object, kick off the incremental re-ingest pipeline.
    existing_by_name = (
        user_sb.table("documents")
        .select("id, storage_path")
        .eq("filename", filename)
        .limit(1)
        .execute()
        .data
    )
    if existing_by_name:
        doc_row = existing_by_name[0]
        document_id = UUID(doc_row["id"])
        storage_path = doc_row["storage_path"]

        # Replace storage object. remove + upload is more portable across
        # supabase-py versions than upsert flag wrangling.
        try:
            user_sb.storage.from_(settings.STORAGE_BUCKET).remove([storage_path])
        except Exception:
            logger.exception(
                "storage remove during update failed for %s; continuing with upload",
                storage_path,
            )
        user_sb.storage.from_(settings.STORAGE_BUCKET).upload(
            path=storage_path,
            file=body,
            file_options={"content-type": file.content_type or "text/plain"},
        )

        user_sb.table("documents").update(
            {
                "byte_size": len(body),
                "content_hash": content_hash,
                "status": DocumentStatus.pending.value,
                "error": None,
            }
        ).eq("id", str(document_id)).execute()

        background_tasks.add_task(
            process_document_incremental,
            document_id=document_id,
            user_id=user.id,
            user_jwt=user_jwt,
        )

        refreshed = (
            user_sb.table("documents")
            .select(_COLUMNS)
            .eq("id", str(document_id))
            .single()
            .execute()
            .data
        )
        response.status_code = status.HTTP_200_OK
        return _to_out(refreshed)

    document_id = uuid4()
    storage_path = f"{user.id}/{document_id}/{filename}"

    user_sb.storage.from_(settings.STORAGE_BUCKET).upload(
        path=storage_path,
        file=body,
        file_options={"content-type": file.content_type or "text/plain"},
    )

    inserted = (
        user_sb.table("documents")
        .insert(
            {
                "id": str(document_id),
                "user_id": user.id,
                "filename": filename,
                "byte_size": len(body),
                "storage_path": storage_path,
                "status": DocumentStatus.pending.value,
                "chunk_count": 0,
                "content_hash": content_hash,
            }
        )
        .execute()
        .data
    )
    if not inserted:
        raise HTTPException(status_code=500, detail="failed to persist document row")

    row = inserted[0]

    background_tasks.add_task(
        process_document,
        document_id=document_id,
        user_id=user.id,
        user_jwt=user_jwt,
    )

    return DocumentOut(
        id=row["id"],
        filename=row["filename"],
        byte_size=row["byte_size"],
        status=row["status"],
        error=row.get("error"),
        chunk_count=row.get("chunk_count", 0),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.get("", response_model=list[DocumentOut])
def list_documents(
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> list[DocumentOut]:
    res = (
        user_sb.table("documents")
        .select(_COLUMNS)
        .order("created_at", desc=True)
        .execute()
    )
    return [_to_out(r) for r in (res.data or [])]


def _get_file_info(user_sb: Client, document_id: UUID) -> dict:
    rows = (
        user_sb.table("documents")
        .select("filename, storage_path")
        .eq("id", str(document_id))
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="document not found")
    return rows[0]


@router.get("/{document_id}/preview", response_model=DocumentPreview)
def preview_document(
    document_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> DocumentPreview:
    """The beginning of the text the app reads from the stored file."""
    path = _get_file_info(user_sb, document_id)["storage_path"]
    blob = user_sb.storage.from_(get_settings().STORAGE_BUCKET).download(path)
    try:
        text = extract_text(path, blob)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return DocumentPreview(text=text[:_PREVIEW_CHARS], truncated=len(text) > _PREVIEW_CHARS)


@router.get("/{document_id}/download", response_model=DownloadLink)
def download_document(
    document_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> DownloadLink:
    """A short-lived link that saves the file rather than opening it, so an
    uploaded HTML page never runs in the browser."""
    info = _get_file_info(user_sb, document_id)
    signed = user_sb.storage.from_(get_settings().STORAGE_BUCKET).create_signed_url(
        info["storage_path"], _DOWNLOAD_LINK_SECONDS, {"download": info["filename"]}
    )
    return DownloadLink(url=signed["signedURL"])


@router.post("/{document_id}/reprocess", status_code=status.HTTP_204_NO_CONTENT)
def reprocess_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
    user_jwt: str = Depends(get_user_jwt_dep),
) -> None:
    """Index the stored file again, for example after a change of embedding model."""
    started = (
        user_sb.table("documents")
        .update({"status": DocumentStatus.pending.value, "error": None})
        .eq("id", str(document_id))
        # Two runs at once would store every passage twice.
        .in_("status", [DocumentStatus.ready.value, DocumentStatus.failed.value])
        .execute()
        .data
    )
    if not started:
        raise HTTPException(status_code=409, detail="This document is already being processed.")
    background_tasks.add_task(
        process_document_incremental,
        document_id=document_id,
        user_id=user.id,
        user_jwt=user_jwt,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    settings = get_settings()
    doc = (
        user_sb.table("documents")
        .select("storage_path")
        .eq("id", str(document_id))
        .execute()
        .data
    )
    if not doc:
        raise HTTPException(status_code=404, detail="document not found")

    storage_path = doc[0]["storage_path"]
    try:
        user_sb.storage.from_(settings.STORAGE_BUCKET).remove([storage_path])
    except Exception:
        logger.exception("storage remove failed for %s; continuing with row delete", storage_path)

    user_sb.table("documents").delete().eq("id", str(document_id)).execute()
