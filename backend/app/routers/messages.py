from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.deps import get_current_user, get_user_supabase_dep
from app.models.chat import CurrentUser, FeedbackRequest, MessageOut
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
        .select("id, role, content, created_at, sources, origin, feedback, model")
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
            origin=r.get("origin"),
            feedback=r.get("feedback"),
        )
        for r in (res.data or [])
    ]


@router.put(
    "/{thread_id}/messages/{message_id}/feedback", status_code=status.HTTP_204_NO_CONTENT
)
def rate_message(
    thread_id: UUID,
    message_id: UUID,
    body: FeedbackRequest,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    rated = (
        user_sb.table("messages")
        .update({"feedback": body.value})
        .eq("id", str(message_id))
        .eq("thread_id", str(thread_id))
        .eq("role", "assistant")
        .execute()
        .data
    )
    if not rated:
        raise HTTPException(status_code=404, detail="message not found")
