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
    """HTTP error from the TeraCyte API. Carries status_code for caller branching."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class TeracyteClient:
    """Persistent async HTTP client — single shared instance with connection pooling."""

    def __init__(self, base_url: Optional[str] = None):
        self.base_url = (base_url or settings.teracyte_base_url).rstrip("/")
        self._client: Optional[httpx.AsyncClient] = None

    async def start(self) -> None:
        """Open the connection pool. Called once in app lifespan startup."""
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
        """Drain and close the connection pool. Called on app shutdown."""
        if self._client:
            await self._client.aclose()
            self._client = None
            logger.info("TeracyteClient stopped")

    # ── Auth endpoints ─────────────────────────────────────────────

    async def login(self, credentials: LoginRequest) -> TokenResponse:
        return await self._post("/api/auth/login", credentials.model_dump(), TokenResponse)

    async def refresh(self, payload: RefreshRequest) -> TokenResponse:
        return await self._post("/api/auth/refresh", payload.model_dump(), TokenResponse)

    async def get_me(self, access_token: str) -> UserResponse:
        return await self._get("/api/auth/me", UserResponse, access_token)

    # ── Data endpoints ─────────────────────────────────────────────

    async def get_image(self, access_token: str) -> ImageResponse:
        return await self._get("/api/image", ImageResponse, access_token)

    async def get_results(self, access_token: str) -> ResultsResponse:
        return await self._get("/api/results", ResultsResponse, access_token)

    # ── Internal helpers ───────────────────────────────────────────

    def _client_or_raise(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("TeracyteClient not initialised — call start() first")
        return self._client

    async def _get(self, path: str, model: type, access_token: str):
        response = await self._client_or_raise().get(
            path,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        return self._parse(response, model)

    async def _post(self, path: str, payload: dict, model: type):
        response = await self._client_or_raise().post(path, json=payload)
        return self._parse(response, model)

    def _parse(self, response: httpx.Response, model: type):
        """Raise TeracyteClientError on 4xx/5xx or invalid payload."""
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
            # Upstream returned malformed/incomplete JSON — treat as transient 502.
            logger.warning("Upstream payload validation failed for %s: %s", model.__name__, exc)
            raise TeracyteClientError(502, f"Invalid upstream payload: {exc}") from exc


teracyte_client = TeracyteClient()
