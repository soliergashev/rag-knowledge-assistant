create table public.messages (
  id uuid primary key default gen_random_uuid(),
  thread_id uuid not null references public.threads(id) on delete cascade,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  created_at timestamptz not null default now()
);

create index messages_thread_id_created_at_idx
  on public.messages(thread_id, created_at);

alter table public.messages enable row level security;

-- RLS: messages are visible iff the user owns the parent thread.
create policy "messages_select_via_thread" on public.messages
  for select using (
    exists (
      select 1 from public.threads
      where threads.id = messages.thread_id
        and threads.user_id = auth.uid()
    )
  );

create policy "messages_insert_via_thread" on public.messages
  for insert with check (
    exists (
      select 1 from public.threads
      where threads.id = messages.thread_id
        and threads.user_id = auth.uid()
    )
  );

create policy "messages_delete_via_thread" on public.messages
  for delete using (
    exists (
      select 1 from public.threads
      where threads.id = messages.thread_id
        and threads.user_id = auth.uid()
    )
  );
