from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from openai import OpenAI
from supabase import Client

from app.auth.jwt_verifier import verify_supabase_jwt
from app.config import get_settings
from app.db.supabase_client import get_user_supabase
from app.models.chat import CurrentUser
from app.tracing import get_local_client, get_openai_client, get_openrouter_client

bearer_scheme = HTTPBearer(auto_error=True)


async def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> CurrentUser:
    try:
        claims = await verify_supabase_jwt(creds.credentials)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"invalid token: {e}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e
    sub = claims.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="token missing sub"
        )
    return CurrentUser(id=sub, email=claims.get("email", ""))


def get_user_supabase_dep(
    creds: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> Client:
    return get_user_supabase(creds.credentials)


def get_user_jwt_dep(
    creds: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> str:
    """Raw JWT string — needed when handing auth off to a background task that
    can't share the request-scoped Supabase client."""
    return creds.credentials


def get_openai_dep() -> OpenAI | None:
    """None when only local models may be used."""
    return None if get_settings().LOCAL_ONLY else get_openai_client()


def get_openrouter_dep() -> OpenAI | None:
    """None when only local models may be used."""
    return None if get_settings().LOCAL_ONLY else get_openrouter_client()


def get_local_dep() -> OpenAI:
    return get_local_client()
