import logging
from uuid import UUID

from langsmith import traceable
from supabase import Client

from app.config import get_settings
from app.db.supabase_client import get_user_supabase
from app.services.embedding_service import embed_passages, get_embedder
from app.services.hashing_service import compute_content_hash
from app.services.metadata_service import get_labeler, metadata_or_empty
from app.services.parsing_service import extract_with_pages, page_range

logger = logging.getLogger(__name__)


_ROWS_PER_INSERT = 200
_SEPARATORS: tuple[str, ...] = ("\n\n", "\n", ". ", " ")


def chunk_with_hashes(
    text: str, *, chunk_size: int, overlap: int
) -> list[tuple[str, str]]:
    """Chunk + hash in one call. Hash is over UTF-8 bytes of each chunk."""
    return [
        (c, compute_content_hash(c.encode("utf-8")))
        for c in chunk_text(text, chunk_size=chunk_size, overlap=overlap)
    ]


def chunk_text(text: str, *, chunk_size: int, overlap: int) -> list[str]:
    """Recursive character splitter.

    Greedily fills `chunk_size`, preferring to break at the highest-priority
    separator in the second half of the window. Falls back to a hard slice when
    no separator fits. Each chunk starts `overlap` characters before the end of
    the previous one, so `overlap` must be less than half of `chunk_size`.
    """
    if not 0 <= overlap < chunk_size / 2:
        raise ValueError("overlap must be >= 0 and less than half of chunk_size")

    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    cursor = 0
    n = len(text)

    while cursor < n:
        end = min(cursor + chunk_size, n)
        if end == n:
            chunks.append(text[cursor:end])
            break

        # A break near the start of the window would leave the next cursor almost
        # where it is now, emitting a run of near-identical chunks.
        earliest = cursor + chunk_size // 2
        cut = end
        for sep in _SEPARATORS:
            idx = text.rfind(sep, earliest, end)
            if idx != -1:
                cut = idx + len(sep)
                break

        chunks.append(text[cursor:cut])
        cursor = cut - overlap

    return chunks


def chunk_pages(chunks: list[str], *, overlap: int, page_starts: list[int]) -> list[dict]:
    """The `page_start` and `page_end` columns for each chunk of one document."""
    columns, begin = [], 0
    for chunk in chunks:
        lead = len(chunk) - len(chunk.lstrip())
        pages = page_range(page_starts, begin + lead, begin + len(chunk.rstrip()))
        first, last = pages or (None, None)
        columns.append({"page_start": first, "page_end": last})
        begin += len(chunk) - overlap
    return columns


def _insert_chunks(user_sb: Client, rows: list[dict]) -> None:
    for i in range(0, len(rows), _ROWS_PER_INSERT):
        user_sb.table("document_chunks").insert(rows[i : i + _ROWS_PER_INSERT]).execute()


@traceable(run_type="chain", name="process_document")
def process_document(
    *,
    document_id: UUID,
    user_id: str,
    user_jwt: str,
) -> None:
    """Background pipeline: chunking → embedding → chunk inserts → status='ready'.

    Builds its own user-scoped Supabase client from the captured JWT so the
    function is independent of the request lifecycle and works as a
    BackgroundTask.
    """
    settings = get_settings()
    user_sb = get_user_supabase(user_jwt)
    doc_id_str = str(document_id)

    try:
        user_sb.table("documents").update({"status": "chunking"}).eq(
            "id", doc_id_str
        ).execute()

        doc = (
            user_sb.table("documents")
            .select("storage_path")
            .eq("id", doc_id_str)
            .single()
            .execute()
            .data
        )
        blob = user_sb.storage.from_(settings.STORAGE_BUCKET).download(
            doc["storage_path"]
        )
        text, page_starts = extract_with_pages(doc["storage_path"], blob)

        chunks = chunk_with_hashes(
            text, chunk_size=settings.CHUNK_SIZE, overlap=settings.CHUNK_OVERLAP
        )
        if not chunks:
            raise ValueError("document produced zero chunks")

        metadata = metadata_or_empty(get_labeler(), text)
        user_sb.table("documents").update(
            {"status": "embedding", "metadata": metadata}
        ).eq("id", doc_id_str).execute()

        contents = [c for c, _ in chunks]
        pages = chunk_pages(contents, overlap=settings.CHUNK_OVERLAP, page_starts=page_starts)
        embedder = get_embedder()
        embeddings = embed_passages(embedder, contents)

        rows = [
            {
                "document_id": doc_id_str,
                "user_id": user_id,
                "chunk_index": i,
                "content": c,
                "content_hash": h,
                "embedding": e,
                **page,
            }
            for i, ((c, h), e, page) in enumerate(
                zip(chunks, embeddings, pages, strict=True)
            )
        ]
        user_sb.table("documents").update({"embedding_model": embedder.model}).eq(
            "id", doc_id_str
        ).execute()
        _insert_chunks(user_sb, rows)

        user_sb.table("documents").update(
            {"status": "ready", "chunk_count": len(chunks), "error": None}
        ).eq("id", doc_id_str).execute()

    except Exception as e:
        logger.exception("ingestion failed for %s", document_id)
        user_sb.table("documents").update(
            {"status": "failed", "error": str(e)[:500]}
        ).eq("id", doc_id_str).execute()


@traceable(run_type="chain", name="process_document_incremental")
def process_document_incremental(
    *,
    document_id: UUID,
    user_id: str,
    user_jwt: str,
) -> dict:
    """Re-ingest a document by diffing chunks against the existing set.

    Reuses embeddings keyed by chunk content hash, if the same model made them. Only chunks whose hash
    isn't in the existing set get re-embedded. Returns
    `{"unchanged": N, "new": M, "removed": K}` for tracing.

    Failure mode (per 3.2 plan): if the embedding step fails, the document is
    marked `failed` and the original chunks are preserved (we delete-then-insert
    only after embeddings are computed). If the insert fails after the delete,
    chunks are gone but the storage object is intact and the user can re-upload.
    """
    settings = get_settings()
    user_sb = get_user_supabase(user_jwt)
    doc_id_str = str(document_id)

    try:
        existing = (
            user_sb.table("document_chunks")
            .select("content_hash, embedding")
            .eq("document_id", doc_id_str)
            .execute()
            .data
        ) or []
        old_count = len(existing)
        doc = (
            user_sb.table("documents")
            .select("storage_path, embedding_model")
            .eq("id", doc_id_str)
            .single()
            .execute()
            .data
        )
        # Vectors from another model cannot be mixed with new ones.
        embedder = get_embedder()
        reusable = existing if doc["embedding_model"] == embedder.model else []
        hash_to_embedding: dict[str, list[float]] = {
            r["content_hash"]: r["embedding"]
            for r in reusable
            if r.get("content_hash")
        }

        user_sb.table("documents").update({"status": "chunking"}).eq(
            "id", doc_id_str
        ).execute()

        blob = user_sb.storage.from_(settings.STORAGE_BUCKET).download(
            doc["storage_path"]
        )
        text, page_starts = extract_with_pages(doc["storage_path"], blob)

        new_chunks = chunk_with_hashes(
            text, chunk_size=settings.CHUNK_SIZE, overlap=settings.CHUNK_OVERLAP
        )
        if not new_chunks:
            raise ValueError("document produced zero chunks")

        metadata = metadata_or_empty(get_labeler(), text)
        user_sb.table("documents").update(
            {"status": "embedding", "metadata": metadata}
        ).eq("id", doc_id_str).execute()

        # Partition: which new chunks need a fresh embedding vs which can
        # reuse one from the existing set.
        to_embed_indices = [
            i for i, (_c, h) in enumerate(new_chunks) if h not in hash_to_embedding
        ]
        to_embed_texts = [new_chunks[i][0] for i in to_embed_indices]

        new_embeddings: list[list[float]] = (
            embed_passages(embedder, to_embed_texts) if to_embed_texts else []
        )

        pages = chunk_pages(
            [c for c, _ in new_chunks],
            overlap=settings.CHUNK_OVERLAP,
            page_starts=page_starts,
        )
        rows = []
        embed_iter = iter(new_embeddings)
        for i, (content, h) in enumerate(new_chunks):
            embedding = (
                hash_to_embedding[h] if h in hash_to_embedding else next(embed_iter)
            )
            rows.append(
                {
                    "document_id": doc_id_str,
                    "user_id": user_id,
                    "chunk_index": i,
                    "content": content,
                    "content_hash": h,
                    "embedding": embedding,
                    **pages[i],
                }
            )

        # Replace chunks (no real transaction available in supabase-py;
        # accept the small inconsistency window between delete and insert).
        user_sb.table("document_chunks").delete().eq(
            "document_id", doc_id_str
        ).execute()
        user_sb.table("documents").update({"embedding_model": embedder.model}).eq(
            "id", doc_id_str
        ).execute()
        _insert_chunks(user_sb, rows)

        user_sb.table("documents").update(
            {"status": "ready", "chunk_count": len(rows), "error": None}
        ).eq("id", doc_id_str).execute()

        unchanged = len(new_chunks) - len(to_embed_indices)
        diff = {
            "unchanged": unchanged,
            "new": len(to_embed_indices),
            "removed": max(0, old_count - unchanged),
        }
        logger.info("incremental ingest %s: %s", document_id, diff)
        return diff

    except Exception as e:
        logger.exception("incremental ingestion failed for %s", document_id)
        user_sb.table("documents").update(
            {"status": "failed", "error": str(e)[:500]}
        ).eq("id", doc_id_str).execute()
        return {"unchanged": 0, "new": 0, "removed": 0}
