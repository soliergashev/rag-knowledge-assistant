-- 4.1 metadata extraction: one JSONB blob per document. The shape is defined by
-- the DocumentMetadata Pydantic model (summary, category, tags); '{}' means the
-- document has not been labeled yet.

alter table public.documents
  add column if not exists metadata jsonb not null default '{}'::jsonb;

create index if not exists documents_metadata_gin
  on public.documents using gin (metadata);
