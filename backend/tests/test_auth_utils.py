"""Unit tests for app.utils.auth — token validation cache and Bearer extraction."""
from __future__ import annotations

import time
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

import app.utils.auth as auth_module
from app.utils.auth import _cache_is_valid, _cache_set, _token_cache, require_valid_token
from app.utils.http import extract_bearer


class TestExtractBearer:
    def test_valid_bearer(self):
        assert extract_bearer("Bearer abc123") == "abc123"

    def test_case_insensitive(self):
        assert extract_bearer("bearer abc123") == "abc123"

    def test_missing_header_raises_401(self):
        with pytest.raises(HTTPException) as exc_info:
            extract_bearer(None)
        assert exc_info.value.status_code == 401

    def test_no_bearer_prefix_raises_401(self):
        with pytest.raises(HTTPException) as exc_info:
            extract_bearer("justtoken")
        assert exc_info.value.status_code == 401


class TestTokenCache:
    def setup_method(self):
        _token_cache.clear()

    def test_fresh_token_is_valid(self):
        _cache_set("tok_fresh")
        assert _cache_is_valid("tok_fresh") is True

    def test_unknown_token_is_invalid(self):
        assert _cache_is_valid("not_cached") is False

    def test_expired_token_is_invalid(self):
        _token_cache["tok_old"] = time.monotonic() - auth_module._TOKEN_CACHE_TTL - 1
        assert _cache_is_valid("tok_old") is False

    def test_evicts_stale_entries(self):
        stale_ts = time.monotonic() - auth_module._TOKEN_CACHE_TTL * 3
        _token_cache["stale_tok"] = stale_ts
        _cache_set("new_tok")  # triggers eviction
        assert "stale_tok" not in _token_cache
        assert "new_tok" in _token_cache


class TestRequireValidToken:
    def setup_method(self):
        _token_cache.clear()

    @pytest.mark.asyncio
    async def test_cached_token_skips_me_call(self):
        _cache_set("cached_token")
        with patch.object(
            auth_module.teracyte_client, "get_me", new_callable=AsyncMock
        ) as mock_me:
            result = await require_valid_token("Bearer cached_token")
        mock_me.assert_not_called()
        assert result == "cached_token"

    @pytest.mark.asyncio
    async def test_uncached_token_calls_me(self):
        with patch.object(
            auth_module.teracyte_client, "get_me", new_callable=AsyncMock
        ) as mock_me:
            result = await require_valid_token("Bearer fresh_token")
        mock_me.assert_called_once_with("fresh_token")
        assert result == "fresh_token"
        assert _cache_is_valid("fresh_token")

    @pytest.mark.asyncio
    async def test_401_from_upstream_raises_http_401(self):
        from app.services.teracyte_client import TeracyteClientError

        with patch.object(
            auth_module.teracyte_client,
            "get_me",
            new_callable=AsyncMock,
            side_effect=TeracyteClientError(401, "Unauthorized"),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await require_valid_token("Bearer bad_token")
        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_403_from_upstream_raises_http_403(self):
        from app.services.teracyte_client import TeracyteClientError

        with patch.object(
            auth_module.teracyte_client,
            "get_me",
            new_callable=AsyncMock,
            side_effect=TeracyteClientError(403, "Forbidden"),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await require_valid_token("Bearer forbidden_token")
        assert exc_info.value.status_code == 403
