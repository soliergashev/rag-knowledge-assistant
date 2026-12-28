-- Chat organization, answer provenance, feedback, page ranges, and searching
-- selected documents. Requires 011_search_with_metadata_filter.sql.

alter table public.threads
  add column if not exists starred boolean not null default false;

-- origin: where the answer came from. Null for user messages, small talk, and
-- answers saved before this column existed.
alter table public.messages
  add column if not exists origin text
    check (origin in ('documents', 'general', 'not_found')),
  add column if not exists feedback smallint
    check (feedback in (-1, 1));

-- Users may rate a message in their own chats, and change nothing else in it.
drop policy if exists "messages_update_via_thread" on public.messages;
create policy "messages_update_via_thread" on public.messages
  for update using (
    exists (
      select 1 from public.threads
      where threads.id = messages.thread_id
        and threads.user_id = auth.uid()
    )
  ) with check (
    exists (
      select 1 from public.threads
      where threads.id = messages.thread_id
        and threads.user_id = auth.uid()
    )
  );
revoke update on public.messages from anon, authenticated;
grant update (feedback) on public.messages to authenticated;

alter table public.document_chunks
  add column if not exists page_start integer,
  add column if not exists page_end integer;

-- Chats whose title or messages contain the text, newest first. Row-level
-- security limits both tables to the caller's own rows.
create or replace function public.search_threads(search_text text)
returns setof public.threads language sql stable as $$
  select t.*
  from public.threads t
  where t.user_id = auth.uid()
    and (
      position(lower(search_text) in lower(t.title)) > 0
      or exists (
        select 1 from public.messages m
        where m.thread_id = t.id
          and position(lower(search_text) in lower(m.content)) > 0
      )
    )
  order by t.updated_at desc
  limit 30;
$$;

-- Dropped first for the same reason as in 011: avoid a second overload.
drop function if exists public.search_document_chunks(vector, integer, jsonb);

create or replace function public.search_document_chunks(
  query_embedding vector(1536),
  match_count int default 5,
  filter_jsonb jsonb default null,
  document_ids uuid[] default null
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
