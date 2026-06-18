from __future__ import annotations

import logging
from typing import Optional

from fastapi import HTTPException

from app.services.teracyte_client import TeracyteClientError

logger = logging.getLogger(__name__)

# TeraCyte intentionally simulates these to test client error handling.
_EXPECTED_TRANSIENT_CODES = {502, 503, 504}


def extract_bearer(authorization: Optional[str]) -> str:
    """Extract the raw token from an 'Authorization: Bearer <token>' header.

    RFC 6750 §2.1 — the auth-scheme is case-insensitive.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid Authorization header",
        )
    return authorization[7:].strip()  # len("bearer ") == 7


def handle_client_error(exc: TeracyteClientError) -> HTTPException:
    """Convert TeracyteClientError → HTTPException. Logs 5xx at DEBUG (expected transient)."""
    if exc.status_code in _EXPECTED_TRANSIENT_CODES:
        logger.debug("Transient upstream error %s: %s", exc.status_code, exc.detail)
    elif exc.status_code == 403:
        logger.warning("Upstream forbidden — status=403 detail=%s", exc.detail)
    else:
        logger.warning("Upstream error %s: %s", exc.status_code, exc.detail)
    return HTTPException(status_code=exc.status_code, detail=exc.detail)
