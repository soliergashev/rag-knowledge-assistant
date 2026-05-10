import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_threads_requires_bearer_token() -> None:
    with TestClient(app) as client:
        r = client.get("/api/threads")
    # No Authorization header → HTTPBearer raises 403 by default.
    assert r.status_code in (401, 403)


def test_threads_rejects_garbage_token() -> None:
    with TestClient(app) as client:
        r = client.get("/api/threads", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_verify_supabase_jwt_rejects_garbage() -> None:
    from app.auth.jwt_verifier import verify_supabase_jwt

    with pytest.raises(Exception):
        await verify_supabase_jwt("not-a-jwt")
