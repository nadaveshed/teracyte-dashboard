"""Data routes — proxies to TeraCyte. /snapshot is the primary poll endpoint."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Header

from app.controllers import data_controller
from app.models.schemas import ImageResponse, ResultsResponse, SnapshotResponse
from app.utils.http import extract_bearer

router = APIRouter(prefix="/api", tags=["data"])


@router.get("/image", response_model=ImageResponse)
async def get_image(authorization: Optional[str] = Header(default=None)) -> ImageResponse:
    token = extract_bearer(authorization)
    return await data_controller.get_image(token)


@router.get("/results", response_model=ResultsResponse)
async def get_results(authorization: Optional[str] = Header(default=None)) -> ResultsResponse:
    token = extract_bearer(authorization)
    return await data_controller.get_results(token)


@router.get("/snapshot", response_model=SnapshotResponse)
async def get_snapshot(
    authorization: Optional[str] = Header(default=None),
) -> SnapshotResponse:
    """image + results in one call, 4 s cache, persists new images, enqueues CLAHE."""
    token = extract_bearer(authorization)
    return await data_controller.get_snapshot(token)
