-- 3.1 record manager: document-level content hash for deduplication.
-- Per-user uniqueness — same content uploaded by different users is allowed.

alter table public.documents
  add column content_hash text;

create unique index documents_user_content_hash_uniq
  on public.documents(user_id, content_hash)
  where content_hash is not null;
