from __future__ import annotations

import asyncio
import logging
import time

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.models.database import SessionLocal
from app.models.schemas import ImageResponse, ResultsResponse, SnapshotResponse
from app.repositories import image_repository
from app.services.processing_queue import processing_queue
from app.services.snapshot_cache import snapshot_cache
from app.services.teracyte_client import TeracyteClientError, teracyte_client
from app.utils.http import handle_client_error

logger = logging.getLogger(__name__)


async def get_image(access_token: str) -> ImageResponse:
    try:
        return await teracyte_client.get_image(access_token)
    except TeracyteClientError as exc:
        logger.warning("GET /image failed — status=%d detail=%s", exc.status_code, exc.detail)
        raise handle_client_error(exc) from exc


async def get_results(access_token: str) -> ResultsResponse:
    try:
        return await teracyte_client.get_results(access_token)
    except TeracyteClientError as exc:
        logger.warning("GET /results failed — status=%d detail=%s", exc.status_code, exc.detail)
        raise handle_client_error(exc) from exc


async def get_snapshot(access_token: str) -> SnapshotResponse:
    """Return cached snapshot if fresh, otherwise fetch from TeraCyte.
    Persists new images to the DB once per cache entry (persisted flag).
    Each DB call creates its own SessionLocal() inside the thread — sessions are not thread-safe.
    """
    t0 = time.perf_counter()

    # Fast path — cache hit
    cached = snapshot_cache.get_if_fresh()
    if cached:
        logger.debug("Snapshot cache HIT — image_id=%s", cached.image.image_id)
        if not cached.persisted:
            is_new = await _persist_safe_async(cached.image, cached.results)
            if is_new:
                cached.persisted = True
                await processing_queue.enqueue(cached.image.image_id)
        return SnapshotResponse(is_new=False, image=cached.image, results=cached.results)

    # Slow path — double-checked lock → fetch
    async with snapshot_cache.lock:
        cached = snapshot_cache.get_if_fresh()
        if not cached:
            logger.debug("Snapshot cache MISS — fetching from TeraCyte")
            # Retry up to 2 times on transient 5xx (TeraCyte injects these intentionally).
            _TRANSIENT = {502, 503, 504}
            _FETCH_RETRIES = 2
            last_exc: TeracyteClientError | None = None
            for _attempt in range(_FETCH_RETRIES + 1):
                try:
                    fetch_t0 = time.perf_counter()
                    image, results = await _fetch_parallel(access_token)
                    logger.debug(
                        "Upstream fetch OK — image_id=%s classification=%s fetch=%.0fms",
                        image.image_id, results.classification_label,
                        (time.perf_counter() - fetch_t0) * 1000,
                    )
                    last_exc = None
                    break
                except TeracyteClientError as exc:
                    last_exc = exc
                    if exc.status_code in _TRANSIENT and _attempt < _FETCH_RETRIES:
                        logger.warning(
                            "Transient upstream error %d on attempt %d/%d — retrying: %s",
                            exc.status_code, _attempt + 1, _FETCH_RETRIES, exc.detail,
                        )
                        await asyncio.sleep(0.3 * (_attempt + 1))
                    else:
                        logger.warning(
                            "Snapshot upstream fetch failed — status=%d detail=%s",
                            exc.status_code, exc.detail,
                        )
                        raise handle_client_error(exc) from exc
            if last_exc:
                raise handle_client_error(last_exc) from last_exc

            # Retry up to 2 extra times on ID mismatch — the server may be
            # mid-update between /api/image and /api/results.
            _MAX_RETRIES = 2
            for _attempt in range(_MAX_RETRIES + 1):
                if image.image_id == results.image_id:
                    break
                if _attempt < _MAX_RETRIES:
                    logger.warning(
                        "image/results ID mismatch (attempt %d/%d) — "
                        "image=%s results=%s — retrying",
                        _attempt + 1, _MAX_RETRIES,
                        image.image_id, results.image_id,
                    )
                    image, results = await _fetch_parallel(access_token)
                else:
                    logger.error(
                        "image/results ID mismatch after %d retries — "
                        "image=%s results=%s",
                        _MAX_RETRIES, image.image_id, results.image_id,
                    )
                    raise HTTPException(
                        status_code=409,
                        detail=f"Image/results mismatch: {image.image_id} vs {results.image_id}",
                    )

            cached = snapshot_cache.set(image, results)

    is_new = await _persist_safe_async(cached.image, cached.results)
    if is_new:
        cached.persisted = True
        logger.info(
            "New image persisted — image_id=%s classification=%s "
            "intensity=%.1f focus=%.2f total_ms=%.0f",
            cached.image.image_id,
            cached.results.classification_label,
            cached.results.intensity_average,
            cached.results.focus_score,
            (time.perf_counter() - t0) * 1000,
        )
        await processing_queue.enqueue(cached.image.image_id)
    else:
        logger.debug(
            "Snapshot unchanged — image_id=%s total_ms=%.0f",
            cached.image.image_id,
            (time.perf_counter() - t0) * 1000,
        )

    return SnapshotResponse(is_new=is_new, image=cached.image, results=cached.results)


async def _persist_safe_async(image: ImageResponse, results: ResultsResponse) -> bool:
    """Write to DB in a thread pool. Returns False on error so live view stays up."""
    def _sync() -> bool:
        db = SessionLocal()
        try:
            return image_repository.save_image_result(db, image, results) is not None
        except SQLAlchemyError as exc:
            logger.error("DB persist failed — image_id=%s error=%s", image.image_id, exc, exc_info=True)
            return False
        finally:
            db.close()

    return await asyncio.to_thread(_sync)


async def _fetch_parallel(access_token: str) -> tuple[ImageResponse, ResultsResponse]:
    """Fetch image and results concurrently to halve round-trip latency."""
    image_task = asyncio.create_task(teracyte_client.get_image(access_token))
    results_task = asyncio.create_task(teracyte_client.get_results(access_token))
    try:
        image, results = await asyncio.gather(image_task, results_task)
    except TeracyteClientError:
        image_task.cancel()
        results_task.cancel()
        raise
    return image, results
