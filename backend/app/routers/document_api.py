"""The document API, for a company's own systems. Signs in with an API key, which
opens nothing else in the app."""

from uuid import UUID

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.models.document_api import ApiDocument, ApiDocumentPage, ApiError, ApiStatus, ApiUpload
from app.services.rate_limiter import RateLimiter
from app.services.workspace_documents import WorkspaceDocuments, open_workspace

_CODES = {
    400: "invalid_file",
    401: "invalid_key",
    403: "limit_reached",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "invalid_request",
    429: "rate_limited",
}

api = FastAPI(
    title="Document API",
    version="1",
    description=(
        "Keep the document library up to date from your own systems. An admin creates the "
        "key on the Members page. Send it as `Authorization: Bearer rka_...`."
    ),
    responses={code: {"model": ApiError} for code in (401, 422, 429)},
)
_bearer = HTTPBearer(auto_error=False, description="An API key, starting with rka_")
_limiter = RateLimiter()


def _error(code: int, message: str, headers=None) -> JSONResponse:
    body = {"error": {"code": _CODES.get(code, "error"), "message": message}}
    return JSONResponse(body, code, headers)


@api.exception_handler(StarletteHTTPException)
def _refused(_: Request, e: StarletteHTTPException) -> JSONResponse:
    return _error(e.status_code, str(e.detail), e.headers)


@api.exception_handler(RequestValidationError)
def _invalid(_: Request, e: RequestValidationError) -> JSONResponse:
    first = e.errors()[0]
    where = ".".join(str(part) for part in first["loc"][1:])
    return _error(422, f"{where}: {first['msg']}" if where else first["msg"])


@api.exception_handler(Exception)
def _failed(_: Request, __: Exception) -> JSONResponse:
    # The server logs the reason.
    body = {"error": {"code": "internal_error", "message": "Something went wrong. Try again later."}}
    return JSONResponse(body, 500)


def _documents(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> WorkspaceDocuments:
    documents = open_workspace(creds.credentials) if creds else None
    if documents is None:
        # The same for every reason, to give nothing away about a key.
        raise HTTPException(
            401, "The API key is missing or not valid.", {"WWW-Authenticate": "Bearer"}
        )
    wait = _limiter.seconds_to_wait(documents.key_id, get_settings().API_REQUESTS_PER_MINUTE)
    if wait:
        raise HTTPException(
            429, f"Too many requests. Try again in {wait} seconds.", {"Retry-After": str(wait)}
        )
    return documents


@api.post(
    "/documents",
    status_code=status.HTTP_202_ACCEPTED,
    responses={code: {"model": ApiError} for code in (400, 403, 409)},
)
def upload_document(
    file: UploadFile = File(...), documents: WorkspaceDocuments = Depends(_documents)
) -> ApiUpload:
    """Add a document, or update the one with the same file name.

    Repeating a call is safe: the same file changes nothing. Processing continues after
    the response, so ask for the document until its status is `ready` or `failed`."""
    return documents.upload(file)


@api.get("/documents")
def list_documents(
    status: ApiStatus | None = None,
    cursor: UUID | None = None,
    documents: WorkspaceDocuments = Depends(_documents),
) -> ApiDocumentPage:
    """Up to 100 documents at a time, in no particular order."""
    return documents.page(status, cursor)


@api.get("/documents/{document_id}", responses={404: {"model": ApiError}})
def get_document(
    document_id: UUID, documents: WorkspaceDocuments = Depends(_documents)
) -> ApiDocument:
    return documents.get(document_id)


@api.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"model": ApiError}},
)
def delete_document(
    document_id: UUID, documents: WorkspaceDocuments = Depends(_documents)
) -> None:
    documents.delete(document_id)
