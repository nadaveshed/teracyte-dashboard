from __future__ import annotations

import asyncio
import logging
import time

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.models.database import SessionLocal
from app.models.schemas import HistoryImageResponse, HistoryPage, ProcessedImageResponse, StatsResponse
from app.repositories import image_repository
from app.services.image_processing import apply_clahe

logger = logging.getLogger(__name__)


async def get_history(limit: int = 50, offset: int = 0) -> HistoryPage:
    """Return paginated history from the local DB."""
    def _sync() -> HistoryPage:
        db = SessionLocal()
        try:
            return image_repository.list_history(db, limit=limit, offset=offset)
        finally:
            db.close()

    try:
        page = await asyncio.to_thread(_sync)
        logger.debug("History query — offset=%d limit=%d total=%d", offset, limit, page.total)
        return page
    except SQLAlchemyError as exc:
        logger.error("History DB query failed — error=%s", exc, exc_info=True)
        raise


async def get_stats() -> StatsResponse:
    """Return aggregate stats via SQL (AVG/COUNT/GROUP BY — O(1) memory)."""
    def _sync() -> StatsResponse:
        db = SessionLocal()
        try:
            return image_repository.get_stats(db)
        finally:
            db.close()

    try:
        stats = await asyncio.to_thread(_sync)
        logger.debug("Stats query — total_images=%d", stats.total_images)
        return stats
    except SQLAlchemyError as exc:
        logger.error("Stats DB query failed — error=%s", exc, exc_info=True)
        raise


async def get_history_image(image_id: str) -> HistoryImageResponse:
    """Return the original PNG for a persisted history record."""
    def _sync():
        db = SessionLocal()
        try:
            return image_repository.get_by_image_id(db, image_id)
        finally:
            db.close()

    try:
        record = await asyncio.to_thread(_sync)
    except SQLAlchemyError as exc:
        logger.error("DB lookup failed — image_id=%s error=%s", image_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Database error") from exc

    if not record or not record.image_data_base64:
        logger.warning("History image not found — image_id=%s", image_id)
        raise HTTPException(status_code=404, detail=f"Image '{image_id}' not found in local store")

    return HistoryImageResponse(
        image_id=record.image_id,
        timestamp=record.timestamp,
        image_data_base64=record.image_data_base64,
    )


async def process_image(image_id: str) -> ProcessedImageResponse:
    """Return CLAHE-processed image — from DB cache if ready, on-demand otherwise."""
    def _lookup():
        db = SessionLocal()
        try:
            return image_repository.get_by_image_id(db, image_id)
        finally:
            db.close()

    try:
        record = await asyncio.to_thread(_lookup)
    except SQLAlchemyError as exc:
        logger.error("DB lookup failed — image_id=%s error=%s", image_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Database error") from exc

    if not record:
        logger.warning("Process request for unknown image_id=%s", image_id)
        raise HTTPException(status_code=404, detail=f"Image '{image_id}' not found in local store")

    if not record.image_data_base64:
        logger.warning("image_data_base64 missing — image_id=%s", image_id)
        raise HTTPException(status_code=404, detail=f"Raw image data for '{image_id}' not available")

    if record.processed_image_base64:
        logger.debug("CLAHE cache hit — image_id=%s", image_id)
        return ProcessedImageResponse(
            image_id=image_id,
            processed_image_base64=record.processed_image_base64,
            processing_method="clahe (cached)",
        )

    # On-demand CLAHE (background worker not yet finished)
    logger.info("CLAHE on-demand — image_id=%s", image_id)
    t0 = time.perf_counter()
    try:
        processed_b64, method = await asyncio.to_thread(apply_clahe, record.image_data_base64)
    except ValueError as exc:
        logger.error("CLAHE failed — image_id=%s error=%s", image_id, exc)
        raise HTTPException(status_code=422, detail=f"Could not process image: {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        logger.error("Unexpected CLAHE error — image_id=%s", image_id, exc_info=True)
        raise HTTPException(status_code=500, detail="Image processing error") from exc

    logger.info("CLAHE on-demand complete — image_id=%s elapsed=%.0fms",
                image_id, (time.perf_counter() - t0) * 1000)

    def _save():
        db = SessionLocal()
        try:
            image_repository.save_processed(db, image_id, processed_b64)
        except SQLAlchemyError as exc:
            logger.error("Failed to persist CLAHE result — image_id=%s error=%s", image_id, exc)
        finally:
            db.close()

    await asyncio.to_thread(_save)

    return ProcessedImageResponse(
        image_id=image_id,
        processed_image_base64=processed_b64,
        processing_method=method,
    )
