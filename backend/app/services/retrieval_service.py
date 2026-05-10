from langsmith import traceable
from openai import OpenAI
from supabase import Client

from app.services.embedding_service import embed_batch


@traceable(run_type="retriever", name="search_documents")
def search_documents(
    *,
    user_sb: Client,
    openai_client: OpenAI,
    query: str,
    top_k: int,
    embedding_model: str,
) -> dict:
    """Embed `query` and call the `search_document_chunks` RPC.

    Returns a dict with two parallel views of the hits:
      - `results`: full payload (incl. content) — handed to the model as the tool result.
      - `sources`: same minus `content` — surfaced to the SSE client for citations.
    """
    [embedding] = embed_batch(openai_client, [query], embedding_model)
    res = user_sb.rpc(
        "search_document_chunks",
        {"query_embedding": embedding, "match_count": top_k},
    ).execute()
    rows = res.data or []
    results = [
        {
            "content": r["content"],
            "document_id": r["document_id"],
            "document_name": r["document_name"],
            "chunk_index": r["chunk_index"],
            "score": r["similarity"],
        }
        for r in rows
    ]
    sources = [{k: v for k, v in r.items() if k != "content"} for r in results]
    return {"results": results, "sources": sources}
