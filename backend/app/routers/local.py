"""Local data routes — history, stats, and CLAHE processing from the SQLite DB."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.controllers import local_controller
from app.models.schemas import HistoryImageResponse, HistoryPage, ProcessedImageResponse, StatsResponse
from app.utils.auth import require_valid_token

router = APIRouter(prefix="/api", tags=["local"])


@router.get("/history", response_model=HistoryPage)
async def history(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _token: str = Depends(require_valid_token),
) -> HistoryPage:
    """Paginated history list. histogram excluded — fetch /history/{id}/image for the full record."""
    return await local_controller.get_history(limit=limit, offset=offset)


@router.get("/history/{image_id}/image", response_model=HistoryImageResponse)
async def history_image(
    image_id: str,
    _token: str = Depends(require_valid_token),
) -> HistoryImageResponse:
    """Original PNG for a history entry, lazy-loaded on click."""
    return await local_controller.get_history_image(image_id)


@router.get("/stats", response_model=StatsResponse)
async def stats(
    _token: str = Depends(require_valid_token),
) -> StatsResponse:
    return await local_controller.get_stats()


@router.get("/process/{image_id}", response_model=ProcessedImageResponse)
async def process_image(
    image_id: str,
    _token: str = Depends(require_valid_token),
) -> ProcessedImageResponse:
    """CLAHE-processed image — from DB cache if ready, on-demand otherwise."""
    return await local_controller.process_image(image_id)
