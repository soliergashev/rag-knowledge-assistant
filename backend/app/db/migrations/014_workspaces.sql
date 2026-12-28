-- Workspaces: a shared document library with admins and users. Chats stay private.
-- Requires 013_embedding_model.sql. Back up the database first.
--
-- Every rule is enforced here, not only in the app: anyone signed in can call the
-- database directly with the public anon key.

begin;

-- Tables ---------------------------------------------------------------------

create table public.workspaces (
  id                 uuid primary key default gen_random_uuid(),
  name               text not null check (char_length(name) between 1 and 80),
  members_can_upload boolean not null default false,
  created_at         timestamptz not null default now()
);

create table public.workspace_members (
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  user_id      uuid not null references auth.users(id) on delete cascade,
  role         text not null check (role in ('admin', 'user')),
  created_at   timestamptz not null default now(),
  primary key (workspace_id, user_id),
  -- One workspace per person. Everything below relies on this.
  unique (user_id)
);

create table public.workspace_invitations (
  id           uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  email        text not null,
  role         text not null check (role in ('admin', 'user')),
  -- The link holds the token itself, which is never stored.
  token_hash   text not null unique,
  invited_by   uuid references auth.users(id) on delete cascade,
  created_at   timestamptz not null default now(),
  expires_at   timestamptz not null default now() + interval '7 days',
  unique (workspace_id, email)
);

-- Who the caller is ------------------------------------------------------------
-- "security definer" lets these read the members table without its policies, which
-- would otherwise call these functions again without end.

create function public.my_workspace_id() returns uuid
language sql stable security definer set search_path = '' as $$
  select workspace_id from public.workspace_members where user_id = auth.uid();
$$;

create function public.is_workspace_admin() returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.workspace_members where user_id = auth.uid() and role = 'admin'
  );
$$;

create function public.can_upload() returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1
    from public.workspace_members m
    join public.workspaces w on w.id = m.workspace_id
    where m.user_id = auth.uid() and (m.role = 'admin' or w.members_can_upload)
  );
$$;

-- Existing accounts --------------------------------------------------------------
-- Each gets a workspace with the id of the account. Stored files already begin with
-- that id, so none has to move.

insert into public.workspaces (id, name) select id, 'My workspace' from auth.users;
insert into public.workspace_members (workspace_id, user_id, role)
  select id, id, 'admin' from auth.users;

alter table public.documents
  add column workspace_id uuid references public.workspaces(id) on delete restrict;
alter table public.threads
  add column workspace_id uuid references public.workspaces(id) on delete restrict;
alter table public.document_chunks add column workspace_id uuid;

alter table public.documents disable trigger documents_set_updated_at;
update public.documents set workspace_id = user_id;
alter table public.documents enable trigger documents_set_updated_at;
update public.threads set workspace_id = user_id;
update public.document_chunks c set workspace_id = d.workspace_id
  from public.documents d where d.id = c.document_id;

-- The default lets the previous version of the app keep working.
alter table public.documents
  alter column workspace_id set not null,
  alter column workspace_id set default public.my_workspace_id(),
  add constraint documents_path_check check (
    storage_path like workspace_id::text || '/' || id::text || '/%'
    and array_length(string_to_array(storage_path, '/'), 1) = 3
  ),
  add unique (id, workspace_id);
alter table public.threads
  alter column workspace_id set not null,
  alter column workspace_id set default public.my_workspace_id();
alter table public.document_chunks alter column workspace_id set not null;

-- Deleting an account used to delete every document it had uploaded. Documents now
-- belong to the workspace, and user_id only records who uploaded them.
alter table public.documents alter column user_id drop not null;
alter table public.documents drop constraint documents_user_id_fkey;
alter table public.documents add constraint documents_user_id_fkey
  foreign key (user_id) references auth.users(id) on delete set null;

-- A passage is always in the workspace of its document.
alter table public.document_chunks alter column user_id drop not null;
alter table public.document_chunks drop constraint document_chunks_document_id_fkey;
alter table public.document_chunks add constraint document_chunks_document_id_fkey
  foreign key (document_id, workspace_id)
  references public.documents (id, workspace_id) on delete cascade;

create function public.set_chunk_workspace() returns trigger
language plpgsql set search_path = '' as $$
begin
  select d.workspace_id into new.workspace_id
    from public.documents d where d.id = new.document_id;
  return new;
end;
$$;
create trigger document_chunks_set_workspace before insert on public.document_chunks
  for each row execute function public.set_chunk_workspace();

drop index public.documents_user_content_hash_uniq;
create unique index documents_workspace_content_hash_uniq
  on public.documents (workspace_id, content_hash) where content_hash is not null;
-- Uploading an existing name updates that document, so a name is used once.
create unique index documents_workspace_filename_uniq
  on public.documents (workspace_id, filename);
drop index public.documents_user_id_created_at_idx;
create index documents_workspace_created_at_idx
  on public.documents (workspace_id, created_at desc);
create index documents_user_id_idx on public.documents (user_id);
drop index public.document_chunks_user_id_idx;
create index document_chunks_workspace_id_idx on public.document_chunks (workspace_id);
create index threads_workspace_id_idx on public.threads (workspace_id);

-- Admins manage every document of the workspace, users only their own uploads.
create function public.can_manage_document(target uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.documents d
    where d.id = target
      and d.workspace_id = public.my_workspace_id()
      and public.can_upload()
      and (public.is_workspace_admin() or d.user_id = auth.uid())
  );
$$;

-- Stored files are at {workspace_id}/{document_id}/{filename}. A file is stored
-- before its document is saved, so a missing document is allowed.
create function public.can_manage_file(path text) returns boolean
language sql stable security definer set search_path = '' as $$
  select split_part(path, '/', 1) = public.my_workspace_id()::text
    and public.can_upload()
    and (
      public.is_workspace_admin()
      or not exists (
        select 1 from public.documents d
        where d.id::text = split_part(path, '/', 2) and d.user_id is distinct from auth.uid()
      )
    );
$$;

-- Policies --------------------------------------------------------------------------

alter table public.workspaces enable row level security;
alter table public.workspace_members enable row level security;
alter table public.workspace_invitations enable row level security;

-- Read only: changes go through the functions below.
revoke all on public.workspaces, public.workspace_members, public.workspace_invitations
  from anon, authenticated;
grant select on public.workspaces, public.workspace_members to authenticated;
grant select (id, workspace_id, email, role, created_at, expires_at)
  on public.workspace_invitations to authenticated;

create policy "workspaces_select_member" on public.workspaces
  for select using (id = (select public.my_workspace_id()));
create policy "workspace_members_select_member" on public.workspace_members
  for select using (workspace_id = (select public.my_workspace_id()));
create policy "workspace_invitations_select_admin" on public.workspace_invitations
  for select using (
    workspace_id = (select public.my_workspace_id()) and (select public.is_workspace_admin())
  );

drop policy "documents_owner_all" on public.documents;
create policy "documents_select_member" on public.documents
  for select using (workspace_id = (select public.my_workspace_id()));
create policy "documents_insert_uploader" on public.documents
  for insert with check (
    workspace_id = (select public.my_workspace_id())
    and user_id = auth.uid()
    and (select public.can_upload())
  );
create policy "documents_update_manager" on public.documents
  for update using (
    workspace_id = (select public.my_workspace_id())
    and (select public.can_upload())
    and ((select public.is_workspace_admin()) or user_id = auth.uid())
  );
create policy "documents_delete_manager" on public.documents
  for delete using (
    workspace_id = (select public.my_workspace_id())
    and (select public.can_upload())
    and ((select public.is_workspace_admin()) or user_id = auth.uid())
  );
-- Not the workspace, the uploader, the name, or the file it points to.
revoke update on public.documents from anon, authenticated;
grant update (byte_size, status, error, chunk_count, content_hash, metadata, embedding_model)
  on public.documents to authenticated;

drop policy "document_chunks_owner_all" on public.document_chunks;
create policy "document_chunks_select_member" on public.document_chunks
  for select using (workspace_id = (select public.my_workspace_id()));
create policy "document_chunks_insert_manager" on public.document_chunks
  for insert with check (public.can_manage_document(document_id));
create policy "document_chunks_delete_manager" on public.document_chunks
  for delete using (public.can_manage_document(document_id));

-- Saved answers quote the workspace's documents, so a chat can be opened only by its
-- owner, and only while they are a member. Messages follow their chat.
drop policy "threads_select_own" on public.threads;
drop policy "threads_insert_own" on public.threads;
drop policy "threads_update_own" on public.threads;
drop policy "threads_delete_own" on public.threads;
create policy "threads_own_as_member" on public.threads
  for all using (
    user_id = auth.uid() and workspace_id = (select public.my_workspace_id())
  ) with check (
    user_id = auth.uid() and workspace_id = (select public.my_workspace_id())
  );

drop policy "documents_storage_owner_select" on storage.objects;
drop policy "documents_storage_owner_insert" on storage.objects;
drop policy "documents_storage_owner_delete" on storage.objects;
create policy "documents_storage_select_member" on storage.objects
  for select using (
    bucket_id = 'documents' and split_part(name, '/', 1) = (select public.my_workspace_id())::text
  );
create policy "documents_storage_insert_manager" on storage.objects
  for insert with check (bucket_id = 'documents' and public.can_manage_file(name));
create policy "documents_storage_delete_manager" on storage.objects
  for delete using (bucket_id = 'documents' and public.can_manage_file(name));

-- Search: the caller's workspace instead of the caller's own documents.
create or replace function public.search_document_chunks(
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
    where c.workspace_id = (select public.my_workspace_id())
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

-- Managing a workspace -------------------------------------------------------------
-- Messages such as 'last_admin' are codes that the app turns into text.

-- Checks that the caller is an admin and returns their workspace, locked, so that
-- simultaneous changes to its members happen one after another.
create function public.lock_workspace_as_admin() returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid := public.my_workspace_id();
begin
  perform 1 from public.workspaces where id = ws for update;
  -- Checked after the lock: the caller may have lost the role while waiting.
  if not public.is_workspace_admin() or ws is distinct from public.my_workspace_id() then
    raise exception 'not_admin' using errcode = '42501';
  end if;
  return ws;
end;
$$;

create function public.require_other_admin(ws uuid, target uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not exists (
    select 1 from public.workspace_members
    where workspace_id = ws and role = 'admin' and user_id <> target
  ) then
    raise exception 'last_admin';
  end if;
end;
$$;

create function public.rename_workspace(new_name text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid := public.lock_workspace_as_admin();
begin
  update public.workspaces set name = trim(new_name) where id = ws;
end;
$$;

create function public.set_members_can_upload(allowed boolean) returns void
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid := public.lock_workspace_as_admin();
begin
  update public.workspaces set members_can_upload = allowed where id = ws;
end;
$$;

-- Everyone in a workspace can see who else is in it.
create function public.list_members()
returns table (user_id uuid, email text, role text, created_at timestamptz)
language sql stable security definer set search_path = '' as $$
  select m.user_id, u.email::text, m.role, m.created_at
  from public.workspace_members m
  join auth.users u on u.id = m.user_id
  where m.workspace_id = public.my_workspace_id()
  order by m.created_at, u.email;
$$;

create function public.set_member_role(target uuid, new_role text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid := public.lock_workspace_as_admin();
begin
  if new_role <> 'admin' then
    perform public.require_other_admin(ws, target);
    -- Links sent by someone who may no longer invite people stop working.
    delete from public.workspace_invitations where workspace_id = ws and invited_by = target;
  end if;
  update public.workspace_members set role = new_role
    where workspace_id = ws and user_id = target;
  if not found then
    raise exception 'not_a_member';
  end if;
end;
$$;

create function public.remove_member(target uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid := public.lock_workspace_as_admin();
begin
  perform public.require_other_admin(ws, target);
  delete from public.workspace_invitations where workspace_id = ws and invited_by = target;
  delete from public.workspace_members where workspace_id = ws and user_id = target;
  if not found then
    raise exception 'not_a_member';
  end if;
end;
$$;

-- A new invitation for the same email replaces the earlier one.
create function public.create_invitation(invitee text, new_role text, new_token_hash text)
returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid := public.lock_workspace_as_admin();
  address text := lower(trim(invitee));
  invitation uuid;
begin
  if exists (
    select 1 from public.workspace_members m join auth.users u on u.id = m.user_id
    where m.workspace_id = ws and lower(u.email) = address
  ) then
    raise exception 'already_member';
  end if;
  delete from public.workspace_invitations where workspace_id = ws and email = address;
  insert into public.workspace_invitations (workspace_id, email, role, token_hash, invited_by)
    values (ws, address, new_role, new_token_hash, auth.uid())
    returning id into invitation;
  return invitation;
end;
$$;

create function public.revoke_invitation(invitation uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid := public.lock_workspace_as_admin();
begin
  delete from public.workspace_invitations where id = invitation and workspace_id = ws;
end;
$$;

-- Joining is refused rather than deleting anything the caller has.
create function public.accept_invitation(token text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  invitation public.workspace_invitations;
  address text;
  previous uuid;
begin
  select lower(email) into address from auth.users
    where id = auth.uid() and email_confirmed_at is not null;
  select * into invitation from public.workspace_invitations
    where token_hash = encode(sha256(convert_to(token, 'UTF8')), 'hex')
      and expires_at > now()
    for update;
  if invitation.id is null then
    raise exception 'invitation_invalid';
  end if;
  if address is distinct from invitation.email then
    raise exception 'invitation_other_email';
  end if;

  previous := public.my_workspace_id();
  if previous is not null then
    perform 1 from public.workspaces where id = previous for update;
    if exists (select 1 from public.documents where workspace_id = previous)
      or exists (select 1 from public.threads where workspace_id = previous)
      or exists (
        select 1 from public.workspace_members
        where workspace_id = previous and user_id <> auth.uid()
      )
    then
      raise exception 'workspace_not_empty';
    end if;
    delete from public.workspaces where id = previous;
  end if;

  insert into public.workspace_members (workspace_id, user_id, role)
    values (invitation.workspace_id, auth.uid(), invitation.role);
  delete from public.workspace_invitations where id = invitation.id;
  return invitation.workspace_id;
end;
$$;

-- For the backend only: whether new accounts get a workspace is the installer's choice.
-- With only_if_first, just the first account does; the others need an invitation.
create function public.create_workspace_for(target uuid, only_if_first boolean) returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid;
begin
  -- One at a time, so that two new accounts cannot both be the first.
  perform pg_advisory_xact_lock(hashtext('create_workspace_for'));
  select workspace_id into ws from public.workspace_members where user_id = target;
  if ws is not null then
    return ws;
  end if;
  if only_if_first and exists (select 1 from public.workspaces) then
    return null;
  end if;
  insert into public.workspaces (name) values ('My workspace') returning id into ws;
  insert into public.workspace_members (workspace_id, user_id, role)
    values (ws, target, 'admin');
  return ws;
end;
$$;

-- Supabase lets everyone run new functions unless told otherwise.
do $$
declare
  f regprocedure;
begin
  for f in
    select p.oid::regprocedure from pg_proc p
    where p.pronamespace = 'public'::regnamespace and p.proname in (
      'my_workspace_id', 'is_workspace_admin', 'can_upload', 'can_manage_document',
      'can_manage_file', 'set_chunk_workspace', 'lock_workspace_as_admin',
      'require_other_admin', 'rename_workspace', 'set_members_can_upload', 'list_members',
      'set_member_role', 'remove_member', 'create_invitation', 'revoke_invitation',
      'accept_invitation', 'create_workspace_for'
    )
  loop
    execute format('revoke all on function %s from public, anon, authenticated', f);
    execute format('grant execute on function %s to service_role', f);
  end loop;
end;
$$;
grant execute on function
  public.my_workspace_id(), public.is_workspace_admin(), public.can_upload(),
  public.can_manage_document(uuid), public.can_manage_file(text),
  public.rename_workspace(text), public.set_members_can_upload(boolean),
  public.list_members(), public.set_member_role(uuid, text), public.remove_member(uuid),
  public.create_invitation(text, text, text), public.revoke_invitation(uuid),
  public.accept_invitation(text)
to authenticated;

notify pgrst, 'reload schema';

commit;
