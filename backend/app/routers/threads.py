from uuid import UUID

from fastapi import APIRouter, Depends, status
from supabase import Client

from app.deps import get_current_user, get_user_supabase_dep
from app.models.chat import CurrentUser
from app.models.thread import ThreadCreate, ThreadOut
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
    user_sb: Client = Depends(get_user_supabase_dep),
) -> ThreadOut:
    thread = thread_service.create_thread(user_sb, user.id, body.title)
    return ThreadOut.model_validate(thread.model_dump())


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_thread(
    thread_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    thread_service.delete_thread(user_sb, thread_id)
