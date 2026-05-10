"""One-shot backfill of document_chunks.content_hash from the chunk's content.

Idempotent — only updates rows where content_hash IS NULL. Run once after
migration 008 is applied:

    python -m scripts.backfill_chunk_hashes
"""

import logging
import sys

from app.db.supabase_client import get_service_supabase
from app.services.hashing_service import compute_content_hash

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("backfill_chunk_hashes")


def main() -> int:
    sb = get_service_supabase()

    rows = (
        sb.table("document_chunks")
        .select("id, content")
        .is_("content_hash", "null")
        .execute()
        .data
    )
    logger.info("found %d chunks needing backfill", len(rows))

    updated = 0
    for row in rows:
        digest = compute_content_hash(row["content"].encode("utf-8"))
        sb.table("document_chunks").update({"content_hash": digest}).eq(
            "id", row["id"]
        ).execute()
        updated += 1

    logger.info("done — updated=%d", updated)
    return 0


if __name__ == "__main__":
    sys.exit(main())
