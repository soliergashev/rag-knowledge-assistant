-- Keys that let a company's own systems manage its documents through the API.
-- Requires 015_processing_queue.sql. Safe to run while the previous version is in use.
--
-- A key belongs to the workspace, not to the admin who created it, so an integration
-- keeps working when that person leaves. Only a hash of the key is stored.

begin;

create table public.api_keys (
  id           uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  name         text not null check (char_length(name) between 1 and 80),
  -- The first characters, to recognize a key in the list.
  prefix       text not null check (char_length(prefix) between 1 and 12),
  key_hash     text not null unique check (key_hash ~ '^[0-9a-f]{64}$'),
  created_by   uuid references auth.users(id) on delete set null,
  created_at   timestamptz not null default now(),
  last_used_at timestamptz,
  -- Null: does not expire.
  expires_at   timestamptz,
  revoked_at   timestamptz
);
create index api_keys_workspace_id_idx on public.api_keys (workspace_id);

-- No policies: the table is reached only through the functions below.
alter table public.api_keys enable row level security;
revoke all on public.api_keys from anon, authenticated;

create function public.create_api_key(
  key_name text, key_prefix text, new_key_hash text, valid_days int default null
) returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid := public.lock_workspace_as_admin();
  created uuid;
begin
  if (
    select count(*) from public.api_keys
    where workspace_id = ws and revoked_at is null
      and (expires_at is null or expires_at > now())
  ) >= 20 then
    raise exception 'too_many_keys';
  end if;
  insert into public.api_keys (workspace_id, name, prefix, key_hash, created_by, expires_at)
    values (
      ws, trim(key_name), key_prefix, new_key_hash, auth.uid(),
      now() + make_interval(days => valid_days)
    )
    returning id into created;
  return created;
end;
$$;

-- Without the hash. Nothing for anyone who is not an admin.
create function public.list_api_keys()
returns table (
  id uuid, name text, prefix text, created_by text, created_at timestamptz,
  last_used_at timestamptz, expires_at timestamptz
) language sql stable security definer set search_path = '' as $$
  select k.id, k.name, k.prefix, u.email::text, k.created_at, k.last_used_at, k.expires_at
  from public.api_keys k
  left join auth.users u on u.id = k.created_by
  where k.workspace_id = public.my_workspace_id()
    and public.is_workspace_admin()
    and k.revoked_at is null
  order by k.created_at desc, k.id;
$$;

create function public.revoke_api_key(target uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare
  ws uuid := public.lock_workspace_as_admin();
begin
  update public.api_keys set revoked_at = now()
    where id = target and workspace_id = ws and revoked_at is null;
end;
$$;

-- For the backend only: which workspace a key opens. No row if the key is unknown,
-- expired or revoked.
create function public.use_api_key(presented_hash text)
returns table (key_id uuid, workspace_id uuid)
language sql volatile security definer set search_path = '' as $$
  -- At most once a minute, so that frequent requests do not write each time.
  update public.api_keys k set last_used_at = now()
    where k.key_hash = presented_hash
      and k.revoked_at is null
      and (k.expires_at is null or k.expires_at > now())
      and (k.last_used_at is null or k.last_used_at < now() - interval '1 minute');
  select k.id, k.workspace_id from public.api_keys k
    where k.key_hash = presented_hash
      and k.revoked_at is null
      and (k.expires_at is null or k.expires_at > now());
$$;

do $$
declare
  f regprocedure;
begin
  for f in
    select p.oid::regprocedure from pg_proc p
    where p.pronamespace = 'public'::regnamespace
      and p.proname in ('create_api_key', 'list_api_keys', 'revoke_api_key', 'use_api_key')
  loop
    execute format('revoke all on function %s from public, anon, authenticated', f);
    execute format('grant execute on function %s to service_role', f);
  end loop;
end;
$$;
grant execute on function
  public.create_api_key(text, text, text, int), public.list_api_keys(),
  public.revoke_api_key(uuid)
to authenticated;

notify pgrst, 'reload schema';

commit;
