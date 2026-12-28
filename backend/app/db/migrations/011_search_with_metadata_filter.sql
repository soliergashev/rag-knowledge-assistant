-- 4.2 filtered retrieval. Requires 010_document_metadata.sql.
--
-- The old function is dropped first: adding a parameter with "create or replace"
-- would create a second overload and make two-argument calls ambiguous.
--
-- Candidates are narrowed to the user's matching chunks before ranking, so
-- results are exact. An approximate index scan applies filters only after
-- picking neighbors, and can return too few rows. Cost grows with the number of
-- chunks one user owns, not with the whole table.

drop function if exists public.search_document_chunks(vector, integer);

create or replace function public.search_document_chunks(
  query_embedding vector(1536),
  match_count int default 5,
  filter_jsonb jsonb default null
) returns table (
  chunk_id uuid,
  document_id uuid,
  document_name text,
  document_metadata jsonb,
  chunk_index int,
  content text,
  similarity float
) language sql stable as $$
  with candidates as materialized (
    select
      c.id,
      c.document_id,
      d.filename,
      d.metadata,
      c.chunk_index,
      c.content,
      c.embedding <=> query_embedding as distance
    from public.document_chunks c
    join public.documents d on d.id = c.document_id
    where c.user_id = auth.uid()
      and (filter_jsonb is null or d.metadata @> filter_jsonb)
  )
  select id, document_id, filename, metadata, chunk_index, content, 1 - distance
  from candidates
  order by distance
  limit match_count;
$$;

notify pgrst, 'reload schema';
