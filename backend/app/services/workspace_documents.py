"""The documents of one workspace, for a system that presents an API key.

There is no signed-in user, so the access rules of the database cannot tell who is
calling, and this module skips them. `open_workspace` is the only way in. The object
it returns keeps the client to itself, and every query names the key's workspace.
"""

import re
from uuid import UUID

from fastapi import HTTPException, UploadFile
from supabase import Client

from app.config import get_settings
from app.db.supabase_client import get_service_supabase
from app.models.document_api import STORED_STATUSES, ApiDocument, ApiDocumentPage, ApiStatus, ApiUpload
from app.services.document_service import read_upload, remove_file, safe_filename, save_document
from app.services.workspace_service import API_KEY_PREFIX, hash_secret

_KEY_RE = re.compile(re.escape(API_KEY_PREFIX) + r"[A-Za-z0-9_-]{43}")
_PAGE_SIZE = 100


class WorkspaceDocuments:
    def __init__(self, sb: Client, workspace_id: UUID, key_id: UUID) -> None:
        self._sb, self._workspace_id = sb, workspace_id
        self.key_id = key_id

    def _select(self):
        return self._sb.table("documents").select("*").eq("workspace_id", str(self._workspace_id))

    def _find(self, document_id: UUID) -> dict:
        rows = self._select().eq("id", str(document_id)).execute().data
        if not rows:
            raise HTTPException(404, "There is no document with this id.")
        return rows[0]

    def upload(self, file: UploadFile) -> ApiUpload:
        filename = _filename(file.filename or "")
        document, outcome = save_document(
            self._sb,
            workspace_id=self._workspace_id,
            uploader=None,
            filename=filename,
            body=read_upload(file),
            content_type=file.content_type,
            may_replace=lambda d: d["filename"] == filename,
            max_documents=get_settings().MAX_DOCUMENTS_PER_WORKSPACE,
        )
        if document["filename"] != filename:
            # Reporting success would hide that this name was not stored or updated.
            raise HTTPException(
                409, f"The library already has this content, under the name {document['filename']}."
            )
        return ApiUpload.from_row(document, result=outcome)

    def page(self, status: ApiStatus | None, cursor: UUID | None) -> ApiDocumentPage:
        # By id, so that uploads and deletions meanwhile do not shift the pages.
        query = self._select().order("id").limit(_PAGE_SIZE + 1)
        if status:
            query = query.in_("status", STORED_STATUSES[status])
        if cursor:
            query = query.gt("id", str(cursor))
        rows = query.execute().data
        documents = [ApiDocument.from_row(r) for r in rows[:_PAGE_SIZE]]
        more = len(rows) > _PAGE_SIZE
        return ApiDocumentPage(documents=documents, next_cursor=documents[-1].id if more else None)

    def get(self, document_id: UUID) -> ApiDocument:
        return ApiDocument.from_row(self._find(document_id))

    def delete(self, document_id: UUID) -> None:
        document = self._find(document_id)
        remove_file(self._sb, document["storage_path"])
        self._sb.table("documents").delete().eq("id", str(document_id)).eq(
            "workspace_id", str(self._workspace_id)
        ).execute()


def open_workspace(key: str) -> WorkspaceDocuments | None:
    """None if the key is unknown, expired or revoked. Checked on every request, so
    revoking a key works at once."""
    if not _KEY_RE.fullmatch(key):
        return None
    sb = get_service_supabase()
    rows = sb.rpc("use_api_key", {"presented_hash": hash_secret(key)}).execute().data
    return WorkspaceDocuments(sb, UUID(rows[0]["workspace_id"]), UUID(rows[0]["key_id"])) if rows else None


def _filename(name: str) -> str:
    """Spaces become underscores, as in the interface. Other characters are refused:
    replacing them could make two different names equal, and one file would silently
    overwrite the other."""
    wanted = name.replace(" ", "_")
    if not wanted or safe_filename(wanted) != wanted:
        raise HTTPException(
            400,
            "Send a file name that has only the letters A-Z, digits, spaces, dots, hyphens "
            "and underscores.",
        )
    return wanted
