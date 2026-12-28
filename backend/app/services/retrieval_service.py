from collections import Counter

from langsmith import traceable
from supabase import Client

from app.services.embedding_service import Embedder, embed_query
from app.services.model_service import ModelConnection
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
    embedder: Embedder,
    query: str,
    top_k: int,
    candidates: int,
    reranker: ModelConnection | None,
    category: str | None = None,
    document_ids: list[str] | None = None,
) -> dict:
    """Fetch the `candidates` most similar chunks and rerank them to `top_k`.

    Without a `reranker`, the `top_k` most similar chunks are returned.

    `document_ids` limits every search to those documents.
    If a category filter matches nothing, the search is repeated without it and `note`
    tells the model so.
    """
    embedding = embed_query(embedder, query)

    def run(filter_jsonb: dict | None) -> list[dict]:
        params = {
            "query_embedding": embedding,
            "match_count": max(candidates, top_k) if reranker else top_k,
            "filter_jsonb": filter_jsonb,
            "query_model": embedder.model,
            "document_ids": document_ids,
        }
        return user_sb.rpc("search_document_chunks", params).execute().data or []

    filter_jsonb = {"category": category} if category else None
    rows = run(filter_jsonb)
    note = None
    if filter_jsonb and not rows:
        rows = run(None)
        note = "No documents matched the filter, so all documents were searched."

    if reranker:
        best = rerank(reranker, query, [r["content"] for r in rows], top_k=top_k)
        rows = [rows[i] for i in best]

    results = [
        {
            "content": r["content"],
            "document_id": r["document_id"],
            "document_name": r["document_name"],
            "category": (r.get("document_metadata") or {}).get("category"),
            "chunk_index": r["chunk_index"],
            "score": r["similarity"],
            "page_start": r.get("page_start"),
            "page_end": r.get("page_end"),
        }
        for r in rows
    ]
    output: dict = {"results": results}
    if note:
        output["note"] = note
    return output
