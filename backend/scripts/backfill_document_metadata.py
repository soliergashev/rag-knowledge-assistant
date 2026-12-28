"""Label documents that have no metadata yet. Idempotent.

Run after migration 010, or to retry documents whose extraction failed:

    python -m scripts.backfill_document_metadata
"""

import logging
import sys

from app.config import get_settings
from app.db.supabase_client import get_service_supabase
from app.services.metadata_service import extract_metadata
from app.services.parsing_service import extract_text
from app.tracing import get_openai_client

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("backfill_document_metadata")


def main() -> int:
    settings = get_settings()
    sb = get_service_supabase()
    documents = (
        sb.table("documents")
        .select("id, filename, storage_path")
        .eq("status", "ready")
        .eq("metadata", "{}")
        .execute()
        .data
    )
    logger.info("%d documents need metadata", len(documents))

    failed = 0
    for doc in documents:
        try:
            blob = sb.storage.from_(settings.STORAGE_BUCKET).download(doc["storage_path"])
            metadata = extract_metadata(
                get_openai_client(),
                extract_text(doc["storage_path"], blob),
                model=settings.METADATA_MODEL,
            )
            sb.table("documents").update({"metadata": metadata.model_dump()}).eq(
                "id", doc["id"]
            ).execute()
            logger.info("%s: %s %s", doc["filename"], metadata.category, metadata.tags)
        except Exception:
            logger.exception("FAILED %s", doc["filename"])
            failed += 1

    logger.info("done, updated=%d failed=%d", len(documents) - failed, failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
