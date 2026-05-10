-- 2.2 ingestion: documents + document_chunks tables, pgvector, RLS, search RPC.

create extension if not exists vector;

create type document_status as enum ('pending', 'chunking', 'embedding', 'ready', 'failed');

create table public.documents (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null references auth.users(id) on delete cascade,
  filename      text not null,
  byte_size     integer not null,
  storage_path  text not null,
  status        document_status not null default 'pending',
  error         text,
  chunk_count   integer not null default 0,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);
create index documents_user_id_created_at_idx on public.documents(user_id, created_at desc);

create table public.document_chunks (
  id            uuid primary key default gen_random_uuid(),
  document_id   uuid not null references public.documents(id) on delete cascade,
  user_id       uuid not null,
  chunk_index   integer not null,
  content       text not null,
  embedding     vector(1536) not null,
  created_at    timestamptz not null default now(),
  unique (document_id, chunk_index)
);
create index document_chunks_user_id_idx on public.document_chunks(user_id);
create index document_chunks_embedding_idx
  on public.document_chunks using ivfflat (embedding vector_cosine_ops) with (lists = 100);

alter table public.documents enable row level security;
alter table public.document_chunks enable row level security;

create policy "documents_owner_all" on public.documents
  for all using (user_id = auth.uid()) with check (user_id = auth.uid());

create policy "document_chunks_owner_all" on public.document_chunks
  for all using (user_id = auth.uid()) with check (user_id = auth.uid());

create or replace function public.search_document_chunks(
  query_embedding vector(1536),
  match_count int default 5
) returns table (
  chunk_id uuid,
  document_id uuid,
  document_name text,
  chunk_index int,
  content text,
  similarity float
) language sql stable as $$
  select
    c.id as chunk_id,
    c.document_id,
    d.filename as document_name,
    c.chunk_index,
    c.content,
    1 - (c.embedding <=> query_embedding) as similarity
  from public.document_chunks c
  join public.documents d on d.id = c.document_id
  where c.user_id = auth.uid()
  order by c.embedding <=> query_embedding
  limit match_count;
$$;

create or replace function public.touch_documents_updated_at() returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end; $$;
create trigger documents_set_updated_at before update on public.documents
  for each row execute function public.touch_documents_updated_at();
