from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from supabase import Client

from app.deps import get_current_user, get_membership, get_user_supabase_dep
from app.models.chat import CurrentUser
from app.models.thread import ThreadCreate, ThreadOut, ThreadUpdate
from app.models.workspace import Membership
from app.services import thread_service

router = APIRouter(prefix="/api/threads", tags=["threads"])


@router.get("", response_model=list[ThreadOut])
def list_threads(
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> list[ThreadOut]:
    threads = thread_service.list_threads(user_sb, user.id)
    return [ThreadOut.model_validate(t.model_dump()) for t in threads]


@router.post("", response_model=ThreadOut, status_code=status.HTTP_201_CREATED)
def create_thread(
    body: ThreadCreate,
    user: CurrentUser = Depends(get_current_user),
    _: Membership = Depends(get_membership),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> ThreadOut:
    thread = thread_service.create_thread(user_sb, user.id, body.title)
    return ThreadOut.model_validate(thread.model_dump())


@router.get("/search", response_model=list[ThreadOut])
def search_threads(
    q: str = Query(min_length=1, max_length=200),
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> list[ThreadOut]:
    threads = thread_service.search_threads(user_sb, q)
    return [ThreadOut.model_validate(t.model_dump()) for t in threads]


@router.patch("/{thread_id}", response_model=ThreadOut)
def update_thread(
    thread_id: UUID,
    body: ThreadUpdate,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> ThreadOut:
    changes = body.model_dump(exclude_none=True)
    thread = thread_service.update_thread(user_sb, thread_id, changes)
    return ThreadOut.model_validate(thread.model_dump())


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_thread(
    thread_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    thread_service.delete_thread(user_sb, thread_id)
