-- Which model made each document's search vectors, and which model wrote each
-- answer. Requires 012_ui_redesign.sql.
-- Safe to run while an older version of the app is in use.

-- Every existing document was indexed with OpenAI's model.
alter table public.documents
  add column if not exists embedding_model text not null default 'text-embedding-3-small';

alter table public.messages
  add column if not exists model text;

-- Vectors from different models cannot be compared, so a search only looks at
-- documents indexed with the model that made the query vector.
-- Both versions are dropped to avoid a second overload, and so this can run again.
drop function if exists public.search_document_chunks(vector, integer, jsonb, uuid[]);
drop function if exists public.search_document_chunks(vector, integer, jsonb, uuid[], text);

create function public.search_document_chunks(
  query_embedding vector(1536),
  match_count int default 5,
  filter_jsonb jsonb default null,
  document_ids uuid[] default null,
  query_model text default 'text-embedding-3-small'
) returns table (
  chunk_id uuid,
  document_id uuid,
  document_name text,
  document_metadata jsonb,
  chunk_index int,
  content text,
  page_start int,
  page_end int,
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
      c.page_start,
      c.page_end,
      c.embedding <=> query_embedding as distance
    from public.document_chunks c
    join public.documents d on d.id = c.document_id
    where c.user_id = auth.uid()
      and d.embedding_model = query_model
      and (filter_jsonb is null or d.metadata @> filter_jsonb)
      and (document_ids is null or c.document_id = any (document_ids))
  )
  select id, document_id, filename, metadata, chunk_index, content,
         page_start, page_end, 1 - distance
  from candidates
  order by distance
  limit match_count;
$$;

notify pgrst, 'reload schema';
