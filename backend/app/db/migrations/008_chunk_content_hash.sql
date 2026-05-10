-- 3.2 record manager: per-chunk content hash for incremental re-ingest.
-- Used to look up matching old chunks when re-ingesting a modified document
-- so we can reuse their embeddings instead of re-paying for embedding tokens.

alter table public.document_chunks
  add column content_hash text;

create index document_chunks_doc_hash_idx
  on public.document_chunks(document_id, content_hash);
