import hashlib


def compute_content_hash(blob: bytes) -> str:
    """SHA-256 of raw bytes, prefixed for future algo evolution.

    Used at two layers:
      - documents.content_hash — over the uploaded file's raw bytes (dedup gate).
      - document_chunks.content_hash (3.2) — over a chunk's UTF-8 encoded content
        (incremental-update embedding reuse).
    """
    return f"sha256:{hashlib.sha256(blob).hexdigest()}"
