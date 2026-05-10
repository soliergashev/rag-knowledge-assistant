create extension if not exists "pgcrypto";

create table public.threads (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  openai_conversation_id text not null,
  title text not null default 'New chat',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index threads_user_id_updated_at_idx
  on public.threads(user_id, updated_at desc);

alter table public.threads enable row level security;

create policy "threads_select_own" on public.threads
  for select using (auth.uid() = user_id);

create policy "threads_insert_own" on public.threads
  for insert with check (auth.uid() = user_id);

create policy "threads_update_own" on public.threads
  for update using (auth.uid() = user_id);

create policy "threads_delete_own" on public.threads
  for delete using (auth.uid() = user_id);
