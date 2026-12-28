import json
from collections.abc import Generator
from uuid import UUID, uuid4

from anyio import CancelScope
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from openai import OpenAI
from starlette.types import Receive, Scope, Send
from supabase import Client

from app.config import get_settings
from app.deps import (
    get_current_user,
    get_local_dep,
    get_openai_dep,
    get_openrouter_dep,
    get_user_supabase_dep,
)
from app.models.chat import CurrentUser, SendMessageRequest
from app.services import retrieval_service, thread_service
from app.services.answer_service import Answer, stream_answer
from app.services.citation_service import Citations
from app.services.embedding_service import get_embedder
from app.services.history_service import build_history
from app.services.model_service import ModelConnection, find_model

router = APIRouter(prefix="/api/threads", tags=["chat"])

_DEFAULT_TITLE = "New chat"


class AnswerStream(StreamingResponse):
    """Server-sent events that are always closed, also when the user disconnects.

    Starlette abandons the generator on a disconnect. Closing it runs its cleanup,
    which saves the part of the answer the user saw.
    """

    def __init__(self, events: Generator[bytes]) -> None:
        self._events = events
        super().__init__(
            events,
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with CancelScope(shield=True):
                await run_in_threadpool(self._events.close)


def build_search_tool(categories: list[str]) -> dict:
    """Search tool schema, offering only categories the user's library has.

    Tags are deliberately not offered: in testing, the model added tag filters
    nobody asked for, which can hide relevant documents.
    """
    description = (
        "Search the user's uploaded documents for passages relevant to a query. "
        "Use this whenever the user asks about their materials, files, notes, or "
        "anything that might be in their knowledge base."
    )
    properties: dict = {
        "query": {
            "type": "string",
            "description": "A focused search query, ideally rephrased from the user's message for retrieval.",
        }
    }
    if categories:
        properties["category"] = {
            "type": "string",
            "enum": categories,
            "description": (
                "Only search documents of this kind. Set it when the user mentions "
                "this kind of document."
            ),
        }
        description += (
            " When the user names a kind of document that matches a category, such as "
            "'my invoice' or 'our policy', always set `category`. Omit it when the "
            "user names a specific file or no kind of document."
        )
    return {
        "type": "function",
        "function": {
            "name": "search_documents",
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": ["query"],
            },
        },
    }


def _sse_event(payload: dict) -> bytes:
    return f"data: {json.dumps(payload)}\n\n".encode()


def _load_history(user_sb: Client, thread_id: UUID, citations: Citations) -> list[dict]:
    res = (
        user_sb.table("messages")
        .select("role, content, origin, sources")
        .eq("thread_id", str(thread_id))
        .order("created_at")
        .execute()
    )
    return build_history(res.data or [], citations)


@router.post("/{thread_id}/messages")
def send_message(
    thread_id: UUID,
    body: SendMessageRequest,
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
    openrouter_client: OpenAI | None = Depends(get_openrouter_dep),
    local_client: OpenAI = Depends(get_local_dep),
    openai_client: OpenAI | None = Depends(get_openai_dep),
) -> StreamingResponse:
    thread = thread_service.get_thread(user_sb, thread_id)
    settings = get_settings()
    chosen = find_model(body.model)
    if chosen is None:
        raise HTTPException(422, "This model is not available. Choose another one.")
    chat_model = ModelConnection(
        local_client if chosen.local else openrouter_client, chosen.id, chosen.local
    )
    # With a local model, the passages are not sent to a cloud model for ranking.
    reranker = None if chosen.local else ModelConnection(openai_client, settings.RERANK_MODEL)
    top_k = settings.LOCAL_RETRIEVAL_TOP_K if chosen.local else settings.RETRIEVAL_TOP_K
    citations = Citations()
    history = _load_history(user_sb, thread_id, citations)
    document_ids = [str(d) for d in body.document_ids] if body.document_ids else None
    # With documents picked by hand, a category guess could only hide some of them.
    categories = [] if document_ids else retrieval_service.list_categories(user_sb)

    # Persist the user message immediately so it survives a dropped connection.
    user_sb.table("messages").insert(
        {"thread_id": str(thread_id), "role": "user", "content": body.content}
    ).execute()
    thread_service.mark_active(user_sb, thread_id)

    def search(args: dict) -> dict:
        output = retrieval_service.search_documents(
            user_sb=user_sb,
            embedder=get_embedder(),
            query=args.get("query", ""),
            top_k=top_k,
            candidates=settings.RERANK_CANDIDATES,
            reranker=reranker,
            category=args.get("category"),
            document_ids=document_ids,
        )
        results = [
            {
                "number": citations.add(r),
                "document_name": r["document_name"],
                "category": r["category"],
                "content": r["content"],
            }
            for r in output["results"]
        ]
        return {**output, "results": results}

    message_id = str(uuid4())
    answer = Answer()
    saved = False

    def save() -> list[dict]:
        nonlocal saved
        saved = True
        sources = citations.used_in(answer.text) if answer.origin == "documents" else []
        if answer.text:
            user_sb.table("messages").insert(
                {
                    "id": message_id,
                    "thread_id": str(thread_id),
                    "role": "assistant",
                    "content": answer.text,
                    "sources": sources,
                    "origin": answer.origin,
                    "model": chat_model.model,
                }
            ).execute()
        return sources

    def event_stream() -> Generator[bytes]:
        try:
            yield _sse_event({"type": "start", "message_id": message_id, "model": chat_model.model})
            if thread.title == _DEFAULT_TITLE:
                title = body.content[:60].strip() or _DEFAULT_TITLE
                thread_service.update_thread_title(user_sb, thread_id, title)
                yield _sse_event({"type": "title", "title": title})

            failed = False
            for event in stream_answer(
                chat_model.client,
                answer=answer,
                mode=body.mode,
                citations=citations,
                search=search,
                search_tool=build_search_tool(categories),
                history=history,
                user_input=body.content,
                model=chat_model.model,
                max_tool_turns=settings.MAX_TOOL_TURNS,
                max_tokens=settings.CHAT_MAX_TOKENS,
                reasoning_effort=chat_model.reasoning_effort,
                check_search=chat_model.local,
            ):
                failed = failed or event["type"] == "error"
                yield _sse_event(event)

            if not failed and not answer.text:
                failed = True
                yield _sse_event(
                    {"type": "error", "message": "The model returned an empty answer. Try again."}
                )
            sources = save()
            yield _sse_event({"type": "sources", "sources": sources, "origin": answer.origin})
            if not failed:
                yield _sse_event({"type": "done"})
        finally:
            # The user pressed stop or closed the page: keep what they saw.
            if not saved:
                save()

    return AnswerStream(event_stream())
