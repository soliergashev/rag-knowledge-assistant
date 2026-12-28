from supabase import Client, create_client

from app.config import get_settings


def get_user_supabase(jwt: str) -> Client:
    """Anon-key client with the user's JWT applied to postgrest *and* storage.

    `postgrest.auth(jwt)` only auths the postgrest sub-client — storage uses a
    separate `httpx.Client` with the anon key by default. Without overriding
    `storage.session.headers`, Storage requests would hit the bucket's RLS
    policies (added in migration 005) as the anon role and fail.
    """
    s = get_settings()
    client = create_client(s.SUPABASE_URL, s.SUPABASE_ANON_KEY)
    client.postgrest.auth(jwt)
    # storage3 maintains its own `_headers` dict that overrides session headers
    # at request time (file_api._request: `headers.update(self._headers)`), so
    # we must patch *that* dict — patching `session.headers` alone leaves the
    # anon key on outgoing Storage requests and RLS rejects them.
    client.storage._headers["Authorization"] = f"Bearer {jwt}"
    return client


def get_service_supabase() -> Client:
    """Client that skips every access rule. For scripts, for the document
    workers, for the document API, and for the two steps in workspace_service that happen before a person
    belongs to a workspace."""
    s = get_settings()
    return create_client(s.SUPABASE_URL, s.SUPABASE_SERVICE_ROLE_KEY)
