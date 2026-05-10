-- 2.3 retrieval/UI: enable Realtime broadcast for documents so the UI gets
-- live status pills (pending → chunking → embedding → ready / failed) without
-- polling. RLS still applies to the broadcast — users only see their own rows.

alter publication supabase_realtime add table public.documents;
