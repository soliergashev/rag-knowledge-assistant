from collections import Counter

from langsmith import traceable
from openai import OpenAI
from supabase import Client

from app.services.embedding_service import embed_batch
from app.services.rerank_service import rerank

_MAX_CATEGORIES = 40


def list_categories(user_sb: Client) -> list[str]:
    """The categories in the user's library, most common first."""
    rows = (
        user_sb.table("documents").select("metadata").eq("status", "ready").execute().data
    ) or []
    counts = Counter(
        category for r in rows if (category := (r.get("metadata") or {}).get("category"))
    )
    return [category for category, _ in counts.most_common(_MAX_CATEGORIES)]


@traceable(run_type="retriever", name="search_documents")
def search_documents(
    *,
    user_sb: Client,
    openai_client: OpenAI,
    query: str,
    top_k: int,
    embedding_model: str,
    candidates: int,
    rerank_model: str,
    category: str | None = None,
) -> dict:
    """Fetch the `candidates` most similar chunks and rerank them to `top_k`.

    Returns a dict with two parallel views of the hits:
      - `results`: full payload (incl. content) — handed to the model as the tool result.
      - `sources`: same minus `content` — surfaced to the SSE client for citations.

    If a filter matches nothing, the search is repeated without it and `note`
    tells the model so.
    """
    [embedding] = embed_batch(openai_client, [query], embedding_model)

    def run(filter_jsonb: dict | None) -> list[dict]:
        params = {
            "query_embedding": embedding,
            "match_count": max(candidates, top_k),
            "filter_jsonb": filter_jsonb,
        }
        return user_sb.rpc("search_document_chunks", params).execute().data or []

    filter_jsonb = {"category": category} if category else None
    rows = run(filter_jsonb)
    note = None
    if filter_jsonb and not rows:
        rows = run(None)
        note = "No documents matched the filter, so all documents were searched."

    best = rerank(
        openai_client, query, [r["content"] for r in rows], top_k=top_k, model=rerank_model
    )
    rows = [rows[i] for i in best]

    results = [
        {
            "content": r["content"],
            "document_id": r["document_id"],
            "document_name": r["document_name"],
            "category": (r.get("document_metadata") or {}).get("category"),
            "chunk_index": r["chunk_index"],
            "score": r["similarity"],
        }
        for r in rows
    ]
    sources = [{k: v for k, v in r.items() if k != "content"} for r in results]
    output: dict = {"results": results, "sources": sources}
    if note:
        output["note"] = note
    return output
