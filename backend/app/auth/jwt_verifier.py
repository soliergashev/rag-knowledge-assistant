import logging
import time

import httpx
import jwt
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

from app.config import get_settings

logger = logging.getLogger(__name__)

_JWKS_TTL_SECONDS = 3600


class JWKSCache:
    def __init__(self, ttl: int = _JWKS_TTL_SECONDS):
        self._ttl = ttl
        self._keys: dict[str, dict] = {}
        self._fetched_at: float = 0.0

    def _expired(self) -> bool:
        return (time.time() - self._fetched_at) > self._ttl

    async def get_signing_key(self, kid: str) -> dict | None:
        if not self._keys or self._expired():
            await self._refresh()
        return self._keys.get(kid)

    async def _refresh(self) -> None:
        s = get_settings()
        url = f"{s.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(url)
            r.raise_for_status()
            payload = r.json()
        self._keys = {k["kid"]: k for k in payload.get("keys", []) if "kid" in k}
        self._fetched_at = time.time()


_cache = JWKSCache()


def _build_key(jwk: dict, alg: str):
    if alg.startswith("RS"):
        return RSAAlgorithm.from_jwk(jwk)
    if alg.startswith("ES"):
        return ECAlgorithm.from_jwk(jwk)
    raise ValueError(f"unsupported jwk alg: {alg}")


async def verify_supabase_jwt(token: str) -> dict:
    """Verify a Supabase access token. JWKS-first with HS256 fallback."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as e:
        raise ValueError(f"malformed token: {e}") from e

    kid = header.get("kid")
    alg = header.get("alg", "")

    if kid and alg in {"RS256", "ES256"}:
        try:
            jwk = await _cache.get_signing_key(kid)
            if jwk is not None:
                key = _build_key(jwk, alg)
                return jwt.decode(
                    token,
                    key,
                    algorithms=[alg],
                    audience="authenticated",
                    options={"verify_aud": True},
                )
        except (httpx.HTTPError, ValueError) as e:
            logger.warning("JWKS verification failed, attempting HS256 fallback: %s", e)

    s = get_settings()
    if s.SUPABASE_JWT_SECRET:
        logger.warning("Verifying token with HS256 shared secret (legacy mode)")
        return jwt.decode(
            token,
            s.SUPABASE_JWT_SECRET,
            algorithms=["HS256"],
            audience="authenticated",
            options={"verify_aud": True},
        )

    raise ValueError("no JWKS key for kid and no HS256 fallback configured")
