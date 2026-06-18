"""Auth routes — thin HTTP layer, delegates all logic to auth_controller."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Header

from app.controllers import auth_controller
from app.models.schemas import LoginRequest, RefreshRequest, TokenResponse, UserResponse
from app.utils.http import extract_bearer

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest) -> TokenResponse:
    return await auth_controller.login(payload)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(payload: RefreshRequest) -> TokenResponse:
    return await auth_controller.refresh(payload)


@router.get("/me", response_model=UserResponse)
async def me(authorization: Optional[str] = Header(default=None)) -> UserResponse:
    token = extract_bearer(authorization)
    return await auth_controller.get_me(token)
