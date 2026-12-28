from uuid import UUID

from fastapi import APIRouter, Depends, Query
from supabase import Client

from app.deps import get_current_user, get_user_supabase_dep
from app.models.chat import CurrentUser, MessageOut
from app.services import thread_service

router = APIRouter(prefix="/api/threads", tags=["messages"])


@router.get("/{thread_id}/messages", response_model=list[MessageOut])
def list_messages(
    thread_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> list[MessageOut]:
    # Confirms the caller can see the thread (RLS); raises 404 otherwise.
    thread_service.get_thread(user_sb, thread_id)

    res = (
        user_sb.table("messages")
        .select("id, role, content, created_at, sources")
        .eq("thread_id", str(thread_id))
        .order("created_at")
        .limit(limit)
        .execute()
    )
    return [
        MessageOut(
            id=r["id"],
            role=r["role"],
            content=r["content"],
            created_at=r["created_at"],
            sources=r.get("sources") or [],
        )
        for r in (res.data or [])
    ]
