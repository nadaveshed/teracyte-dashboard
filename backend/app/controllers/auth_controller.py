"""Auth controller — delegates to TeracyteClient, classifies errors for logging."""

from __future__ import annotations

import logging

from app.models.schemas import LoginRequest, RefreshRequest, TokenResponse, UserResponse
from app.services.teracyte_client import TeracyteClientError, teracyte_client
from app.utils.http import handle_client_error

logger = logging.getLogger(__name__)


async def login(payload: LoginRequest) -> TokenResponse:
    """Authenticate and return a JWT pair. 401/429 → WARNING, other → ERROR."""
    try:
        tokens = await teracyte_client.login(payload)
        logger.info("Login successful — user=%s expires_in=%ds", payload.username, tokens.expires_in)
        return tokens
    except TeracyteClientError as exc:
        if exc.status_code == 401:
            logger.warning("Login rejected — user=%s (invalid credentials)", payload.username)
        elif exc.status_code == 429:
            logger.warning("Login rate-limited — user=%s status=429", payload.username)
        else:
            logger.error(
                "Login upstream error — user=%s status=%d detail=%s",
                payload.username, exc.status_code, exc.detail,
            )
        raise handle_client_error(exc) from exc


async def refresh(payload: RefreshRequest) -> TokenResponse:
    """Exchange a refresh token for a new access token."""
    try:
        tokens = await teracyte_client.refresh(payload)
        logger.debug("Token refreshed — expires_in=%ds", tokens.expires_in)
        return tokens
    except TeracyteClientError as exc:
        if exc.status_code == 401:
            logger.warning("Token refresh rejected — token expired or revoked")
        else:
            logger.error(
                "Token refresh upstream error — status=%d detail=%s",
                exc.status_code, exc.detail,
            )
        raise handle_client_error(exc) from exc


async def get_me(access_token: str) -> UserResponse:
    """Return the authenticated user's profile."""
    try:
        user = await teracyte_client.get_me(access_token)
        logger.debug("GET /me success — username=%s", user.username)
        return user
    except TeracyteClientError as exc:
        if exc.status_code == 401:
            logger.warning("GET /me unauthorized — token may have expired")
        else:
            logger.error("GET /me failed — status=%d detail=%s", exc.status_code, exc.detail)
        raise handle_client_error(exc) from exc
