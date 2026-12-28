import logging

from langsmith import traceable

from app.config import get_settings
from app.services.embedding_service import embed_passages, get_embedder
from app.services.hashing_service import compute_content_hash
from app.services.metadata_service import get_labeler, metadata_or_empty
from app.services.parsing_service import extract_with_pages, page_range
from app.services.processing_queue import Job

logger = logging.getLogger(__name__)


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


@traceable(
    run_type="chain",
    name="process_document",
    process_inputs=lambda inputs: {"document_id": str(inputs["job"].document_id)},
)
def process_document(job: Job) -> dict:
    """Parse, label, chunk and embed one document, and replace its stored passages.

    Passages whose text is unchanged keep their vectors, if the same model made them.
    The old passages stay searchable until the new ones are ready.
    """
    settings = get_settings()
    embedder = get_embedder()
    text, page_starts = extract_with_pages(job.storage_path, job.download())
    chunks = chunk_with_hashes(
        text, chunk_size=settings.CHUNK_SIZE, overlap=settings.CHUNK_OVERLAP
    )
    if not chunks:
        raise ValueError("No text was found in this file.")
    job.save_labels(metadata_or_empty(get_labeler(), text))

    known = job.stored_vectors() if job.embedding_model == embedder.model else {}
    # A text that occurs twice is embedded once.
    new = {digest: content for content, digest in chunks if digest not in known}
    vectors = known | dict(zip(new, embed_passages(embedder, list(new.values())), strict=True))
    pages = chunk_pages(
        [content for content, _ in chunks],
        overlap=settings.CHUNK_OVERLAP,
        page_starts=page_starts,
    )
    job.replace_chunks(
        embedder.model,
        [
            {
                "chunk_index": i,
                "content": content,
                "content_hash": digest,
                "embedding": vectors[digest],
                **pages[i],
            }
            for i, (content, digest) in enumerate(chunks)
        ],
    )
    job.finish()
    result = {"chunks": len(chunks), "embedded": len(new)}
    logger.info("processed %s: %s", job.document_id, result)
    return result
