import json
from collections.abc import Iterator
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from openai import OpenAI
from supabase import Client

from app.config import get_settings
from app.deps import (
    get_current_user,
    get_openai_dep,
    get_openrouter_dep,
    get_user_supabase_dep,
)
from app.models.chat import CurrentUser, SendMessageRequest
from app.services import retrieval_service, thread_service
from app.services.chat_service import stream_chat

router = APIRouter(prefix="/api/threads", tags=["chat"])

_DEFAULT_TITLE = "New chat"

SEARCH_TOOL: dict = {
    "type": "function",
    "function": {
        "name": "search_documents",
        "description": (
            "Search the user's uploaded documents for passages relevant to a query. "
            "Use this whenever the user asks about their materials, files, notes, or "
            "anything that might be in their knowledge base."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "A focused search query, ideally rephrased from the user's message for retrieval.",
                }
            },
            "required": ["query"],
        },
    },
}


def _sse_event(payload: dict) -> bytes:
    return f"data: {json.dumps(payload)}\n\n".encode()


def _load_history(user_sb: Client, thread_id: UUID) -> list[dict]:
    res = (
        user_sb.table("messages")
        .select("role, content")
        .eq("thread_id", str(thread_id))
        .order("created_at")
        .execute()
    )
    return [{"role": r["role"], "content": r["content"]} for r in (res.data or [])]


@router.post("/{thread_id}/messages")
def send_message(
    thread_id: UUID,
    body: SendMessageRequest,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
    chat_client: OpenAI = Depends(get_openrouter_dep),
    embeddings_client: OpenAI = Depends(get_openai_dep),
) -> StreamingResponse:
    thread = thread_service.get_thread(user_sb, thread_id)
    settings = get_settings()
    history = _load_history(user_sb, thread_id)

    # Persist the user message immediately so it survives a dropped connection.
    user_sb.table("messages").insert(
        {"thread_id": str(thread_id), "role": "user", "content": body.content}
    ).execute()

    def _dispatch_search(args: dict) -> dict:
        return retrieval_service.search_documents(
            user_sb=user_sb,
            openai_client=embeddings_client,
            query=args.get("query", ""),
            top_k=settings.RETRIEVAL_TOP_K,
            embedding_model=settings.EMBEDDING_MODEL,
        )

    def event_stream() -> Iterator[bytes]:
        assistant_text = ""
        sources: list[dict] = []
        for event in stream_chat(
            chat_client,
            history=history,
            user_input=body.content,
            model=settings.CHAT_MODEL,
            tools=[SEARCH_TOOL],
            tool_dispatch={"search_documents": _dispatch_search},
            max_tool_turns=settings.MAX_TOOL_TURNS,
        ):
            if event["type"] == "final":
                assistant_text = event["assistant_text"]
                continue
            if event["type"] == "tool_end":
                sources.extend(event["sources"])
            yield _sse_event(event)

        if assistant_text:
            user_sb.table("messages").insert(
                {
                    "thread_id": str(thread_id),
                    "role": "assistant",
                    "content": assistant_text,
                    "sources": sources,
                }
            ).execute()

        if thread.title == _DEFAULT_TITLE:
            new_title = body.content[:60].strip() or _DEFAULT_TITLE
            if new_title != _DEFAULT_TITLE:
                thread_service.update_thread_title(user_sb, thread_id, new_title)
                yield _sse_event({"type": "title", "title": new_title})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
