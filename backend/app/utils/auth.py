from __future__ import annotations

import logging
import time
from typing import Optional

from fastapi import Header, HTTPException

from app.services.teracyte_client import TeracyteClientError, teracyte_client
from app.utils.http import extract_bearer

logger = logging.getLogger(__name__)

# Avoids calling /me on every request — re-validates at most once per 30 s.
_TOKEN_CACHE_TTL = 30.0
_token_cache: dict[str, float] = {}  # token → validated_at timestamp


def _cache_is_valid(token: str) -> bool:
    ts = _token_cache.get(token)
    return ts is not None and (time.monotonic() - ts) < _TOKEN_CACHE_TTL


def _cache_set(token: str) -> None:
    """Store validated_at and evict entries older than 2× TTL."""
    _token_cache[token] = time.monotonic()
    cutoff = time.monotonic() - _TOKEN_CACHE_TTL * 2
    for k in [k for k, v in _token_cache.items() if v < cutoff]:
        del _token_cache[k]


async def require_valid_token(
    authorization: Optional[str] = Header(default=None),
) -> str:
    """FastAPI dependency: validate Bearer token, cache result for 30 s."""
    token = extract_bearer(authorization)

    if _cache_is_valid(token):
        logger.debug("Token cache HIT — skipping /me call")
        return token

    try:
        await teracyte_client.get_me(token)
        _cache_set(token)
        logger.debug("Token validated via /me — cached for %ds", _TOKEN_CACHE_TTL)
    except TeracyteClientError as exc:
        if exc.status_code == 401:
            logger.warning("Local route auth failed — token expired or invalid")
            raise HTTPException(status_code=401, detail="Invalid or expired token") from exc
        if exc.status_code == 403:
            logger.warning("Local route auth forbidden — status=403")
            raise HTTPException(status_code=403, detail="Access forbidden") from exc
        logger.error("Local route auth upstream error — status=%d", exc.status_code)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    return token
