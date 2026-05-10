-- 2.2 ingestion: private Storage bucket for raw uploads, with per-user folder policies.

insert into storage.buckets (id, name, public) values ('documents', 'documents', false)
on conflict (id) do nothing;

-- Path convention: {user_id}/{document_id}/{filename}
-- (storage.foldername(name))[1] resolves to the user_id segment.

create policy "documents_storage_owner_select" on storage.objects
  for select using (bucket_id = 'documents' and auth.uid()::text = (storage.foldername(name))[1]);

create policy "documents_storage_owner_insert" on storage.objects
  for insert with check (bucket_id = 'documents' and auth.uid()::text = (storage.foldername(name))[1]);

create policy "documents_storage_owner_delete" on storage.objects
  for delete using (bucket_id = 'documents' and auth.uid()::text = (storage.foldername(name))[1]);
