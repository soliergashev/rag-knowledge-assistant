-- Persist citations with each assistant message so they survive a page reload.
-- Shape: [{document_id, document_name, chunk_index, score}, ...]
-- document_name is a snapshot: the citation stays readable if the document is
-- later deleted. Existing row-level security policies on messages apply.

alter table public.messages
  add column if not exists sources jsonb not null default '[]'::jsonb;
