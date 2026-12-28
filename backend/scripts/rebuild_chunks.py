"""Re-chunk and re-embed stored documents after a change to the chunker.

Previews by default; pass --apply to write. Idempotent: documents whose stored
chunks already match the current chunker are skipped. Original files and
document ids are untouched.

    python -m scripts.rebuild_chunks
    python -m scripts.rebuild_chunks --apply
"""

import argparse
import logging
import sys

from app.config import get_settings
from app.db.supabase_client import get_service_supabase
from app.services.embedding_service import embed_batch
from app.services.ingestion_service import chunk_pages, chunk_with_hashes
from app.services.parsing_service import extract_with_pages
from app.tracing import get_openai_client

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("rebuild_chunks")

_BATCH = 200


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="write the changes")
    apply = parser.parse_args().apply

    settings = get_settings()
    sb = get_service_supabase()
    documents = (
        sb.table("documents")
        .select("id, user_id, filename, storage_path")
        .eq("status", "ready")
        .order("created_at")
        .execute()
        .data
    )
    logger.info("%d ready documents", len(documents))

    failed = 0
    for doc in documents:
        try:
            blob = sb.storage.from_(settings.STORAGE_BUCKET).download(doc["storage_path"])
            text, page_starts = extract_with_pages(doc["storage_path"], blob)
            chunks = chunk_with_hashes(
                text,
                chunk_size=settings.CHUNK_SIZE,
                overlap=settings.CHUNK_OVERLAP,
            )
            if not chunks:
                raise ValueError("document produced zero chunks")

            # One row past the expected count is enough to detect a mismatch.
            stored = (
                sb.table("document_chunks")
                .select("content_hash", count="exact")
                .eq("document_id", doc["id"])
                .order("chunk_index")
                .limit(len(chunks) + 1)
                .execute()
            )
            if [r["content_hash"] for r in stored.data] == [h for _, h in chunks]:
                logger.info("ok       %s (%d chunks)", doc["filename"], len(chunks))
                continue

            logger.info("rebuild  %s: %d -> %d chunks", doc["filename"], stored.count, len(chunks))
            if not apply:
                continue

            contents = [c for c, _ in chunks]
            pages = chunk_pages(
                contents, overlap=settings.CHUNK_OVERLAP, page_starts=page_starts
            )
            client = get_openai_client()
            embeddings = [
                e
                for i in range(0, len(contents), _BATCH)
                for e in embed_batch(client, contents[i : i + _BATCH], settings.EMBEDDING_MODEL)
            ]
            rows = [
                {
                    "document_id": doc["id"],
                    "user_id": doc["user_id"],
                    "chunk_index": i,
                    "content": content,
                    "content_hash": digest,
                    "embedding": embedding,
                    **pages[i],
                }
                for i, ((content, digest), embedding) in enumerate(
                    zip(chunks, embeddings, strict=True)
                )
            ]
            # Embeddings are ready before anything is removed. If an insert
            # fails, run the script again: the original file is still stored.
            sb.table("document_chunks").delete().eq("document_id", doc["id"]).execute()
            for i in range(0, len(rows), _BATCH):
                sb.table("document_chunks").insert(rows[i : i + _BATCH]).execute()
            sb.table("documents").update({"chunk_count": len(rows)}).eq("id", doc["id"]).execute()
        except Exception:
            logger.exception("FAILED   %s", doc["filename"])
            failed += 1

    logger.info("done, failed=%d%s", failed, "" if apply else " (preview only)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
