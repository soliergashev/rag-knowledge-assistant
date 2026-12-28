from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from supabase import Client

from app.config import get_settings
from app.deps import get_current_user, get_membership, get_user_supabase_dep
from app.models.chat import CurrentUser
from app.models.document import DocumentOut, DocumentPreview, DocumentStatus, DownloadLink
from app.models.workspace import Membership
from app.services.document_service import clean_filename, read_upload, remove_file, save_document
from app.services.embedding_service import get_embedder
from app.services.parsing_service import extract_text
from app.services.processing_queue import wake_workers
from app.services.storage_service import download_file

router = APIRouter(prefix="/api/documents", tags=["documents"])


_COLUMNS = (
    "id, user_id, filename, byte_size, status, error, chunk_count, metadata, embedding_model, "
    "created_at, updated_at"
)
_PREVIEW_CHARS = 20_000
_DOWNLOAD_LINK_SECONDS = 60


def _to_out(row: dict) -> DocumentOut:
    outdated = row["status"] == "ready" and row["embedding_model"] != get_embedder().model
    return DocumentOut(**row, needs_reprocessing=outdated)


def _queue_again(user_sb: Client, document_id: UUID | str) -> bool:
    """False if the document is being processed already."""
    started = (
        user_sb.table("documents")
        .update({"status": DocumentStatus.pending.value, "error": None})
        .eq("id", str(document_id))
        .in_("status", [DocumentStatus.ready.value, DocumentStatus.failed.value])
        .execute()
        .data
    )
    wake_workers()
    return bool(started)


def _require_upload(membership: Membership) -> None:
    if not membership.can_upload:
        raise HTTPException(403, "Only admins can manage documents in this workspace.")


def _can_manage(membership: Membership, user: CurrentUser, document: dict) -> bool:
    """Admins manage every document, users only their own uploads."""
    return membership.is_admin or (membership.can_upload and document["user_id"] == user.id)


def _get_managed_document(
    user_sb: Client, document_id: UUID, membership: Membership, user: CurrentUser
) -> dict:
    document = _get_file_info(user_sb, document_id)
    _require_upload(membership)
    if not _can_manage(membership, user, document):
        raise HTTPException(403, "You can only change documents that you uploaded.")
    return document


@router.post(
    "", response_model=DocumentOut, status_code=status.HTTP_201_CREATED
)
def upload_document(
    response: Response,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(get_current_user),
    membership: Membership = Depends(get_membership),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> DocumentOut:
    _require_upload(membership)
    document, outcome = save_document(
        user_sb,
        workspace_id=membership.id,
        uploader=user.id,
        filename=clean_filename(file.filename or ""),
        body=read_upload(file),
        content_type=file.content_type,
        may_replace=lambda d: _can_manage(membership, user, d),
    )
    if outcome != "created":
        response.status_code = status.HTTP_200_OK
    return _to_out(document)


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
        .select("user_id, filename, storage_path, content_hash")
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
    info = _get_file_info(user_sb, document_id)
    path = info["storage_path"]
    try:
        text = extract_text(path, download_file(user_sb, path, info["content_hash"]))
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
    user: CurrentUser = Depends(get_current_user),
    membership: Membership = Depends(get_membership),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    """Index the stored file again, for example after a change of embedding model."""
    _get_managed_document(user_sb, document_id, membership, user)
    if not _queue_again(user_sb, document_id):
        raise HTTPException(status_code=409, detail="This document is already being processed.")


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    membership: Membership = Depends(get_membership),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    document = _get_managed_document(user_sb, document_id, membership, user)
    remove_file(user_sb, document["storage_path"])
    user_sb.table("documents").delete().eq("id", str(document_id)).execute()
