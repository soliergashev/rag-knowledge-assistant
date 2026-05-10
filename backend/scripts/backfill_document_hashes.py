"""One-shot backfill of documents.content_hash from Storage blob bytes.

Idempotent — only updates rows where content_hash IS NULL. Run once after
migration 007 is applied:

    python -m scripts.backfill_document_hashes
"""

import logging
import sys

from app.config import get_settings
from app.db.supabase_client import get_service_supabase
from app.services.hashing_service import compute_content_hash

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("backfill_document_hashes")


def main() -> int:
    settings = get_settings()
    sb = get_service_supabase()

    rows = (
        sb.table("documents")
        .select("id, user_id, filename, storage_path")
        .is_("content_hash", "null")
        .execute()
        .data
    )
    logger.info("found %d documents needing backfill", len(rows))

    updated = 0
    skipped = 0
    for row in rows:
        try:
            blob = sb.storage.from_(settings.STORAGE_BUCKET).download(
                row["storage_path"]
            )
        except Exception as e:
            logger.warning(
                "skip %s (%s) — storage download failed: %s",
                row["id"],
                row["filename"],
                e,
            )
            skipped += 1
            continue

        digest = compute_content_hash(blob)
        sb.table("documents").update({"content_hash": digest}).eq(
            "id", row["id"]
        ).execute()
        updated += 1

    logger.info("done — updated=%d skipped=%d", updated, skipped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
