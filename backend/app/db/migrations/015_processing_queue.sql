-- A queue for processing documents, so that work survives a restart of the backend.
-- Requires 014_workspaces.sql. Safe to run while the previous version is in use.
--
-- Saving a document as 'pending' puts it in the queue. A worker claims it, and every
-- later write must present that claim. A new upload, or a worker taking over after a
-- crash, replaces the claim, so an outdated worker can no longer change anything.

begin;

create table public.document_jobs (
  document_id  uuid primary key references public.documents(id) on delete cascade,
  workspace_id uuid not null,
  queued_at    timestamptz not null default now(),
  -- Null while waiting.
  claim_id     uuid,
  -- Renewed by the worker. An old one means that the worker is gone.
  heartbeat_at timestamptz,
  attempts     integer not null default 0
);

-- For the backend only: no policies, so nobody else can read or change it.
alter table public.document_jobs enable row level security;
revoke all on public.document_jobs from anon, authenticated;
grant all on public.document_jobs to service_role;

create function public.queue_document() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.status = 'pending' then
    insert into public.document_jobs (document_id, workspace_id)
      values (new.id, new.workspace_id)
      on conflict (document_id) do update
        set queued_at = now(), claim_id = null, heartbeat_at = null, attempts = 0;
  elsif new.status in ('ready', 'failed') then
    delete from public.document_jobs where document_id = new.id;
  end if;
  return null;
end;
$$;
-- Also when the status was 'pending' already: the file may have changed.
create trigger documents_queue after insert or update of status on public.documents
  for each row execute function public.queue_document();

-- Documents that an earlier restart left unfinished.
insert into public.document_jobs (document_id, workspace_id)
  select id, workspace_id from public.documents where status not in ('ready', 'failed');

-- Every function below locks the document before its job, like the trigger does, so
-- that they cannot block each other.

create function public.claim_document(
  stale_after interval default '2 minutes', max_attempts int default 3
) returns table (
  document_id uuid, workspace_id uuid, storage_path text, embedding_model text, claim_id uuid
) language plpgsql as $$
#variable_conflict use_column
declare
  job record;
  new_claim uuid := gen_random_uuid();
begin
  -- A document that keeps taking the worker down must not do so forever.
  for job in
    select d.id from public.document_jobs j join public.documents d on d.id = j.document_id
    where j.attempts >= max_attempts and j.heartbeat_at < now() - stale_after
    for update of d, j skip locked
  loop
    update public.documents set status = 'failed',
      error = 'Processing was interrupted several times. Try again, or upload the file again.'
      where id = job.id;
  end loop;

  select d.id into job
    from public.document_jobs j join public.documents d on d.id = j.document_id
    where j.claim_id is null or j.heartbeat_at < now() - stale_after
    -- Workspaces take turns, so one large upload does not hold up everyone else.
    order by (
      select count(*) from public.document_jobs other
      where other.workspace_id = j.workspace_id
        and other.heartbeat_at >= now() - stale_after
    ), j.queued_at, j.document_id
    limit 1
    for update of d, j skip locked;
  if not found then
    return;
  end if;

  update public.document_jobs j
    set claim_id = new_claim, heartbeat_at = now(), attempts = j.attempts + 1
    where j.document_id = job.id;
  return query
    update public.documents d set status = 'chunking', error = null where d.id = job.id
    returning d.id, d.workspace_id, d.storage_path, d.embedding_model, new_claim;
end;
$$;

-- The functions below return false if the claim is no longer valid.

create function public.renew_claim(target uuid, claim uuid) returns boolean
language plpgsql as $$
begin
  update public.document_jobs set heartbeat_at = now()
    where document_id = target and claim_id = claim;
  return found;
end;
$$;

create function public.lock_claim(target uuid, claim uuid) returns boolean
language plpgsql as $$
begin
  perform 1 from public.documents where id = target for update;
  perform 1 from public.document_jobs
    where document_id = target and claim_id = claim for update;
  return found;
end;
$$;

create function public.save_document_labels(target uuid, claim uuid, labels jsonb)
returns boolean language plpgsql as $$
begin
  if not public.lock_claim(target, claim) then
    return false;
  end if;
  update public.documents set status = 'embedding', metadata = labels where id = target;
  return true;
end;
$$;

-- Passages arrive in several parts. The first one replaces what was stored before.
create function public.save_document_chunks(
  target uuid, claim uuid, is_first boolean, model text, chunks jsonb
) returns boolean language plpgsql as $$
begin
  if not public.lock_claim(target, claim) then
    return false;
  end if;
  if is_first then
    delete from public.document_chunks where document_id = target;
    update public.documents set embedding_model = model where id = target;
  end if;
  insert into public.document_chunks (
    document_id, user_id, chunk_index, content, content_hash, embedding, page_start, page_end
  )
  select target, d.user_id, c.chunk_index, c.content, c.content_hash, c.embedding::vector,
         c.page_start, c.page_end
  from jsonb_to_recordset(chunks) as c(
    chunk_index int, content text, content_hash text, embedding text,
    page_start int, page_end int
  )
  join public.documents d on d.id = target;
  return true;
end;
$$;

-- With a problem, the document is marked as failed. The trigger removes the job.
create function public.finish_document(target uuid, claim uuid, problem text default null)
returns boolean language plpgsql as $$
begin
  if not public.lock_claim(target, claim) then
    return false;
  end if;
  update public.documents set
    status = (case when problem is null then 'ready' else 'failed' end)::public.document_status,
    error = left(problem, 500),
    chunk_count = (select count(*) from public.document_chunks where document_id = target)
    where id = target;
  return true;
end;
$$;

-- Puts a document back in the queue, when the backend is shut down in good order.
create function public.release_document(target uuid, claim uuid) returns boolean
language plpgsql as $$
begin
  if not public.lock_claim(target, claim) then
    return false;
  end if;
  update public.documents set status = 'pending' where id = target;
  return true;
end;
$$;

do $$
declare
  f regprocedure;
begin
  for f in
    select p.oid::regprocedure from pg_proc p
    where p.pronamespace = 'public'::regnamespace and p.proname in (
      'queue_document', 'claim_document', 'renew_claim', 'lock_claim', 'save_document_labels',
      'save_document_chunks', 'finish_document', 'release_document'
    )
  loop
    execute format('revoke all on function %s from public, anon, authenticated', f);
    execute format('grant execute on function %s to service_role', f);
  end loop;
end;
$$;

notify pgrst, 'reload schema';

commit;
