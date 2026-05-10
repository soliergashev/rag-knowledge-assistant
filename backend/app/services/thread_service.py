from uuid import UUID

from fastapi import HTTPException, status
from supabase import Client

from app.models.thread import Thread


def _row_to_thread(row: dict) -> Thread:
    return Thread.model_validate(row)


def create_thread(user_sb: Client, user_id: str, title: str | None) -> Thread:
    payload = {"user_id": user_id, "title": title or "New chat"}
    res = user_sb.table("threads").insert(payload).execute()
    if not res.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="failed to insert thread",
        )
    return _row_to_thread(res.data[0])


def list_threads(user_sb: Client, user_id: str) -> list[Thread]:
    res = (
        user_sb.table("threads")
        .select("*")
        .eq("user_id", user_id)
        .order("updated_at", desc=True)
        .execute()
    )
    return [_row_to_thread(r) for r in (res.data or [])]


def get_thread(user_sb: Client, thread_id: UUID) -> Thread:
    res = (
        user_sb.table("threads")
        .select("*")
        .eq("id", str(thread_id))
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="thread not found"
        )
    return _row_to_thread(res.data[0])


def delete_thread(user_sb: Client, thread_id: UUID) -> None:
    # Confirms ownership via RLS-scoped select before delete (raises 404 if not visible).
    get_thread(user_sb, thread_id)
    user_sb.table("threads").delete().eq("id", str(thread_id)).execute()


def update_thread_title(user_sb: Client, thread_id: UUID, title: str) -> None:
    user_sb.table("threads").update({"title": title}).eq("id", str(thread_id)).execute()
