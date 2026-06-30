"""Async HTTP client for the hosted TeraCyte API (auth + image + results)."""

from __future__ import annotations

import logging
from typing import Optional

import httpx

from app.config import settings
from app.models.schemas import (
    ImageResponse,
    LoginRequest,
    RefreshRequest,
    ResultsResponse,
    TokenResponse,
    UserResponse,
)

logger = logging.getLogger(__name__)


class TeracyteClientError(Exception):
    """Raised when the upstream API returns an error or invalid JSON."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class TeracyteClient:
    """Shared httpx client with connection pooling — one instance per app."""

    def __init__(self, base_url: Optional[str] = None):
        self.base_url = (base_url or settings.teracyte_base_url).rstrip("/")
        self._client: Optional[httpx.AsyncClient] = None

    async def start(self) -> None:
        """Create the connection pool (app startup)."""
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(connect=5.0, read=30.0, write=10.0, pool=5.0),
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
                keepalive_expiry=30.0,
            ),
            headers={"Accept": "application/json"},
        )
        logger.info("TeracyteClient started — base_url=%s", self.base_url)

    async def stop(self) -> None:
        """Close the connection pool (app shutdown)."""
        if self._client:
            await self._client.aclose()
            self._client = None
            logger.info("TeracyteClient stopped")

    async def login(self, credentials: LoginRequest) -> TokenResponse:
        """POST /api/auth/login — obtain JWT pair."""
        return await self._post("/api/auth/login", credentials.model_dump(), TokenResponse)

    async def refresh(self, payload: RefreshRequest) -> TokenResponse:
        """POST /api/auth/refresh — renew access token."""
        return await self._post("/api/auth/refresh", payload.model_dump(), TokenResponse)

    async def get_me(self, access_token: str) -> UserResponse:
        """GET /api/auth/me — current user profile."""
        return await self._get("/api/auth/me", UserResponse, access_token)

    async def get_image(self, access_token: str) -> ImageResponse:
        """GET /api/image — latest microscope PNG + image_id."""
        return await self._get("/api/image", ImageResponse, access_token)

    async def get_results(self, access_token: str) -> ResultsResponse:
        """GET /api/results — metrics and histogram for the current image."""
        return await self._get("/api/results", ResultsResponse, access_token)

    def _client_or_raise(self) -> httpx.AsyncClient:
        """Return the live client or raise if start() was not called."""
        if self._client is None:
            raise RuntimeError("TeracyteClient not initialised — call start() first")
        return self._client

    async def _get(self, path: str, model: type, access_token: str):
        """Authenticated GET with Pydantic parsing."""
        response = await self._client_or_raise().get(
            path,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        return self._parse(response, model)

    async def _post(self, path: str, payload: dict, model: type):
        """POST JSON body with Pydantic parsing."""
        response = await self._client_or_raise().post(path, json=payload)
        return self._parse(response, model)

    def _parse(self, response: httpx.Response, model: type):
        """Map response to a Pydantic model; raise TeracyteClientError on failure."""
        if response.status_code >= 400:
            detail = response.text
            try:
                detail = response.json().get("detail", detail)
            except Exception:
                pass
            raise TeracyteClientError(response.status_code, str(detail))
        try:
            return model.model_validate(response.json())
        except Exception as exc:
            logger.warning("Upstream payload validation failed for %s: %s", model.__name__, exc)
            raise TeracyteClientError(502, f"Invalid upstream payload: {exc}") from exc


teracyte_client = TeracyteClient()
